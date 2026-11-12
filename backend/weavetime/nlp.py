"""Deterministic natural-language adapter for the local demo backend.

The browser intentionally sends ``{"message": "..."}``.  The full AgentArts
proxy is kept as a separate path; this module gives the public demo a stable,
offline fallback that still uses the real scheduler and contract layer.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .timeutil import TZ, monday_of

_WEEKDAY = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}


def _parse_date(text: str, now: datetime) -> datetime:
    match = re.search(r"(?P<year>20\d{2})\s*[年./-]\s*(?P<month>\d{1,2})\s*[月./-]\s*(?P<day>\d{1,2})", text)
    if match:
        return datetime(int(match.group("year")), int(match.group("month")), int(match.group("day")), tzinfo=TZ)
    match = re.search(r"(?P<month>\d{1,2})\s*[月./-]\s*(?P<day>\d{1,2})\s*日?", text)
    if match:
        return datetime(now.year, int(match.group("month")), int(match.group("day")), tzinfo=TZ)
    match = re.search(r"(下)?(?:周|星期)([一二三四五六日天])", text)
    if match:
        monday = monday_of(now)
        return monday + timedelta(days=_WEEKDAY[match.group(2)] + (7 if match.group(1) else 0))
    if "后天" in text:
        return now + timedelta(days=2)
    if "明天" in text or "明晚" in text:
        return now + timedelta(days=1)
    return now


def _parse_time(text: str) -> tuple[int, int] | None:
    match = re.search(r"(\d{1,2})\s*[:：]\s*(\d{2})", text)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = re.search(r"(上午|下午|晚上|傍晚|中午|早上)?\s*(\d{1,2})\s*[点時时](?:(\d{1,2})分?)?", text)
    if not match:
        return None
    hour = int(match.group(2))
    minute = int(match.group(3) or 0)
    period = match.group(1) or ""
    if period in {"下午", "晚上", "傍晚"} and hour < 12:
        hour += 12
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def _parse_duration(text: str) -> tuple[int, bool]:
    match = re.search(r"(\d+(?:\.\d+)?)\s*个?\s*小时", text)
    if match:
        return max(15, min(480, round(float(match.group(1)) * 60))), True
    match = re.search(r"(\d+)\s*分钟", text)
    if match:
        return max(15, min(480, int(match.group(1)))), True
    if "半小时" in text:
        return 30, True
    return 60, False


def _parse_title(text: str) -> str:
    cleaned = re.sub(r"20\d{2}\s*[年./-]\s*\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?", "", text)
    cleaned = re.sub(r"\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?", "", cleaned)
    cleaned = re.sub(r"(下)?(?:周|星期)[一二三四五六日天]", "", cleaned)
    cleaned = re.sub(r"今天|明天|后天|今晚|明晚", "", cleaned)
    cleaned = re.sub(r"\d{1,2}\s*[:：]\s*\d{2}", "", cleaned)
    cleaned = re.sub(r"(上午|下午|晚上|傍晚|中午|早上)?\s*\d{1,2}\s*[点時时](?:\d{1,2}分?)?", "", cleaned)
    cleaned = re.sub(r"\d+(?:\.\d+)?\s*个?\s*小时|\d+\s*分钟|半小时|预计", "", cleaned)
    cleaned = re.split(r"[，。；;,.!?！？]", cleaned)[0]
    cleaned = re.sub(r"^(请帮我安排|请帮我|帮我安排|我要|我想|请|帮我|安排|去|在|于)[：:\s]*", "", cleaned.strip())
    cleaned = re.sub(r"^(交|完成|写|做)\s*", "", cleaned)
    cleaned = re.sub(r"(之前|以前|前)$", "", cleaned)
    cleaned = cleaned.strip(" ：:，。")
    return cleaned[:40] or "安排任务"


def natural_language_to_contract(message: str, now: datetime | None = None) -> dict[str, Any]:
    """Convert one user sentence into the existing contract-v1 request shape."""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    text = str(message or "").strip()
    target = _parse_date(text, now)
    start_clock = _parse_time(text)
    duration, duration_known = _parse_duration(text)
    title = _parse_title(text)
    if start_clock:
        start = target.replace(hour=start_clock[0], minute=start_clock[1])
        end = start + timedelta(minutes=duration)
    else:
        start = target.replace(hour=19, minute=0)
        end = start + timedelta(minutes=duration)
    hard = bool(re.search(r"截止|交(?:报告|作业|材料)|必须|考试|报告|ddl", text, re.I))
    task: dict[str, Any] = {
        "task_id": "T1",
        "title": title,
        "deadline": end.isoformat(),
        "priority": "high" if hard else "medium",
        "estimated_minutes": duration,
        "constraint_type": "hard" if hard else "soft",
        "dependencies": [],
        "assumed": not duration_known,
        "source_text": text,
    }
    if start_clock:
        task.update({"date": target.date().isoformat(), "start_time": start.strftime("%H:%M"), "end_time": end.strftime("%H:%M")})
    week_start = monday_of(target)
    horizon_days = max(7, (target.date() - week_start.date()).days + 1)
    return {
        "week_start": week_start.date().isoformat(),
        "horizon_days": horizon_days,
        "tasks": [task],
        "calendar_events": [],
        "constraints": {"horizonStart": week_start.date().isoformat()},
    }