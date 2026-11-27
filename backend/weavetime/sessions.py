"""跨请求持久化的会话存储。

为什么单独一个文件：
- 对话草稿、proposal 版本、确认状态必须跨请求保留，不能放在进程变量里；
- 会话之间必须隔离：排程只读取当前 session 的草稿，不读全局日历；
- 用 JSON + 原子替换，和 store.py 保持同一套零依赖运维方式。

文件位置：默认 backend/data/runtime/sessions.json，可用 WEAVETIME_SESSION_PATH 覆盖。
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Callable

from .timeutil import TZ, iso

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "data" / "runtime" / "sessions.json"
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
VERSION = 1

_LOCK = threading.RLock()


class SessionError(ValueError):
    def __init__(self, message: str, code: str = "SESSION_ERROR", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


def _path() -> Path:
    override = os.environ.get("WEAVETIME_SESSION_PATH")
    return Path(override) if override else DEFAULT_PATH


def _empty() -> dict:
    return {"version": VERSION, "sessions": {}}


def _read(path: Path) -> dict:
    if not path.exists():
        return _empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SessionError(f"会话文件不是合法 JSON：{path.name}", "SESSION_CORRUPT", 500) from exc
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), dict):
        raise SessionError(f"会话文件结构不符合预期：{path.name}", "SESSION_CORRUPT", 500)
    return data


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def new_session_id() -> str:
    return f"s_{uuid.uuid4().hex}"


def empty_draft() -> dict:
    return {
        "intent": None,
        "title": None,
        "duration_minutes": None,
        "target_date": None,
        "deadline": None,
        "window": None,
        "pending": [],
    }


def _new_session(session_id: str, now: datetime) -> dict:
    return {
        "session_id": session_id,
        "created_at": iso(now),
        "updated_at": iso(now),
        "draft": empty_draft(),
        "tasks": [],
        "proposal": None,
        "plan": None,
        "confirmed_at": None,
        "last_type": None,
    }


def normalise_id(session_id: str | None, now: datetime | None = None) -> str:
    """空 -> 新建；显式提供则必须是安全 ID，避免把任意字符串写进文件键。"""
    if not session_id:
        return new_session_id()
    text = str(session_id).strip()
    if not SESSION_RE.match(text):
        raise SessionError("session_id 只能包含字母、数字、下划线、短横线，长度 6–64", "BAD_SESSION_ID")
    return text


def get(session_id: str) -> dict | None:
    with _LOCK:
        data = _read(_path())
        session = data["sessions"].get(session_id)
        return deepcopy(session) if session else None


def get_or_create(session_id: str | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(TZ)
    sid = normalise_id(session_id, now)
    with _LOCK:
        data = _read(_path())
        session = data["sessions"].get(sid)
        if session is None:
            session = _new_session(sid, now)
            data["sessions"][sid] = session
            _write(_path(), data)
        return deepcopy(session)


def save(session: dict, now: datetime | None = None) -> dict:
    if not isinstance(session, dict) or not session.get("session_id"):
        raise SessionError("会话缺少 session_id", "BAD_SESSION_ID")
    sid = normalise_id(session["session_id"])
    now = now or datetime.now(TZ)
    with _LOCK:
        data = _read(_path())
        current = data["sessions"].get(sid) or _new_session(sid, now)
        current.update(deepcopy(session))
        current["session_id"] = sid
        current["created_at"] = session.get("created_at") or current.get("created_at") or iso(now)
        current["updated_at"] = iso(now)
        data["sessions"][sid] = current
        _write(_path(), data)
        return deepcopy(current)


def mutate(session_id: str, callback: Callable[[dict], dict], now: datetime | None = None) -> dict:
    """在同一把锁内读取-修改-写回，供确认/并发场景使用。"""
    sid = normalise_id(session_id)
    now = now or datetime.now(TZ)
    with _LOCK:
        data = _read(_path())
        session = data["sessions"].get(sid)
        if session is None:
            raise SessionError(f"没有 session_id={sid} 的会话", "SESSION_NOT_FOUND", 404)
        updated = callback(deepcopy(session))
        if not isinstance(updated, dict):
            raise SessionError("会话更新回调必须返回 dict", "SESSION_ERROR", 500)
        updated["session_id"] = sid
        updated["created_at"] = session.get("created_at") or updated.get("created_at") or iso(now)
        updated["updated_at"] = iso(now)
        data["sessions"][sid] = updated
        _write(_path(), data)
        return deepcopy(updated)


def reset() -> None:
    with _LOCK:
        _write(_path(), _empty())


def purge_task(task_id: str, now: datetime | None = None) -> int:
    """从所有会话的草稿、提案中移除指定任务。

    删除日历任务后调用，避免旧会话再次生成方案时把已删除任务带回。
    返回被清理的会话数量。
    """
    if not task_id:
        return 0
    now = now or datetime.now(TZ)
    with _LOCK:
        data = _read(_path())
        changed = 0
        for session in data["sessions"].values():
            touched = False
            tasks = session.get("tasks")
            if isinstance(tasks, list):
                kept = [
                    task
                    for task in tasks
                    if str(task.get("task_id")) != task_id
                ]
                if len(kept) != len(tasks):
                    session["tasks"] = kept
                    touched = True

            proposal = session.get("proposal")
            if isinstance(proposal, dict):
                proposal_tasks = proposal.get("tasks")
                if isinstance(proposal_tasks, list):
                    kept = [
                        task
                        for task in proposal_tasks
                        if str(task.get("task_id")) != task_id
                    ]
                    if len(kept) != len(proposal_tasks):
                        proposal["tasks"] = kept
                        blocks = proposal.get("schedule_draft")
                        if isinstance(blocks, list):
                            proposal["schedule_draft"] = [
                                block
                                for block in blocks
                                if str(block.get("task_id")) != task_id
                            ]
                        touched = True
                if not proposal.get("tasks") and not proposal.get(
                    "schedule_draft"
                ):
                    session["proposal"] = None
                    touched = True

            if touched:
                session["updated_at"] = iso(now)
                changed += 1

        if changed:
            _write(_path(), data)
        return changed


def info() -> dict:
    path = _path()
    with _LOCK:
        count = len(_read(path)["sessions"]) if path.exists() else 0
    return {"file": path.name, "exists": path.exists(), "sessions": count}
