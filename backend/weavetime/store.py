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
from pathlib import Path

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


def get_calendar(week_start: str) -> dict:
    with _LOCK:
        data = _read(_path())
        try:
            week = _week(data, week_start)
        except StoreError:
            return {"week_start": week_start, "events": [], "tasks": [], "plan_committed": False}
        events = sorted(week["events"], key=lambda e: (e.get("date", ""), e.get("start_time", ""), e.get("event_id", "")))
        tasks = sorted(week["tasks"], key=lambda t: (t.get("task_id", ""),))
        return {
            "week_start": week_start,
            "events": deepcopy(events),
            "tasks": deepcopy(tasks),
            "plan_committed": week["plan"] is not None,
        }


def _next_id(items: list[dict], prefix: str, key: str) -> str:
    used = {item.get(key) for item in items}
    index = 1
    while f"{prefix}{index:02d}" in used:
        index += 1
    return f"{prefix}{index:02d}"


def add_event(week_start: str, payload: dict) -> dict:
    event = _normalise_event(payload)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_start, create=True)
        if not event.get("event_id"):
            event["event_id"] = _next_id(week["events"], "e", "event_id")
        if any(item.get("event_id") == event["event_id"] for item in week["events"]):
            raise StoreError(f"event_id 已存在：{event['event_id']}", "DUPLICATE_ID", 409)
        week["events"].append(event)
        _write(_path(), data)
        return deepcopy(event)


def delete_event(week_start: str, event_id: str) -> bool:
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_start, create=True)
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


def add_task(week_start: str, payload: dict) -> dict:
    task = _normalise_task(payload)
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_start, create=True)
        if not task.get("task_id"):
            task["task_id"] = _next_id(week["tasks"], "T", "task_id")
        if any(item.get("task_id") == task["task_id"] for item in week["tasks"]):
            raise StoreError(f"task_id 已存在：{task['task_id']}", "DUPLICATE_ID", 409)
        week["tasks"].append(task)
        _write(_path(), data)
        return deepcopy(task)


def update_task(week_start: str, task_id: str, payload: dict) -> dict:
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_start, create=True)
        target = next((t for t in week["tasks"] if t.get("task_id") == task_id), None)
        if target is None:
            raise StoreError(f"没有 task_id={task_id} 的任务", "NOT_FOUND", 404)
        if "status" in payload:
            status = payload["status"]
            if status not in ("pending", "done"):
                raise StoreError("status 只能是 pending / done", "CONTRACT_ERROR")
            target["status"] = status
        for field in ("title", "deadline", "priority", "estimated_minutes", "constraint_type", "assumptions_note"):
            if field in payload:
                target[field] = payload[field]
        _write(_path(), data)
        return deepcopy(target)


def _normalise_task(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise StoreError("任务必须是 JSON 对象", "CONTRACT_ERROR")
    title = str(payload.get("title") or "").strip()
    if not title:
        raise StoreError("任务缺少 title", "CONTRACT_ERROR")
    minutes = payload.get("estimated_minutes")
    if minutes is None:
        raise StoreError("任务缺少 estimated_minutes", "CONTRACT_ERROR")
    try:
        minutes = int(minutes)
    except (TypeError, ValueError) as exc:
        raise StoreError("estimated_minutes 必须是整数", "CONTRACT_ERROR") from exc
    if minutes < 15 or minutes > 1440:
        raise StoreError("estimated_minutes 应在 15–1440 之间", "CONTRACT_ERROR")
    priority = payload.get("priority", "medium")
    if priority not in ("low", "medium", "high", "urgent"):
        raise StoreError("priority 只能是 low/medium/high/urgent", "CONTRACT_ERROR")
    constraint_type = payload.get("constraint_type", "hard")
    if constraint_type not in ("hard", "soft"):
        raise StoreError("constraint_type 只能是 hard/soft", "CONTRACT_ERROR")
    return {
        "task_id": payload.get("task_id"),
        "title": title,
        "deadline": payload.get("deadline"),
        "priority": priority,
        "estimated_minutes": minutes,
        "constraint_type": constraint_type,
        "dependencies": [str(x) for x in (payload.get("dependencies") or [])],
        "assumed": bool(payload.get("assumed")),
        "status": payload.get("status", "pending"),
    }


# ---------------------------------------------------------------- 计划提交


def commit_plan(week_start: str, blocks: list[dict], validation: dict, fingerprint: str) -> dict:
    if not isinstance(blocks, list):
        raise StoreError("schedule_draft 必须是数组", "CONTRACT_ERROR")
    with _LOCK:
        data = _read(_path())
        week = _week(data, week_start, create=True)
        week["plan"] = {
            "blocks": deepcopy(blocks),
            "validation": deepcopy(validation),
            "plan_fingerprint": fingerprint,
        }
        _write(_path(), data)
        return get_plan(week_start)


def get_plan(week_start: str) -> dict:
    with _LOCK:
        data = _read(_path())
        try:
            week = _week(data, week_start)
        except StoreError:
            return {"week_start": week_start, "committed": False, "plan": None}
        return {
            "week_start": week_start,
            "committed": week["plan"] is not None,
            "plan": deepcopy(week["plan"]),
        }
