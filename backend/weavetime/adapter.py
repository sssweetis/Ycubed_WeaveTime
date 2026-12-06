"""契约 v1（snake_case）↔ 排程工具内部结构（camelCase）的适配层。

背景：仓库里存在两套字段写法——
- 对外契约（docs/05-data-contract.md + schemas/plan.schema.json）：snake_case、
  `schedule_draft`、`date + start_time/end_time`、`validation_result.status = not_run/pass/fail`；
- 排程工具内部（backend/schemas/*.json）：camelCase、`blocks`、ISO 时间、`issues`。

本模块负责两者之间的转换，保证：
1. 前端和 AgentArts 只看到契约 v1；
2. 排程工具与已有测试、golden 快照完全不受影响；
3. 转换是纯函数、无随机、无时间戳，可单测。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .models import Plan, ScheduleRequest
from .timeutil import TZ, fmt_hhmm, iso, parse_dt, weekday_cn
from .validator import validate
from .week import WeekRuleError, resolve_week, today

# 契约 v1 允许 urgent，工具内部只有三档
PRIORITY_MAP = {"urgent": "high", "high": "high", "medium": "medium", "low": "low"}
PRIORITY_BACK = {"high": "high", "medium": "medium", "low": "low"}

ALLOWED_TASK_KEYS = {
    "task_id", "id", "title", "deadline", "priority", "estimated_minutes", "estimateMinutes",
    "constraint_type", "dependencies", "assumed", "source_text", "missing",
    "splittable", "min_chunk_minutes", "max_chunk_minutes",
    "status", "locked", "start_time", "end_time", "date", "start", "end",
    "source_message_id", "window_start", "window_end",
    "allowed_dates", "day_window_start", "day_window_end", "daily_cap_minutes",
}
ALLOWED_EVENT_KEYS = {
    "event_id", "id", "title", "date", "start_time", "end_time", "start", "end",
    "recurrence", "locked",
}


class ContractError(ValueError):
    """契约层输入不合法（与 SchemaError 区分，便于 API 返回 400 而不是 500）。"""

    def __init__(self, message: str, path: str = "$", details: list | None = None):
        super().__init__(message)
        self.message = message
        self.path = path
        self.details = details or [{"path": path, "message": message}]


# ---------------------------------------------------------------- 时间


def _as_iso(value: str, path: str) -> datetime:
    text = str(value).strip()
    if len(text) == 10:  # 只有日期 -> 当天 23:59，符合“当天前完成”的直觉
        text = f"{text}T23:59:00+08:00"
    return parse_dt(text, path)


def _combine(date_text: str, hhmm: str, path: str) -> datetime:
    try:
        day = datetime.strptime(date_text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ContractError(f"date 应为 YYYY-MM-DD，收到 '{date_text}'", path) from exc
    if not isinstance(hhmm, str) or ":" not in hhmm:
        raise ContractError(f"时刻应为 HH:mm，收到 '{hhmm}'", path)
    hour, minute = (int(x) for x in hhmm.split(":")[:2])
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


# ---------------------------------------------------------------- 入参：契约 -> 工具


def to_schedule_request(payload: dict) -> dict:
    """把契约 v1 请求转换成 /v1/schedule 的请求体。

    周规则：未显式给 week_start 时，使用真实当天所在周的周一；显式值也会归一到周一。
    """
    if not isinstance(payload, dict):
        raise ContractError("请求体必须是 JSON 对象")

    try:
        week_start, week_source = resolve_week(payload.get("week_start"))
    except WeekRuleError as exc:
        raise ContractError(exc.message, exc.path) from exc

    tasks_in = payload.get("tasks") or []
    if not isinstance(tasks_in, list):
        raise ContractError("tasks 必须是数组", "$.tasks")

    tasks = [_task_to_tool(item, index) for index, item in enumerate(tasks_in)]
    events = [
        _event_to_tool(item, index)
        for index, item in enumerate(payload.get("calendar_events") or [])
    ]

    constraints: dict[str, Any] = {
        "horizonStart": f"{week_start.isoformat()}T00:00:00+08:00"
    }
    daily_limit = payload.get("daily_load_limit_minutes")
    if daily_limit is not None:
        constraints["dailyTaskLimitMinutes"] = int(daily_limit)
    if payload.get("horizon_days"):
        constraints["horizonDays"] = int(payload["horizon_days"])
    if payload.get("sleep_window"):
        sleep = payload["sleep_window"]
        constraints["sleepStart"] = sleep.get("start", "23:30")
        constraints["sleepEnd"] = sleep.get("end", "07:30")
    if payload.get("not_before"):
        constraints["notBefore"] = str(payload["not_before"])

    return {
        "schemaVersion": "1.0.0",
        "constraints": constraints,
        "events": events,
        "tasks": tasks,
        "meta": {
            "source": "contract-v1",
            "week_start": week_start.isoformat(),
            "week_start_source": week_source,
            "today": today().isoformat(),
        },
    }


def _task_to_tool(item: dict, index: int) -> dict:
    path = f"$.tasks[{index}]"
    if not isinstance(item, dict):
        raise ContractError("任务必须是对象", path)
    unknown = sorted(set(item) - ALLOWED_TASK_KEYS)
    if unknown:
        raise ContractError(
            f"存在未定义字段：{', '.join(unknown)}（检查拼写）", f"{path}.{unknown[0]}"
        )
    task_id = item.get("task_id") or item.get("id")
    if not task_id:
        raise ContractError("缺少 task_id", f"{path}.task_id")
    title = item.get("title")
    if not title:
        raise ContractError("缺少 title", f"{path}.title")
    minutes = item.get("estimated_minutes", item.get("estimateMinutes"))
    if minutes is None:
        raise ContractError("缺少 estimated_minutes", f"{path}.estimated_minutes")

    priority = PRIORITY_MAP.get(str(item.get("priority", "medium")))
    if priority is None:
        raise ContractError(
            f"priority 只能是 low/medium/high/urgent，收到 '{item.get('priority')}'", f"{path}.priority"
        )
    constraint_type = item.get("constraint_type", "hard")
    if constraint_type not in ("hard", "soft"):
        raise ContractError(f"constraint_type 只能是 hard/soft，收到 '{constraint_type}'", f"{path}.constraint_type")

    task = {
        "id": str(task_id),
        "title": str(title),
        "estimateMinutes": int(minutes),
        "priority": priority,
        "constraintLevel": constraint_type,
        "dependsOn": [str(x) for x in (item.get("dependencies") or [])],
        "estimateSource": "model" if item.get("assumed") else "user",
        "minChunkMinutes": int(item.get("min_chunk_minutes", 30)),
        "splittable": bool(item.get("splittable", True)),
    }
    if item.get("max_chunk_minutes") is not None:
        task["maxChunkMinutes"] = int(item["max_chunk_minutes"])
    if item.get("deadline"):
        task["deadline"] = iso(_as_iso(item["deadline"], f"{path}.deadline"))
    if bool(item.get("window_start")) != bool(item.get("window_end")):
        raise ContractError("window_start 与 window_end 必须同时提供", f"{path}.window_start")
    if item.get("window_start") and item.get("window_end"):
        window_start = _as_iso(item["window_start"], f"{path}.window_start")
        window_end = _as_iso(item["window_end"], f"{path}.window_end")
        if window_end <= window_start:
            raise ContractError("window_end 必须晚于 window_start", f"{path}.window_end")
        task["windowStart"] = iso(window_start)
        task["windowEnd"] = iso(window_end)
    allowed_dates = item.get("allowed_dates")
    if allowed_dates:
        if not isinstance(allowed_dates, list):
            raise ContractError("allowed_dates 必须是日期数组", f"{path}.allowed_dates")
        task["allowedDates"] = [str(value)[:10] for value in allowed_dates]
    if bool(item.get("day_window_start")) != bool(item.get("day_window_end")):
        raise ContractError("day_window_start 与 day_window_end 必须同时提供", f"{path}.day_window_start")
    if item.get("day_window_start") and item.get("day_window_end"):
        task["dayWindowStart"] = str(item["day_window_start"])
        task["dayWindowEnd"] = str(item["day_window_end"])
    if item.get("daily_cap_minutes") is not None:
        task["dailyCapMinutes"] = int(item["daily_cap_minutes"])
    if item.get("start") and item.get("end"):
        task["start"] = iso(_as_iso(item["start"], f"{path}.start"))
        task["end"] = iso(_as_iso(item["end"], f"{path}.end"))
        task["locked"] = True
    elif item.get("start_time") and item.get("date"):
        task["start"] = iso(_combine(item["date"], item["start_time"], f"{path}.start_time"))
        if not item.get("end_time"):
            raise ContractError("锁定任务需要 end_time", f"{path}.end_time")
        task["end"] = iso(_combine(item["date"], item["end_time"], f"{path}.end_time"))
        task["locked"] = True
    if item.get("source_text"):
        task["sourceText"] = str(item["source_text"])
    if item.get("missing"):
        task["missing"] = [str(x) for x in item["missing"]]
    return task


def _event_to_tool(item: dict, index: int) -> dict:
    path = f"$.calendar_events[{index}]"
    if not isinstance(item, dict):
        raise ContractError("日历事件必须是对象", path)
    unknown = sorted(set(item) - ALLOWED_EVENT_KEYS)
    if unknown:
        raise ContractError(
            f"存在未定义字段：{', '.join(unknown)}（检查拼写）", f"{path}.{unknown[0]}"
        )
    event_id = item.get("event_id") or item.get("id")
    if not event_id:
        raise ContractError("缺少 event_id", f"{path}.event_id")
    if item.get("date") and item.get("start_time") and item.get("end_time"):
        start = _combine(item["date"], item["start_time"], f"{path}.start_time")
        end = _combine(item["date"], item["end_time"], f"{path}.end_time")
    elif item.get("start") and item.get("end"):
        start = _as_iso(item["start"], f"{path}.start")
        end = _as_iso(item["end"], f"{path}.end")
    else:
        raise ContractError("事件需要 date+start_time+end_time 或 start+end", path)
    return {
        "id": str(event_id),
        "title": str(item.get("title") or "固定安排"),
        "start": iso(start),
        "end": iso(end),
        "recurrence": item.get("recurrence", "none"),
        "locked": bool(item.get("locked", True)),
    }


# ---------------------------------------------------------------- 出参：工具 -> 契约


def to_contract_response(plan: Plan, request: ScheduleRequest, *, echo_tasks: list[dict] | None = None) -> dict:
    """把工具的计划转换成契约 v1 响应。"""
    blocks = [_block_to_contract(block) for block in plan.blocks]
    errors = [_issue_to_contract(issue) for issue in plan.issues if issue.severity == "error"]
    warnings = [_issue_to_contract(issue) for issue in plan.issues if issue.severity == "warning"]

    if plan.unscheduled:
        status = "fail"
        reason = f"有 {len(plan.unscheduled)} 件事当前放不下"
    elif errors:
        status = "fail"
        reason = "这版安排还有冲突，需要调整"
    else:
        status = "pass"
        reason = "所有要求都满足了"

    need_confirmation = status == "fail" or bool(plan.unscheduled)

    return {
        "assistant_message": _message(plan, blocks, plan.unscheduled, status),
        "clarifying_questions": _questions_from(request),
        "tasks": echo_tasks if echo_tasks is not None else [_task_echo(task) for task in request.tasks],
        "schedule_draft": blocks,
        "unscheduled": [_unscheduled_to_contract(item) for item in plan.unscheduled],
        "validation_result": {
            "status": status,
            "reason": reason,
            "errors": errors,
            "warnings": warnings,
        },
        "need_confirmation": need_confirmation,
        "metrics": {
            "block_count": plan.summary["blockCount"],
            "scheduled_minutes": plan.summary["scheduledMinutes"],
            "unscheduled_count": plan.summary["unscheduledCount"],
            "daily_load": plan.summary["dailyLoadMinutes"],
            "hard_constraint_satisfied": plan.summary["hardConstraintSatisfied"],
        },
        "plan_fingerprint": _fingerprint(blocks),
    }


def _block_to_contract(block) -> dict:
    date_text = block.start.strftime("%Y-%m-%d")
    start_time = block.start.strftime("%H:%M")
    return {
        "block_id": f"{block.task_id}#{date_text}#{start_time}",
        "task_id": block.task_id,
        "title": block.task_title,
        "date": date_text,
        "start_time": start_time,
        "end_time": block.end.strftime("%H:%M"),
        "chunk_index": block.chunk_index,
        "minutes": block.chunk_minutes,
        "reason": block.reason,
        "evidence": [block.evidence] if isinstance(block.evidence, str) else list(block.evidence),
        "confidence": block.confidence,
    }


def _issue_to_contract(issue) -> dict:
    return {
        "code": issue.code,
        "message": issue.message,
        "task_ids": list(issue.task_ids),
    }


def _unscheduled_to_contract(item) -> dict:
    """未排任务：前端要能直接展示"为什么没排进去"和可选动作。"""
    return {
        "task_id": item.task_id,
        "task_title": item.task_title,
        "reason_code": item.reason_code,
        "reason": item.reason,
        "options": list(item.options),
        "placed_minutes": item.placed_minutes,
        "remaining_minutes": item.remaining_minutes,
    }


def _task_echo(task) -> dict:
    return {
        "task_id": task.id,
        "title": task.title,
        "deadline": iso(task.deadline) if task.deadline else None,
        "priority": PRIORITY_BACK[task.priority],
        "estimated_minutes": task.estimate_minutes,
        "constraint_type": task.constraint_level,
        "dependencies": list(task.depends_on),
        "assumed": task.estimate_source != "user",
        "window_start": iso(task.schedule_window_start) if task.schedule_window_start else None,
        "window_end": iso(task.schedule_window_end) if task.schedule_window_end else None,
        "allowed_dates": list(task.allowed_dates),
        "day_window_start": fmt_hhmm(task.day_window_start_minutes) if task.day_window_start_minutes is not None else None,
        "day_window_end": fmt_hhmm(task.day_window_end_minutes) if task.day_window_end_minutes is not None else None,
        "daily_cap_minutes": task.daily_cap_minutes,
    }


def _message(plan: Plan, blocks: list[dict], unscheduled, status: str) -> str:
    task_count = len({b["task_id"] for b in blocks})
    total = len(blocks)
    previews = []
    for block in blocks[:2]:
        block_date = block["date"]
        day = datetime.fromisoformat(f"{block_date}T00:00:00+08:00")
        previews.append(
            f"「{block['title']}」{block_date[5:]} 周{weekday_cn(day)} {block['start_time']}–{block['end_time']}"
        )
    if status == "pass":
        detail = "；".join(previews)
        tail = f"，另外还有 {total - len(previews)} 段安排" if total > len(previews) else ""
        return (
            f"我先把{detail}{tail}放进这周日程，这次一共安排了 {task_count} 件事。"
            "你看时间是否合适，确认后我再写入日历。"
        )
    first = unscheduled[0] if unscheduled else None
    if first is not None:
        scheduled_titles = []
        for block in blocks:
            title = block["title"]
            if title not in scheduled_titles:
                scheduled_titles.append(title)
        scheduled_text = f"我先排好了{'、'.join(scheduled_titles[:2])}。" if scheduled_titles else ""
        return (
            f"{scheduled_text}不过「{first.task_title}」这次没放进去：{first.reason}。"
            "你可以换成更空的一天、缩短一些，或者允许我拆到更多天。"
        )
    return "这版安排里还有时间冲突，我先不写入。你调整一下冲突时间，或者让我重新排一遍。"


def _questions_from(request: ScheduleRequest) -> list[dict]:
    questions: list[dict] = []
    for task in request.tasks:
        if not task.missing:
            continue
        questions.append(
            {
                "id": f"q_{task.id}",
                "question": f"「{task.title}」还缺少：{'、'.join(task.missing)}，可以补充一下吗？",
                "options": [
                    {"id": f"q_{task.id}_a", "label": "我来填写"},
                    {"id": f"q_{task.id}_b", "label": "按系统估计先排"},
                ],
                "free_input": True,
            }
        )
    return questions[:3]  # 契约 v1：最多 3 条


def _fingerprint(blocks: list[dict]) -> str:
    from .timeutil import fingerprint

    return fingerprint(blocks)


# ---------------------------------------------------------------- 契约版校验（评审文档第 3 节）


def validate_contract(payload: dict, now: datetime | None = None) -> dict:
    """契约 v1 的校验入口：入参 tasks/calendar_events/schedule_draft/daily_load_limit_minutes。

    返回 {valid, errors, warnings, metrics}，与评审文档一致。
    ``now`` 只在确认写入等需要“禁止过去时间”的场景传入。
    """
    request_dict = to_schedule_request(payload)
    request = ScheduleRequest.parse(request_dict)

    if now is None:
        week_text = payload.get("week_start")
        if isinstance(week_text, str) and len(week_text) >= 10:
            try:
                week_day = datetime.strptime(week_text[:10], "%Y-%m-%d").date()
                if week_day == resolve_week(None)[0]:
                    now = datetime.now(TZ)
            except ValueError:
                pass
        else:
            now = datetime.now(TZ)

    from .models import PlanBlock

    blocks = []
    for index, item in enumerate(payload.get("schedule_draft") or []):
        path = f"$.schedule_draft[{index}]"
        if not isinstance(item, dict):
            raise ContractError("计划块必须是对象", path)
        if not item.get("task_id"):
            raise ContractError("缺少 task_id", f"{path}.task_id")
        if item.get("date") and item.get("start_time") and item.get("end_time"):
            start = _combine(item["date"], item["start_time"], f"{path}.start_time")
            end = _combine(item["date"], item["end_time"], f"{path}.end_time")
        elif item.get("start") and item.get("end"):
            start = _as_iso(item["start"], f"{path}.start")
            end = _as_iso(item["end"], f"{path}.end")
        else:
            raise ContractError("计划块需要 date+start_time+end_time 或 start+end", path)
        blocks.append(
            PlanBlock(
                task_id=str(item["task_id"]),
                task_title=str(item.get("title") or item["task_id"]),
                start=start,
                end=end,
                chunk_index=int(item.get("chunk_index", 1)),
                chunk_minutes=int(item.get("minutes") or ((end - start).total_seconds() // 60)),
                reason=str(item.get("reason", "")),
                evidence="；".join(item.get("evidence") or []) if isinstance(item.get("evidence"), list) else str(item.get("evidence", "")),
                confidence=str(item.get("confidence", "medium")),
            )
        )

    issues = validate(request, blocks, now=now)
    errors = [_issue_to_contract(i) for i in issues if i.severity == "error"]
    warnings = [_issue_to_contract(i) for i in issues if i.severity == "warning"]
    scheduled = sum(b.chunk_minutes for b in blocks)
    daily: dict[str, int] = {}
    for block in blocks:
        key = block.start.strftime("%Y-%m-%d")
        daily[key] = daily.get(key, 0) + block.chunk_minutes

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "scheduled_minutes": scheduled,
            "daily_load": daily,
            "block_count": len(blocks),
        },
    }
