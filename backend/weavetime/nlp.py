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


def _safe_date(year: int, month: int, day: int, fallback: datetime) -> datetime:
    try:
        return datetime(year, month, day, tzinfo=TZ)
    except ValueError:
        return fallback


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_NUM = r"(?:\d{1,2}|[零一二三四五六七八九十]{1,3})"


def _cn_number(value: str) -> int:
    if value.isdigit():
        return int(value)
    if value == "十":
        return 10
    if "十" in value:
        left, right = value.split("十", 1)
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    return _CN_DIGITS.get(value, 0)


def _parse_date(text: str, now: datetime) -> datetime:
    match = re.search(
        rf"(?P<year>20\d{{2}})\s*[年./-]\s*(?P<month>{_CN_NUM})\s*[月./-]\s*(?P<day>{_CN_NUM})",
        text,
    )
    if match:
        return _safe_date(int(match.group("year")), _cn_number(match.group("month")), _cn_number(match.group("day")), now)
    year_match = re.search(r"20\d{2}\s*年", text)
    year = int(year_match.group(0).replace("年", "").strip()) if year_match else now.year
    match = re.search(rf"(?P<month>{_CN_NUM})\s*月\s*(?P<day>{_CN_NUM})\s*[日号]?", text)
    if match:
        return _safe_date(year, _cn_number(match.group("month")), _cn_number(match.group("day")), now)
    match = re.search(rf"(?P<month>{_CN_NUM})\s*[./-]\s*(?P<day>{_CN_NUM})", text)
    if match:
        return _safe_date(year, _cn_number(match.group("month")), _cn_number(match.group("day")), now)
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
    match = re.search(r"(?P<hour>\d{1,2}|[零一二三四五六七八九十]{1,3})\s*[:：]\s*(?P<minute>\d{1,2}|[零一二三四五六七八九十]{1,3})", text)
    if match:
        return _cn_number(match.group("hour")), _cn_number(match.group("minute"))
    match = re.search(
        r"(上午|下午|晚上|傍晚|中午|早上)?\s*(?P<hour>\d{1,2}|[零一二三四五六七八九十]{1,3})\s*[点時时](?:(?P<minute>\d{1,2}|[零一二三四五六七八九十]{1,3})\s*分?)?",
        text,
    )
    if not match:
        return None
    hour = _cn_number(match.group("hour"))
    minute = _cn_number(match.group("minute") or "0")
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
    cleaned = cleaned.replace("*", "").replace("`", "").replace("**", "")
    cleaned = re.sub(r"^(以下信息均为|信息均为)", "", cleaned).strip(" ：:，。")
    if "虚构示例" in cleaned:
        return "虚构示例"
    keyword_match = re.search(r"西安交通大学观光|比赛材料|竞赛申报|会议|开会|报告|作业|复习|观光|旅行|项目|计划|活动", cleaned)
    if keyword_match:
        return keyword_match.group(0)[:18]
    return cleaned[:18] or "安排任务"


def validate_natural_language(message: str) -> None:
    """Reject obvious non-tasks before invoking the scheduler."""
    text = str(message or "").strip()
    if not text:
        raise ValueError("没有识别到具体任务。请输入类似“周五下午3点开会1小时”的完整描述。")
    compact = re.sub(r"\s+", "", text)
    core = re.sub(r"[0-9，。！？、,.!?：:；;\"“”‘’\-—…（）()【】\[\]]", "", compact)
    if re.fullmatch(r"(你好|您好|hi|hello|谢谢|在吗|可以|好的|行|嗯|ok|OK)", core):
        raise ValueError("你好。请告诉我具体要安排的事情，例如“周五下午3点开会1小时”。")
    substantive = re.sub(
        r"(今天|明天|后天|今晚|明晚|上午|下午|晚上|傍晚|中午|早上|预计|大概|左右|开始|结束|"
        r"星期[一二三四五六日天]|周[一二三四五六日天]|"
        r"[零一二三四五六七八九十\d]+点|[零一二三四五六七八九十\d]+分钟|"
        r"[零一二三四五六七八九十\d]+个?小时|安排|我要|我想|请|帮我|麻烦|一个|一下)",
        "",
        core,
    )
    if len(substantive) < 2:
        raise ValueError("没有识别到具体任务。请补充“做什么”，例如“周五下午3点开会1小时”。")

def natural_language_to_contract(message: str, now: datetime | None = None, existing_tasks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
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
        "task_id": _next_task_id(existing_tasks),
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
    existing = [dict(item) for item in (existing_tasks or []) if isinstance(item, dict)]
    existing_dates = [_task_date(item) for item in existing]
    first_day = min([target] + [item for item in existing_dates if item is not None])
    week_start = monday_of(first_day)
    horizon_days = max(7, (target.date() - week_start.date()).days + 1)
    for item in existing:
        item_date = _task_date(item)
        if item_date is not None:
            horizon_days = max(horizon_days, (item_date.date() - week_start.date()).days + 1)
    return {
        "week_start": week_start.date().isoformat(),
        "horizon_days": horizon_days,
        "tasks": existing + [task],
        "calendar_events": [],
        "constraints": {"horizonStart": week_start.date().isoformat()},
    }


def _task_date(task: dict[str, Any]) -> datetime | None:
    raw = task.get("date")
    if isinstance(raw, str) and len(raw) >= 10:
        try:
            return datetime.fromisoformat(raw[:10]).replace(tzinfo=TZ)
        except ValueError:
            pass
    raw = task.get("deadline")
    if isinstance(raw, str) and len(raw) >= 10:
        try:
            return datetime.fromisoformat(raw[:10]).replace(tzinfo=TZ)
        except ValueError:
            pass
    return None


def _next_task_id(existing_tasks: list[dict[str, Any]] | None) -> str:
    used = {str(item.get("task_id")) for item in (existing_tasks or []) if isinstance(item, dict)}
    index = 1
    while f"T{index}" in used:
        index += 1
    return f"T{index}"