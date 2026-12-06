"""演示用的本地数据存储（日历事件、任务、已提交计划）。

设计取舍（MVP）：
- 用 JSON 文件而不是数据库：零依赖、可直接打开查看、演示数据可版本化；
- 写入用「临时文件 + 原子替换」，避免演示中途写坏；
- 读取结果按固定字段排序，保证同一份数据每次返回一致；
- 单用户演示，进程内加锁即可（多进程并发不在 MVP 范围）。
"""

from __future__ import annotations

import json
import os
import threading
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from .timeutil import TZ, iso, parse_dt
from .week import (
    STATUS_DONE,
    WeekRuleError,
    derive_status,
    normalise_status,
    resolve_week,
    today,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "data" / "runtime" / "store.json"
TEMPLATE_PATH = ROOT / "data" / "store.example.json"

_LOCK = threading.RLock()
_VERSION = 1


class StoreError(ValueError):
    def __init__(self, message: str, code: str = "STORE_ERROR", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def _path() -> Path:
    override = os.environ.get("WEAVETIME_STORE_PATH")
    return Path(override) if override else DEFAULT_PATH


def _empty() -> dict:
    return {"version": _VERSION, "weeks": {}}


def _read(path: Path) -> dict:
    if not path.exists():
        return _seed(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StoreError(f"存储文件不是合法 JSON：{path}", "STORE_CORRUPT", 500) from exc
    if not isinstance(data, dict) or "weeks" not in data:
        raise StoreError(f"存储文件结构不符合预期：{path}", "STORE_CORRUPT", 500)
    return data


def _seed(path: Path) -> dict:
    """首次运行时从示例数据初始化。"""
    data = _empty()
    if TEMPLATE_PATH.exists():
        try:
            data = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = _empty()
    _write(path, data)
    return data


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def reset() -> None:
    """清空存储（演示前重置用）。"""
    with _LOCK:
        _write(_path(), _empty())


def _week(data: dict, week_start: str, create: bool = False) -> dict:
    weeks = data.setdefault("weeks", {})
    if week_start not in weeks:
        if not create:
            raise StoreError(f"没有 {week_start} 这一周的数据", "WEEK_NOT_FOUND", 404)
        weeks[week_start] = {"events": [], "tasks": [], "plan": None}
    week = weeks[week_start]
    week.setdefault("events", [])
    week.setdefault("tasks", [])
    week.setdefault("plan", None)
    return week


# ---------------------------------------------------------------- 日历


def _plan_for(week: dict, session_id: str | None) -> dict | None:
    if session_id is None:
        return week.get("plan")
    return (week.get("session_plans") or {}).get(session_id)


def get_calendar(week_start: str | None, session_id: str | None = None) -> dict:
    week_key, source = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        try:
            week = _week(data, week_key)
        except StoreError:
            return {
                "week_start": week_key,
                "week_start_source": source,
                "events": [],
                "tasks": [],
                "plan_committed": False,
                "plan_stale": False,
                "planStale": False,
            }
        events = sorted(week["events"], key=lambda e: (e.get("date", ""), e.get("start_time", ""), e.get("event_id", "")))
        tasks_raw = week["tasks"]
        if session_id is not None:
            tasks_raw = [task for task in tasks_raw if task.get("session_id") == session_id]
        tasks = sorted((_task_view(task) for task in tasks_raw), key=lambda t: t.get("task_id", ""))
        plan = _plan_for(week, session_id) or {}
        return {
            "week_start": week_key,
            "week_start_source": source,
            "events": deepcopy(events),
            "tasks": tasks,
            "plan_committed": bool(_plan_for(week, session_id)),
            "plan_stale": bool(plan.get("stale")),
            "planStale": bool(plan.get("stale")),
            "plan_version": _plan_version(plan),
        }


def _week_key(week_start: str | None) -> tuple[str, str]:
    day, source = resolve_week(week_start)
    return day.isoformat(), source


def _task_view(task: dict) -> dict:
    view = deepcopy(task)
    view.pop("session_id", None)
    view["status"] = derive_status(view.get("status", "todo"), view.get("deadline"))
    return view


def _next_id(items: list[dict], prefix: str, key: str) -> str:
    used = {item.get(key) for item in items}
    index = 1
    while f"{prefix}{index:02d}" in used:
        index += 1
    return f"{prefix}{index:02d}"


def add_event(week_start: str | None, payload: dict) -> dict:
    event = _normalise_event(payload)
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        if not event.get("event_id"):
            event["event_id"] = _next_id(week["events"], "e", "event_id")
        if any(item.get("event_id") == event["event_id"] for item in week["events"]):
            raise StoreError(f"event_id 已存在：{event['event_id']}", "DUPLICATE_ID", 409)
        week["events"].append(event)
        _write(_path(), data)
        return deepcopy(event)


def delete_event(week_start: str | None, event_id: str) -> bool:
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        before = len(week["events"])
        week["events"] = [e for e in week["events"] if e.get("event_id") != event_id]
        if len(week["events"]) == before:
            raise StoreError(f"没有 event_id={event_id} 的事件", "NOT_FOUND", 404)
        _write(_path(), data)
        return True


def _normalise_event(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise StoreError("事件必须是 JSON 对象", "CONTRACT_ERROR")
    title = str(payload.get("title") or "").strip()
    if not title:
        raise StoreError("事件缺少 title", "CONTRACT_ERROR")
    if payload.get("date") and payload.get("start_time") and payload.get("end_time"):
        date, start, end = payload["date"], payload["start_time"], payload["end_time"]
    elif payload.get("start") and payload.get("end"):
        start_iso, end_iso = str(payload["start"]), str(payload["end"])
        date, start, end = start_iso[:10], start_iso[11:16], end_iso[11:16]
    else:
        raise StoreError("事件需要 date+start_time+end_time 或 start+end", "CONTRACT_ERROR")
    _check_hhmm(start, "start_time")
    _check_hhmm(end, "end_time")
    if end <= start:
        raise StoreError("end_time 必须晚于 start_time", "CONTRACT_ERROR")
    return {
        "event_id": payload.get("event_id"),
        "title": title,
        "date": date,
        "start_time": start,
        "end_time": end,
        "recurrence": payload.get("recurrence", "none"),
        "locked": bool(payload.get("locked", True)),
    }


def _check_hhmm(value: str, field: str) -> None:
    text = str(value)
    if len(text) != 5 or text[2] != ":" or not text[:2].isdigit() or not text[3:].isdigit():
        raise StoreError(f"{field} 应为 HH:mm，收到 '{value}'", "CONTRACT_ERROR")
    hour, minute = int(text[:2]), int(text[3:])
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise StoreError(f"{field} 超出范围：'{value}'", "CONTRACT_ERROR")


# ---------------------------------------------------------------- 任务


EDITABLE_TASK_FIELDS = {
    "title",
    "deadline",
    "priority",
    "estimated_minutes",
    "constraint_type",
    "dependencies",
    "status",
}


def _mark_stale(week: dict) -> None:
    if week.get("plan"):
        week["plan"]["stale"] = True
    for plan in (week.get("session_plans") or {}).values():
        if plan:
            plan["stale"] = True


def _plan_version(plan: dict | None) -> int:
    return int((plan or {}).get("version") or 0)


def _task_in_session(week: dict, session_id: str, task_id: str) -> dict:
    task = next(
        (
            item
            for item in week["tasks"]
            if item.get("task_id") == task_id and item.get("session_id") == session_id
        ),
        None,
    )
    if task is None:
        # 不暴露“这个 ID 属于别的 session”
        raise StoreError(f"没有当前会话的任务 task_id={task_id}", "TASK_NOT_FOUND", 404)
    return task


def delete_plan_block(
    week_start: str | None,
    session_id: str,
    task_id: str,
    block_id: str,
    *,
    shrink_task: bool = False,
    expected_version: int | None = None,
) -> dict:
    """删除单个时间段；原子更新计划与任务，返回版本和剩余分钟。"""
    if not session_id:
        raise StoreError("缺少 session_id", "CONTRACT_ERROR")
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        task = _task_in_session(week, session_id, task_id)
        plan = _plan_for(week, session_id)
        if not plan:
            raise StoreError("当前会话没有已提交计划", "PLAN_NOT_FOUND", 404)
        version = _plan_version(plan)
        if expected_version is not None and int(expected_version) != version:
            raise StoreError(
                f"计划版本不一致（当前 {version}）", "PLAN_VERSION_CONFLICT", 409
            )
        blocks = plan.get("blocks") or []
        target = next((b for b in blocks if str(b.get("block_id")) == block_id), None)
        if target is None:
            raise StoreError(f"没有 block_id={block_id}", "BLOCK_NOT_FOUND", 404)
        if str(target.get("task_id")) != task_id:
            raise StoreError("这个时间段不属于该任务", "BLOCK_NOT_IN_TASK", 409)
        removed_minutes = int(target.get("minutes") or 0)
        if removed_minutes <= 0:
            removed_minutes = 60
        plan["blocks"] = [b for b in blocks if str(b.get("block_id")) != block_id]
        task_deleted = False
        if shrink_task:
            new_estimate = max(0, int(task.get("estimated_minutes") or 0) - removed_minutes)
            if new_estimate == 0:
                week["tasks"] = [t for t in week["tasks"] if t.get("task_id") != task_id]
                plan["blocks"] = [b for b in plan["blocks"] if str(b.get("task_id")) != task_id]
                task_deleted = True
                remaining = 0
            else:
                task["estimated_minutes"] = max(15, new_estimate)
                remaining = max(
                    0,
                    int(task["estimated_minutes"])
                    - sum(int(b.get("minutes") or 0) for b in plan["blocks"] if str(b.get("task_id")) == task_id),
                )
        else:
            remaining = max(
                0,
                int(task.get("estimated_minutes") or 0)
                - sum(int(b.get("minutes") or 0) for b in plan["blocks"] if str(b.get("task_id")) == task_id),
            )
        unscheduled = (
            [{"task_id": task_id, "task_title": task.get("title"), "remaining_minutes": remaining}]
            if remaining > 0
            else []
        )
        plan["version"] = version + 1
        plan["stale"] = True
        plan["updated_at"] = iso(datetime.now(TZ))
        _write(_path(), data)
        return {
            "deleted": True,
            "task_id": task_id,
            "block_id": block_id,
            "task_deleted": task_deleted,
            "remaining_minutes": remaining,
            "unscheduled": unscheduled,
            "plan_stale": True,
            "plan_version": plan["version"],
            "blocks": deepcopy(plan["blocks"]),
        }


def delete_task_scoped(
    week_start: str | None,
    session_id: str,
    task_id: str,
    *,
    confirmed: bool = False,
    expected_version: int | None = None,
) -> dict:
    """按 session + task 删除整个任务；已提交计划必须显式 confirmed=true。"""
    if not session_id:
        raise StoreError("缺少 session_id", "CONTRACT_ERROR")
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        _task_in_session(week, session_id, task_id)
        plan = _plan_for(week, session_id)
        version = _plan_version(plan)
        if expected_version is not None and int(expected_version) != version:
            raise StoreError(f"计划版本不一致（当前 {version}）", "PLAN_VERSION_CONFLICT", 409)
        has_blocks = bool(
            plan and any(str(b.get("task_id")) == task_id for b in plan.get("blocks") or [])
        )
        if has_blocks and not confirmed:
            raise StoreError(
                "这是已确认计划里的任务，请选择保留日历任务或连同任务删除",
                "TASK_CONFIRMED_REQUIRES_CONFIRM",
                409,
            )
        week["tasks"] = [t for t in week["tasks"] if t.get("task_id") != task_id]
        if plan:
            plan["blocks"] = [b for b in plan.get("blocks") or [] if str(b.get("task_id")) != task_id]
            plan["version"] = version + 1
            plan["stale"] = True
            plan["updated_at"] = iso(datetime.now(TZ))
        _write(_path(), data)
        return {
            "deleted": True,
            "task_id": task_id,
            "plan_stale": bool(plan),
            "plan_version": _plan_version(plan),
            "remaining_minutes": 0,
        }


def add_task(week_start: str | None, payload: dict) -> dict:
    task = _normalise_task(payload)
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        if not task.get("task_id"):
            task["task_id"] = _next_id(week["tasks"], "T", "task_id")
        if any(item.get("task_id") == task["task_id"] for item in week["tasks"]):
            raise StoreError(f"task_id 已存在：{task['task_id']}", "DUPLICATE_ID", 409)
        week["tasks"].append(task)
        _write(_path(), data)
        return _task_view(task)


def update_task(week_start: str | None, task_id: str, payload: dict) -> dict:
    unknown = sorted(set(payload) - EDITABLE_TASK_FIELDS)
    if unknown:
        raise StoreError(f"不可编辑的字段：{', '.join(unknown)}", "CONTRACT_ERROR")
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        target = next((t for t in week["tasks"] if t.get("task_id") == task_id), None)
        if target is None:
            raise StoreError(f"没有 task_id={task_id} 的任务", "NOT_FOUND", 404)

        if "status" in payload:
            target["status"] = _status(payload["status"])
        if "title" in payload:
            title = str(payload["title"]).strip()
            if not title:
                raise StoreError("title 不能为空", "CONTRACT_ERROR")
            target["title"] = title
        if "deadline" in payload:
            target["deadline"] = _normalise_deadline(payload["deadline"])
        if "priority" in payload:
            if payload["priority"] not in ("low", "medium", "high", "urgent"):
                raise StoreError("priority 只能是 low/medium/high/urgent", "CONTRACT_ERROR")
            target["priority"] = payload["priority"]
        if "estimated_minutes" in payload:
            target["estimated_minutes"] = _normalise_minutes(payload["estimated_minutes"])
        if "constraint_type" in payload:
            if payload["constraint_type"] not in ("hard", "soft"):
                raise StoreError("constraint_type 只能是 hard/soft", "CONTRACT_ERROR")
            target["constraint_type"] = payload["constraint_type"]
        if "dependencies" in payload:
            target["dependencies"] = [str(x) for x in (payload.get("dependencies") or [])]

        if week.get("plan") or week.get("session_plans"):
            _mark_stale(week)
        _write(_path(), data)
        return _task_view(target)


def delete_task(week_start: str | None, task_id: str) -> bool:
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        before = len(week["tasks"])
        week["tasks"] = [t for t in week["tasks"] if t.get("task_id") != task_id]
        if len(week["tasks"]) == before:
            raise StoreError(f"没有 task_id={task_id} 的任务", "NOT_FOUND", 404)
        if week.get("plan") or week.get("session_plans"):
            _mark_stale(week)
        _write(_path(), data)
        return True


def delete_task_anywhere(task_id: str) -> bool:
    """在所有周里删除任务，兼容前端传错 week_start 的情况。"""
    with _LOCK:
        data = _read(_path())
        removed = False
        for week in data.get("weeks", {}).values():
            tasks = week.get("tasks") or []
            kept = [t for t in tasks if t.get("task_id") != task_id]
            if len(kept) == len(tasks):
                continue
            week["tasks"] = kept
            removed = True
            if week.get("plan") or week.get("session_plans"):
                _mark_stale(week)
        if removed:
            _write(_path(), data)
        return removed


def merge_tasks(week_start: str | None, task_ids: list[str], title: str | None = None) -> dict:
    ids = [str(x) for x in task_ids]
    if len(ids) < 2:
        raise StoreError("至少选择两个任务才能合并", "CONTRACT_ERROR")
    if len(set(ids)) != len(ids):
        raise StoreError("task_ids 不能重复", "CONTRACT_ERROR")
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        selected = [t for t in week["tasks"] if t.get("task_id") in ids]
        if len(selected) != len(ids):
            found = {t["task_id"] for t in selected}
            raise StoreError(f"找不到任务：{', '.join(sorted(set(ids) - found))}", "NOT_FOUND", 404)

        deadlines = sorted(t["deadline"] for t in selected if t.get("deadline"))
        priorities = [t.get("priority", "medium") for t in selected]
        rank = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
        merged = {
            "task_id": selected[0]["task_id"],
            "title": (title or selected[0].get("title") or "合并任务").strip(),
            "deadline": deadlines[0] if deadlines else None,
            "priority": min(priorities, key=lambda p: rank.get(p, 9)),
            "estimated_minutes": min(1440, sum(int(t.get("estimated_minutes", 0)) for t in selected)),
            "constraint_type": "hard" if any(t.get("constraint_type") == "hard" for t in selected) else "soft",
            "dependencies": sorted({d for t in selected for d in t.get("dependencies", [])} - set(ids)),
            "assumed": any(t.get("assumed") for t in selected),
            "status": "todo",
        }
        week["tasks"] = [t for t in week["tasks"] if t.get("task_id") not in ids]
        week["tasks"].append(merged)
        if week.get("plan") or week.get("session_plans"):
            _mark_stale(week)
        _write(_path(), data)
        return {"task": _task_view(merged), "removed": ids, "plan_stale": bool(week.get("plan") or week.get("session_plans"))}


def _normalise_deadline(value) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    if len(text) == 10:
        text = f"{text}T23:59:00+08:00"
    try:
        parse_dt(text)
    except Exception as exc:  # noqa: BLE001
        raise StoreError(f"deadline 不是合法时间：'{value}'", "CONTRACT_ERROR") from exc
    return text


def _normalise_minutes(value) -> int:
    try:
        minutes = int(value)
    except (TypeError, ValueError) as exc:
        raise StoreError("estimated_minutes 必须是整数", "CONTRACT_ERROR") from exc
    if minutes < 15 or minutes > 1440:
        raise StoreError("estimated_minutes 应在 15–1440 之间", "CONTRACT_ERROR")
    return minutes


def _status(value) -> str:
    try:
        return normalise_status(value)
    except WeekRuleError as exc:
        raise StoreError(exc.message, "CONTRACT_ERROR") from exc


def _normalise_task(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise StoreError("任务必须是 JSON 对象", "CONTRACT_ERROR")
    title = str(payload.get("title") or "").strip()
    if not title:
        raise StoreError("任务缺少 title", "CONTRACT_ERROR")
    minutes = _normalise_minutes(payload.get("estimated_minutes"))
    priority = payload.get("priority", "medium")
    if priority not in ("low", "medium", "high", "urgent"):
        raise StoreError("priority 只能是 low/medium/high/urgent", "CONTRACT_ERROR")
    constraint_type = payload.get("constraint_type", "hard")
    if constraint_type not in ("hard", "soft"):
        raise StoreError("constraint_type 只能是 hard/soft", "CONTRACT_ERROR")
    return {
        "task_id": payload.get("task_id"),
        "title": title,
        "deadline": _normalise_deadline(payload.get("deadline")),
        "priority": priority,
        "estimated_minutes": minutes,
        "constraint_type": constraint_type,
        "dependencies": [str(x) for x in (payload.get("dependencies") or [])],
        "assumed": bool(payload.get("assumed")),
        "status": _status(payload.get("status")),
        "session_id": payload.get("session_id"),
        "source_message_id": payload.get("source_message_id"),
        "date": payload.get("date"),
        "start_time": payload.get("start_time"),
        "end_time": payload.get("end_time"),
        "window_start": payload.get("window_start"),
        "window_end": payload.get("window_end"),
        "allowed_dates": [str(value)[:10] for value in (payload.get("allowed_dates") or [])],
        "day_window_start": payload.get("day_window_start"),
        "day_window_end": payload.get("day_window_end"),
        "max_chunk_minutes": payload.get("max_chunk_minutes"),
        "daily_cap_minutes": payload.get("daily_cap_minutes"),
    }


# ---------------------------------------------------------------- 计划提交


def info() -> dict:
    """健康检查用：只暴露文件名和是否存在，不暴露完整路径。"""
    path = _path()
    return {"file": path.name, "exists": path.exists()}


def commit_plan(
    week_start: str | None,
    blocks: list[dict],
    validation: dict,
    fingerprint: str,
    session_id: str | None = None,
) -> dict:
    if not isinstance(blocks, list):
        raise StoreError("schedule_draft 必须是数组", "CONTRACT_ERROR")
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        plan = {
            "blocks": deepcopy(blocks),
            "validation": deepcopy(validation),
            "plan_fingerprint": fingerprint,
            "stale": False,
            "version": 1,
        }
        if session_id is None:
            week["plan"] = plan
        else:
            week.setdefault("session_plans", {})[session_id] = plan
        _write(_path(), data)
        return get_plan(week_key, session_id)


def commit_session_plan(
    session_id: str,
    week_start: str | None,
    tasks: list[dict],
    blocks: list[dict],
    validation: dict,
    fingerprint: str,
) -> dict:
    """确认写入：同一会话的任务和计划一次性替换，失败不留下半份数据。"""
    if not session_id:
        raise StoreError("确认写入缺少 session_id", "CONTRACT_ERROR")
    if not isinstance(tasks, list) or not tasks:
        raise StoreError("确认写入缺少任务", "CONTRACT_ERROR")
    if not isinstance(blocks, list) or not blocks:
        raise StoreError("确认写入缺少计划块", "CONTRACT_ERROR")
    week_key, _ = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_key, create=True)
        normalised: list[dict] = []
        used = {t.get("task_id") for t in week["tasks"] if t.get("session_id") != session_id}
        for raw in tasks:
            task = _normalise_task({**raw, "session_id": session_id})
            if not task.get("task_id") or task["task_id"] in used:
                task["task_id"] = _next_id([*week["tasks"], *normalised], "T", "task_id")
            used.add(task["task_id"])
            normalised.append(task)
        week["tasks"] = [t for t in week["tasks"] if t.get("session_id") != session_id] + normalised
        week.setdefault("session_plans", {})[session_id] = {
            "blocks": deepcopy(blocks),
            "validation": deepcopy(validation),
            "plan_fingerprint": fingerprint,
            "stale": False,
            "version": 1,
        }
        _write(_path(), data)
        return get_plan(week_key, session_id)


def get_plan(week_start: str | None, session_id: str | None = None) -> dict:
    week_key, source = _week_key(week_start)
    with _LOCK:
        data = _read(_path())
        try:
            week = _week(data, week_key)
        except StoreError:
            return {
                "week_start": week_key,
                "week_start_source": source,
                "committed": False,
                "plan": None,
                "stale": False,
                "plan_stale": False,
            }
        plan = _plan_for(week, session_id)
        return {
            "week_start": week_key,
            "week_start_source": source,
            "committed": plan is not None,
            "plan": deepcopy(plan),
            "stale": bool(plan and plan.get("stale")),
            "plan_stale": bool(plan and plan.get("stale")),
            "plan_version": _plan_version(plan),
        }
