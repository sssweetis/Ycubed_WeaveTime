"""对话状态机：Intent Router + SessionState + SlotFilling + Scheduler。

对外只有一个入口 ``chat_turn`` 和一个确认入口 ``confirm_proposal``：
- clarification：信息不全，只保存草稿；
- proposal：信息齐全，排好草案，带 proposal_id/version/expires_at，不写日历；
- negotiation：排不下，给出可协商选项，不包装成 500/422；
- confirmed：只有确认接口会写任务和计划。

会话状态持久化在 sessions.json（见 sessions.py），按 session_id 隔离；
排程只读取当前会话的 tasks，不读取全局日历。
"""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import datetime, timedelta

from . import sessions, store
from .adapter import ContractError, validate_contract
from .nlp import (
    MessageAnalysis,
    NeedClarification,
    analysis_to_contract,
    analyze_message,
    analyze_message_set,
    infer_schedule_window,
)
from .orchestrator import current_mode, local_plan, plan_from_contract
from .timeutil import TZ, fingerprint, iso, monday_of, parse_dt
from .week import resolve_week, today

PROPOSAL_TTL_MINUTES = 30
PROPOSAL_TYPES = ("clarification", "proposal", "negotiation", "confirmed")


class ChatFlowError(ValueError):
    def __init__(self, message: str, code: str, status: int = 409, details: list | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.details = details or []


def _week_now(week_start: str | None = None) -> tuple[str, str]:
    day, source = resolve_week(week_start)
    return day.isoformat(), source


def _effective_week(analysis: MessageAnalysis, requested: str | None) -> str | None:
    if requested:
        return requested
    if analysis.target_date:
        try:
            return monday_of(datetime.fromisoformat(analysis.target_date)).date().isoformat()
        except ValueError:
            return None
    return None


def _question_payload(analysis: MessageAnalysis, session: dict, week_start: str | None) -> dict:
    week_day, source = _week_now(_effective_week(analysis, week_start))
    questions = analysis.questions or [
        {
            "id": "q_intro",
            "question": "请补充任务名称、预计时长和最晚完成时间。",
            "options": [{"id": "q_intro_free", "label": "我来输入"}],
            "free_input": True,
        }
    ]
    return {
        "type": "clarification",
        "mode": "clarify",
        "session_id": session["session_id"],
        "assistant_message": questions[0]["question"],
        "clarifying_questions": questions,
        "draft": deepcopy(session.get("draft") or {}),
        "tasks_preview": [],
        "schedule_draft": [],
        "unscheduled": [],
        "validation_result": {
            "status": "not_run",
            "reason": analysis.note or "信息不完整，未进入排程",
            "errors": [],
            "warnings": [],
        },
        "need_confirmation": False,
        "written": False,
        "week_start": week_day,
        "week_start_source": source,
        "today": today().isoformat(),
        "partial": analysis.to_dict(),
    }


def _update_draft(session: dict, analysis: MessageAnalysis) -> None:
    draft = session.setdefault("draft", sessions.empty_draft())
    if analysis.title:
        draft["title"] = analysis.title
    if analysis.duration_minutes is not None:
        draft["duration_minutes"] = analysis.duration_minutes
    if analysis.target_date:
        draft["target_date"] = analysis.target_date
    if analysis.deadline:
        draft["deadline"] = analysis.deadline
    if analysis.window:
        draft["window"] = analysis.window
    if analysis.explicit_start:
        draft["explicit_start"] = analysis.explicit_start
    if analysis.allowed_dates:
        draft["allowed_dates"] = list(analysis.allowed_dates)
    if analysis.day_window_start:
        draft["day_window_start"] = analysis.day_window_start
    if analysis.day_window_end:
        draft["day_window_end"] = analysis.day_window_end
    if analysis.max_chunk_minutes:
        draft["max_chunk_minutes"] = analysis.max_chunk_minutes
    if analysis.daily_cap_minutes:
        draft["daily_cap_minutes"] = analysis.daily_cap_minutes
    draft["intent"] = analysis.intent
    draft["pending"] = [q["id"] for q in analysis.questions]


def _task_from_analysis(
    session: dict,
    analysis: MessageAnalysis,
    week_start: str | None,
    *,
    replace: bool = False,
    source_message_id: str | None = None,
) -> None:
    existing = session.setdefault("tasks", [])
    if analysis.note == "draft_correction" and existing:
        keep = existing[-1]
        keep_title = str(keep.get("title") or "")
        existing[:] = [
            item
            for item in existing
            if item is keep or str(item.get("title") or "") != keep_title
        ]
    same_title_retry = bool(
        existing
        and session.get("last_type") == "negotiation"
        and analysis.title
        and str(existing[-1].get("title") or "") == analysis.title
    )
    if (
        replace
        or same_title_retry
        or analysis.intent == "amend_duration"
        or analysis.note in ("date_only_with_draft", "draft_correction")
    ) and existing:
        task = existing[-1]
        if analysis.title and (replace or analysis.intent == "update_task"):
            task["title"] = analysis.title
        if analysis.duration_minutes is not None:
            task["estimated_minutes"] = analysis.duration_minutes
        if analysis.deadline:
            task["deadline"] = analysis.deadline
        if analysis.window:
            task["window_start"] = analysis.window["start"]
            task["window_end"] = analysis.window["end"]
        else:
            task.pop("window_start", None)
            task.pop("window_end", None)
        if analysis.allowed_dates:
            task["allowed_dates"] = list(analysis.allowed_dates)
        if analysis.day_window_start:
            task["day_window_start"] = analysis.day_window_start
        if analysis.day_window_end:
            task["day_window_end"] = analysis.day_window_end
        if analysis.max_chunk_minutes:
            task["max_chunk_minutes"] = analysis.max_chunk_minutes
        if analysis.daily_cap_minutes:
            task["daily_cap_minutes"] = analysis.daily_cap_minutes
        if source_message_id:
            task["source_message_id"] = source_message_id
        if analysis.explicit_start:
            start = parse_dt(analysis.explicit_start)
            task["date"] = start.date().isoformat()
            task["start_time"] = start.strftime("%H:%M")
            task["end_time"] = (start + timedelta(minutes=analysis.duration_minutes or 60)).strftime("%H:%M")
        else:
            task.pop("date", None)
            task.pop("start_time", None)
            task.pop("end_time", None)
        return
    contract = analysis_to_contract(analysis, existing_tasks=existing, week_start=week_start)
    task = contract["tasks"][-1]
    suffix = session["session_id"][-4:]
    task["task_id"] = f"T{suffix}_{len(existing) + 1}"
    if source_message_id:
        task["source_message_id"] = source_message_id
    existing.append(task)


def _update_task_from_analysis(
    session: dict,
    analysis: MessageAnalysis,
    source_message_id: str | None = None,
) -> tuple[str | None, dict, dict]:
    """按标题匹配当前会话任务并生成前后差异；不写 store。"""
    target_title = (analysis.target_title or analysis.title or "").strip()
    task = next(
        (
            item
            for item in session.get("tasks") or []
            if target_title and target_title in str(item.get("title") or "")
        ),
        None,
    )
    if task is None:
        return None, {}, {}
    before = deepcopy(task)
    if analysis.deadline:
        task["deadline"] = analysis.deadline
    if analysis.duration_minutes is not None:
        task["estimated_minutes"] = analysis.duration_minutes
    if analysis.explicit_start:
        start = parse_dt(analysis.explicit_start)
        task["date"] = start.date().isoformat()
        task["start_time"] = start.strftime("%H:%M")
        task["end_time"] = (start + timedelta(minutes=analysis.duration_minutes or 60)).strftime("%H:%M")
    if source_message_id:
        task["source_message_id"] = source_message_id
    return str(task.get("task_id")), before, deepcopy(task)


def _aligned_not_before(now: datetime) -> datetime:
    """把“现在”向上取整到 15 分钟，保证同一时段内 proposal/confirm 可复现。"""
    aligned = now.replace(second=0, microsecond=0)
    remainder = aligned.minute % 15
    if remainder or now.second or now.microsecond:
        aligned += timedelta(minutes=15 - remainder)
    return aligned


def _schedule_session(session: dict, week_start: str | None, now: datetime | None = None) -> dict:
    tasks = deepcopy(session.get("tasks") or [])
    for task in tasks:
        if not task.get("window_start") and not task.get("window_end") and not task.get("allowed_dates") and not task.get("day_window_start"):
            window = infer_schedule_window(
                str(task.get("source_text") or ""),
                task.get("deadline"),
                int(task.get("estimated_minutes") or 0) or None,
            )
            if window:
                task["window_start"] = window["start"]
                task["window_end"] = window["end"]
    payload = {
        "tasks": tasks,
        "calendar_events": [],
    }
    if now is not None:
        payload["not_before"] = iso(_aligned_not_before(now))
    if week_start:
        payload["week_start"] = week_start
    if session.get("daily_load_limit_minutes"):
        payload["daily_load_limit_minutes"] = session["daily_load_limit_minutes"]
    return local_plan(payload)


def _negotiation(session: dict, response: dict, analysis: MessageAnalysis, week_start: str | None) -> dict:
    week_day, source = _week_now(week_start)
    unscheduled = response.get("unscheduled") or []
    requested = sum(int(task.get("estimated_minutes") or 0) for task in session.get("tasks") or [])
    scheduled = int(response.get("metrics", {}).get("scheduled_minutes") or 0)
    first = unscheduled[0] if unscheduled else {}
    reason = first.get("reason") or response.get("validation_result", {}).get("reason") or "当前时间放不下"
    options = [
        {
            "id": "extend_deadline",
            "label": "延长截止时间",
            "description": "把截止时间往后挪 1–2 天，再重新排。",
        },
        {
            "id": "reduce_scope",
            "label": "减少工作量",
            "description": f"当前只排下 {scheduled // 60} 小时，能否缩减到可完成的范围。",
        },
        {
            "id": "split_days",
            "label": "拆到更多天",
            "description": "保留任务总量，放宽每天可用时间或允许占用周末。",
        },
    ]
    task_title = first.get("task_title") or "这项任务"
    option_labels = "、".join(item.get("label", "") for item in options[:3] if item.get("label"))
    result = {
        "type": "negotiation",
        "mode": "negotiation",
        "session_id": session["session_id"],
        "assistant_message": (
            f"「{task_title}」这次没能放进可用时间：{reason}。"
            f"我可以按“{option_labels}”继续调整，你选一个方向就行。"
        ),
        "clarifying_questions": [],
        "draft": deepcopy(session.get("draft") or {}),
        "tasks_preview": deepcopy(session.get("tasks") or []),
        "schedule_draft": response.get("schedule_draft") or [],
        "unscheduled": unscheduled,
        "validation_result": response.get("validation_result") or {
            "status": "fail",
            "reason": reason,
            "errors": [],
            "warnings": [],
        },
        "need_confirmation": False,
        "written": False,
        "week_start": week_day,
        "week_start_source": source,
        "today": today().isoformat(),
        "requested_minutes": requested,
        "scheduled_minutes": scheduled,
        "options": options,
        "partial": analysis.to_dict(),
    }
    sessions.append_message(
        session,
        "assistant",
        result["assistant_message"],
        affected_task_ids=[str(t.get("task_id")) for t in session.get("tasks") or []],
        meta={"type": "negotiation"},
    )
    saved = sessions.save(session)
    result["session_version"] = saved.get("session_version")
    return result


def _proposal(
    session: dict,
    response: dict,
    analysis: MessageAnalysis,
    week_start: str | None,
    now: datetime,
    *,
    operation: str = "create",
    target_task_id: str | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> dict:
    week_day, source = _week_now(week_start)
    previous = session.get("proposal") or {}
    version = int(previous.get("version") or 0) + 1
    proposal_id = f"p_{uuid.uuid4().hex[:12]}"
    tasks = deepcopy(session.get("tasks") or [])
    blocks = response.get("schedule_draft") or []
    proposal = {
        "proposal_id": proposal_id,
        "version": version,
        "status": "proposed",
        "created_at": iso(now),
        "expires_at": iso(now + timedelta(minutes=PROPOSAL_TTL_MINUTES)),
        "week_start": week_day,
        "tasks": tasks,
        "blocks": deepcopy(blocks),
        "validation": deepcopy(response.get("validation_result") or {}),
        "draft_fingerprint": fingerprint(tasks),
        "response_fingerprint": fingerprint(blocks),
        "operation": operation,
    }
    if target_task_id:
        proposal["target_task_id"] = target_task_id
        proposal["before"] = deepcopy(before or {})
        proposal["after"] = deepcopy(after or {})
    session["proposal"] = proposal
    session["confirmed_at"] = None
    session["last_type"] = "proposal"
    assistant_text = response.get("assistant_message") or "方案已生成，确认后才会写入日历。"
    sessions.append_message(
        session,
        "assistant",
        assistant_text,
        affected_task_ids=[str(t.get("task_id")) for t in tasks],
        meta={"type": "proposal", "proposal_id": proposal_id, "version": version},
    )
    saved = sessions.save(session, now)
    result = {
        "type": "proposal",
        "mode": "propose",
        "session_id": session["session_id"],
        "assistant_message": assistant_text,
        "clarifying_questions": [],
        "draft": deepcopy(session.get("draft") or {}),
        "proposal_id": proposal_id,
        "version": version,
        "expires_at": proposal["expires_at"],
        "tasks_preview": tasks,
        "schedule_draft": deepcopy(blocks),
        "unscheduled": response.get("unscheduled") or [],
        "validation_result": proposal["validation"],
        "need_confirmation": True,
        "written": False,
        "week_start": week_day,
        "week_start_source": source,
        "today": today().isoformat(),
        "plan_stale": False,
        "partial": analysis.to_dict(),
        "operation": operation,
        "session_version": saved.get("session_version"),
    }
    if target_task_id:
        result["target_task_id"] = target_task_id
        result["before"] = deepcopy(before or {})
        result["after"] = deepcopy(after or {})
    return result


def _proxy_chat_turn(
    text: str,
    *,
    session_id: str | None,
    week_start: str | None,
    now: datetime,
    session_version: int | None = None,
) -> dict:
    """Proxy 模式：用 AgentArts Runtime 的契约结果生成 proposal；本地只做会话/确认。"""
    session = sessions.get_or_create(session_id, now)
    if session_version is not None and int(session.get("session_version") or 0) != int(session_version):
        raise ChatFlowError("会话版本不一致，请刷新后重试", "SESSION_VERSION_CONFLICT", 409)
    turn_id = sessions.new_local_id("t")
    user_message = sessions.append_message(session, "user", text, turn_id=turn_id)
    sessions.save(session, now)

    response = plan_from_contract({"message": text, "week_start": week_start, "session_id": session["session_id"]})
    questions = response.get("clarifying_questions") or []
    tasks = response.get("tasks") or []
    blocks = response.get("schedule_draft") or []

    if questions and not tasks:
        payload = {
            "type": "clarification",
            "mode": "clarify",
            "session_id": session["session_id"],
            "assistant_message": response.get("assistant_message") or questions[0].get("question", "请补充信息"),
            "clarifying_questions": questions,
            "draft": deepcopy(session.get("draft") or {}),
            "tasks_preview": [],
            "schedule_draft": [],
            "unscheduled": [],
            "validation_result": response.get("validation_result") or {"status": "not_run", "reason": "信息不完整", "errors": [], "warnings": []},
            "need_confirmation": False,
            "written": False,
            "week_start": response.get("week_start") or _week_now(week_start)[0],
            "session_version": session.get("session_version"),
        }
        sessions.append_message(session, "assistant", payload["assistant_message"], turn_id=turn_id)
        sessions.save(session, now)
        return payload

    normalized_tasks = []
    for index, task in enumerate(tasks):
        if not isinstance(task, dict):
            continue
        item = deepcopy(task)
        item.setdefault("task_id", f"T{index + 1}")
        item.setdefault("title", f"任务 {index + 1}")
        item.setdefault("estimated_minutes", 60)
        item.setdefault("priority", "medium")
        item.setdefault("constraint_type", "hard")
        item["source_message_id"] = user_message["message_id"]
        normalized_tasks.append(item)

    if not normalized_tasks or not blocks:
        # 没有可确认计划，不伪造 proposal
        payload = {
            "type": "clarification",
            "mode": "clarify",
            "session_id": session["session_id"],
            "assistant_message": response.get("assistant_message") or "AgentArts 没有返回可确认的计划，请补充信息后重试。",
            "clarifying_questions": questions,
            "tasks_preview": [],
            "schedule_draft": [],
            "unscheduled": response.get("unscheduled") or [],
            "validation_result": response.get("validation_result") or {"status": "not_run", "reason": "无计划", "errors": [], "warnings": []},
            "need_confirmation": False,
            "written": False,
            "week_start": response.get("week_start") or _week_now(week_start)[0],
        }
        sessions.append_message(session, "assistant", payload["assistant_message"], turn_id=turn_id)
        sessions.save(session, now)
        return payload

    session["tasks"] = normalized_tasks
    session["draft"]["pending"] = []
    if response.get("unscheduled") or (response.get("validation_result") or {}).get("status") == "fail":
        session["last_type"] = "negotiation"
        session["proposal"] = None
        return _negotiation(session, response, MessageAnalysis(intent="task", text=text), week_start)

    result = _proposal(session, response, MessageAnalysis(intent="task", text=text), response.get("week_start") or week_start, now)
    stored = sessions.get(session["session_id"])
    if stored and stored.get("proposal"):
        stored["proposal"]["source"] = "agentarts"
        stored["proposal"]["upstream_bridge"] = response.get("bridge")
        sessions.save(stored, now)
        result["source"] = "agentarts"
        result["upstream_bridge"] = response.get("bridge")
    return result


def chat_turn(
    text: str,
    session_id: str | None = None,
    week_start: str | None = None,
    now: datetime | None = None,
    session_version: int | None = None,
    profile_context: dict | None = None,
) -> dict:
    """处理一轮对话。返回四类结构之一；除 confirmed 外绝不写任务/计划。"""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    if current_mode().get("mode") == "proxy":
        return _proxy_chat_turn(text, session_id=session_id, week_start=week_start, now=now, session_version=session_version)
    session = sessions.get_or_create(session_id, now)
    if profile_context is not None:
        session["profile_context"] = deepcopy(profile_context)
    if session_version is not None and int(session.get("session_version") or 0) != int(session_version):
        raise ChatFlowError("会话版本不一致，请刷新后重试", "SESSION_VERSION_CONFLICT", 409)
    turn_id = sessions.new_local_id("t")
    user_message = sessions.append_message(session, "user", text, turn_id=turn_id)
    sessions.save(session, now)
    analysis = analyze_message(text, now=now, draft=session.get("draft"))

    # 明确说“确认”时，用服务端保存的 proposal 版本确认；仍然只有这一条路径写日历。
    if analysis.intent == "confirm":
        proposal = session.get("proposal")
        if not proposal:
            question = MessageAnalysis(
                intent="confirm",
                text=str(text),
                questions=[
                    {
                        "id": "q_confirm_empty",
                        "question": "现在还没有可确认的方案。先告诉我要安排什么。",
                        "options": [{"id": "q_confirm_empty_free", "label": "我来输入"}],
                        "free_input": True,
                    }
                ],
                note="没有 proposal",
            )
            payload = _question_payload(question, session, week_start)
            sessions.append_message(session, "assistant", payload["assistant_message"], turn_id=turn_id)
            sessions.save(session, now)
            return payload
        return confirm_proposal(
            session["session_id"],
            str(proposal["proposal_id"]),
            int(proposal["version"]),
            now=now,
        )

    if not analysis.complete:
        _update_draft(session, analysis)
        if analysis.intent in ("task", "amend_duration", "date_only") and session.get("proposal"):
            # 草稿被修改后，旧 proposal 不能再确认，避免确认到过期内容。
            session["proposal"] = None
        session["last_type"] = "clarification"
        payload = _question_payload(analysis, session, week_start)
        sessions.append_message(session, "assistant", payload["assistant_message"], turn_id=turn_id)
        saved = sessions.save(session, now)
        payload["session_version"] = saved.get("session_version")
        return payload

    _update_draft(session, analysis)
    effective_week = _effective_week(analysis, week_start)
    if analysis.intent == "update_task":
        target_id, before, after = _update_task_from_analysis(
            session, analysis, source_message_id=user_message["message_id"]
        )
        if not target_id:
            question = MessageAnalysis(
                intent="update_task",
                text=str(text),
                title=analysis.target_title,
                questions=[
                    {
                        "id": "q_update_not_found",
                        "question": f"当前计划里没有找到「{analysis.target_title or '这个任务'}」，要改成新增任务吗？",
                        "options": [{"id": "q_update_add", "label": "新增任务"}],
                        "free_input": True,
                    }
                ],
                note="update_target_not_found",
            )
            payload = _question_payload(question, session, week_start)
            sessions.append_message(session, "assistant", payload["assistant_message"], turn_id=turn_id)
            sessions.save(session, now)
            return payload
        try:
            response = _schedule_session(session, effective_week, now)
        except (ContractError, ValueError) as exc:
            raise ChatFlowError(str(exc), "SCHEDULE_CONFLICT", 422) from exc
        if response.get("unscheduled") or (response.get("validation_result") or {}).get("status") == "fail":
            session["last_type"] = "negotiation"
            session["proposal"] = None
            return _negotiation(session, response, analysis, effective_week)
        return _proposal(
            session,
            response,
            analysis,
            effective_week,
            now,
            operation="update",
            target_task_id=target_id,
            before=before,
            after=after,
        )

    analyses = analyze_message_set(text, now=now, draft=session.get("draft"))
    if len(analyses) > 1:
        if any(not item.complete for item in analyses):
            session["last_type"] = "clarification"
            payload = _question_payload(analyses[0], session, week_start)
            sessions.append_message(session, "assistant", payload["assistant_message"], turn_id=turn_id)
            sessions.save(session, now)
            return payload
        for item in analyses:
            _task_from_analysis(
                session,
                item,
                _effective_week(item, week_start),
                source_message_id=user_message["message_id"],
            )
        effective_week = _effective_week(analyses[0], week_start)
    else:
        _task_from_analysis(
            session,
            analysis,
            effective_week,
            source_message_id=user_message["message_id"],
        )
    try:
        response = _schedule_session(session, effective_week, now)
    except (ContractError, ValueError) as exc:
        raise ChatFlowError(str(exc), "SCHEDULE_CONFLICT", 422) from exc

    validation = response.get("validation_result") or {}
    if response.get("unscheduled") or validation.get("status") == "fail":
        session["last_type"] = "negotiation"
        session["proposal"] = None
        return _negotiation(session, response, analysis, effective_week)

    return _proposal(session, response, analysis, effective_week, now)


def _revalidate(session: dict, proposal: dict, now: datetime) -> dict:
    tasks = deepcopy(session.get("tasks") or [])
    if not tasks:
        raise ChatFlowError("当前会话没有任务，无法确认", "NEED_CLARIFICATION", 409)
    if proposal.get("source") == "agentarts":
        check = validate_contract(
            {
                "week_start": proposal.get("week_start"),
                "tasks": tasks,
                "calendar_events": [],
                "schedule_draft": deepcopy(proposal.get("blocks") or []),
            },
            now=now,
        )
        if not check.get("valid"):
            raise ChatFlowError(
                "AgentArts 方案在确认前出现了新的冲突，请重新生成",
                "SCHEDULE_CONFLICT",
                409,
                check.get("errors") or [],
            )
        for task in tasks:
            deadline = task.get("deadline")
            if deadline and parse_dt(str(deadline)) <= now:
                raise ChatFlowError(
                    f"任务「{task.get('title')}」的截止时间已经过去",
                    "TASK_EXPIRED",
                    410,
                    [{"task_id": task.get("task_id"), "deadline": deadline}],
                )
        return {"valid": True, "source": "agentarts"}

    for task in tasks:
        deadline = task.get("deadline")
        if deadline:
            try:
                if parse_dt(str(deadline)) <= now:
                    raise ChatFlowError(
                        f"任务「{task.get('title')}」的截止时间已经过去",
                        "TASK_EXPIRED",
                        410,
                        [{"task_id": task.get("task_id"), "deadline": deadline}],
                    )
            except ChatFlowError:
                raise
            except Exception:  # noqa: BLE001
                pass

    contract = {
        "week_start": proposal.get("week_start"),
        "tasks": tasks,
        "calendar_events": [],
        "schedule_draft": deepcopy(proposal.get("blocks") or []),
    }
    check = validate_contract(contract, now=now)
    if not check.get("valid"):
        raise ChatFlowError(
            "计划在确认前出现了新的冲突，请重新生成方案",
            "SCHEDULE_CONFLICT",
            409,
            check.get("errors") or [],
        )

    response = _schedule_session(session, proposal.get("week_start"), now)
    if response.get("unscheduled") or (response.get("validation_result") or {}).get("status") != "pass":
        raise ChatFlowError(
            "重新校验时计划已放不下，请延长截止时间或减少工作量",
            "SCHEDULE_CONFLICT",
            409,
            [{"reason": (response.get("validation_result") or {}).get("reason")}],
        )
    if fingerprint(response.get("schedule_draft") or []) != proposal.get("response_fingerprint"):
        raise ChatFlowError(
            "时间已经变化，原方案不再有效，请重新生成方案",
            "PLAN_STALE",
            409,
        )
    return response


def _week_from_tasks(tasks: list[dict], fallback: str | None = None) -> str | None:
    if fallback:
        return fallback
    dates = []
    for task in tasks:
        deadline = task.get("deadline")
        if isinstance(deadline, str) and len(deadline) >= 10:
            try:
                dates.append(datetime.fromisoformat(deadline[:10]).date())
            except ValueError:
                continue
    if not dates:
        return None
    return monday_of(datetime.combine(min(dates), datetime.min.time(), tzinfo=TZ)).date().isoformat()


def regenerate_proposal(
    session_id: str,
    mode: str = "reschedule",
    text: str | None = None,
    week_start: str | None = None,
    now: datetime | None = None,
    session_version: int | None = None,
    tasks: list[dict] | None = None,
) -> dict:
    """重新生成：复用当前会话任务，返回新的 proposal，不新增任务。

    mode=reschedule：只重排当前任务；
    mode=reask：用新文本更新当前任务后再重排（用于“重新询问”）。
    tasks：前端传入的最新任务列表；传入时以它为准，过滤已删除任务。
    """
    now = (now or datetime.now(TZ)).astimezone(TZ)
    if mode not in ("reschedule", "reask"):
        raise ChatFlowError("mode 只能是 reschedule 或 reask", "BAD_INPUT", 400)
    session = sessions.get(session_id)
    if session is None:
        raise ChatFlowError("会话不存在或已过期", "SESSION_NOT_FOUND", 404)
    if session_version is not None and int(session.get("session_version") or 0) != int(session_version):
        raise ChatFlowError("会话版本不一致，请刷新后重试", "SESSION_VERSION_CONFLICT", 409)
    if tasks is not None:
        session["tasks"] = deepcopy(tasks)
        session["proposal"] = None
        sessions.save(session, now)
    analysis = MessageAnalysis(intent="task", text=text or "重新生成", note="regenerate")
    if mode == "reask":
        if not isinstance(text, str) or not text.strip():
            raise ChatFlowError("重新询问需要 text", "BAD_INPUT", 400)
        analysis = analyze_message(text, now=now, draft=session.get("draft"))
        if not analysis.complete:
            _update_draft(session, analysis)
            session["proposal"] = None
            session["last_type"] = "clarification"
            sessions.save(session, now)
            return _question_payload(analysis, session, week_start)
        _update_draft(session, analysis)
        _task_from_analysis(session, analysis, week_start, replace=True)

    tasks = session.get("tasks") or []
    if not tasks:
        raise ChatFlowError("当前会话还没有任务，先描述一次安排", "NEED_CLARIFICATION", 409)
    effective_week = _week_from_tasks(tasks, week_start or (session.get("proposal") or {}).get("week_start"))
    try:
        response = _schedule_session(session, effective_week, now)
    except (ContractError, ValueError) as exc:
        raise ChatFlowError(str(exc), "SCHEDULE_CONFLICT", 422) from exc

    validation = response.get("validation_result") or {}
    if response.get("unscheduled") or validation.get("status") == "fail":
        session["last_type"] = "negotiation"
        session["proposal"] = None
        sessions.save(session, now)
        return _negotiation(session, response, analysis, effective_week)
    return _proposal(session, response, analysis, effective_week, now)


def confirm_proposal(
    session_id: str,
    proposal_id: str,
    version: int,
    now: datetime | None = None,
    session_version: int | None = None,
) -> dict:
    """确认 proposal：版本、过期、重复确认、任务过期、新冲突全部检查后才写入。"""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    session = sessions.get(session_id)
    if session is None:
        raise ChatFlowError("会话不存在或已过期", "SESSION_NOT_FOUND", 404)
    if session_version is not None and int(session.get("session_version") or 0) != int(session_version):
        raise ChatFlowError("会话版本不一致，请刷新后重试", "SESSION_VERSION_CONFLICT", 409)
    proposal = session.get("proposal")
    if not proposal:
        raise ChatFlowError("当前会话没有可确认的方案", "NEED_CLARIFICATION", 409)
    if session.get("confirmed_at") or proposal.get("status") == "confirmed":
        raise ChatFlowError("这个方案已经确认过，不能重复写入", "PROPOSAL_ALREADY_CONFIRMED", 409)
    if str(proposal.get("proposal_id")) != str(proposal_id):
        raise ChatFlowError("proposal_id 不匹配", "PROPOSAL_NOT_FOUND", 404)
    if int(version) != int(proposal.get("version") or 0):
        raise ChatFlowError(
            "方案版本不一致，请刷新后重试",
            "PROPOSAL_VERSION_CONFLICT",
            409,
            [{"expected": proposal.get("version"), "received": version}],
        )
    try:
        expires = parse_dt(str(proposal.get("expires_at")))
    except Exception as exc:  # noqa: BLE001
        raise ChatFlowError("proposal 过期时间格式错误", "PROPOSAL_EXPIRED", 410) from exc
    if expires <= now:
        raise ChatFlowError("方案已过期，请重新生成", "PROPOSAL_EXPIRED", 410)
    if fingerprint(session.get("tasks") or []) != proposal.get("draft_fingerprint"):
        raise ChatFlowError("任务在生成方案后发生了变化，请重新生成方案", "PLAN_STALE", 409)

    response = _revalidate(session, proposal, now)

    def mark(current: dict) -> dict:
        p = current.get("proposal") or {}
        if current.get("confirmed_at") or p.get("status") == "confirmed":
            raise ChatFlowError("这个方案已经确认过，不能重复写入", "PROPOSAL_ALREADY_CONFIRMED", 409)
        if session_version is not None and int(current.get("session_version") or 0) != int(session_version):
            raise ChatFlowError("会话版本不一致，请刷新后重试", "SESSION_VERSION_CONFLICT", 409)
        if str(p.get("proposal_id")) != str(proposal_id):
            raise ChatFlowError("proposal_id 不匹配", "PROPOSAL_NOT_FOUND", 404)
        if int(p.get("version") or 0) != int(version):
            raise ChatFlowError("方案版本不一致，请刷新后重试", "PROPOSAL_VERSION_CONFLICT", 409)
        if parse_dt(str(p.get("expires_at"))) <= now:
            raise ChatFlowError("方案已过期，请重新生成", "PROPOSAL_EXPIRED", 410)
        if fingerprint(current.get("tasks") or []) != p.get("draft_fingerprint"):
            raise ChatFlowError("任务在生成方案后发生了变化，请重新生成方案", "PLAN_STALE", 409)
        tasks = deepcopy(current.get("tasks") or [])
        result = store.commit_session_plan(
            session_id,
            p.get("week_start"),
            tasks,
            deepcopy(p.get("blocks") or []),
            deepcopy(p.get("validation") or {}),
            p.get("response_fingerprint"),
        )
        current["confirmed_at"] = iso(now)
        current["proposal"]["status"] = "confirmed"
        current["proposal"]["confirmed_at"] = iso(now)
        current["plan"] = result
        current["last_type"] = "confirmed"
        sessions.append_message(
            current,
            "assistant",
            "已确认并写入日历。需要修改任务时，走后端任务接口，计划会标记为过期。",
            affected_task_ids=[str(task.get("task_id")) for task in tasks],
            meta={"type": "confirmed", "proposal_id": proposal_id, "version": version},
        )
        return current

    current = sessions.mutate(session_id, mark, now)
    plan = current.get("plan") or store.get_plan(proposal.get("week_start"), session_id)
    return {
        "type": "confirmed",
        "mode": "confirmed",
        "session_id": session_id,
        "proposal_id": proposal_id,
        "version": version,
        "assistant_message": "已确认并写入日历。需要修改任务时，走后端任务接口，计划会标记为过期。",
        "clarifying_questions": [],
        "tasks_preview": deepcopy(current.get("tasks") or []),
        "schedule_draft": deepcopy((plan.get("plan") or {}).get("blocks") or []),
        "validation_result": deepcopy(proposal.get("validation") or {}),
        "need_confirmation": False,
        "written": True,
        "confirmed_at": current.get("confirmed_at"),
        "week_start": plan.get("week_start") or proposal.get("week_start"),
        "plan": plan,
        "plan_stale": False,
        "today": today().isoformat(),
        "session_version": current.get("session_version"),
    }
