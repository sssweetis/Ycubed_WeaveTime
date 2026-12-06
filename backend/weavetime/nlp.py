"""Deterministic natural-language adapter for the local demo backend.

The browser intentionally sends ``{"message": "..."}``.  The full AgentArts
proxy is kept as a separate path; this module gives the public demo a stable,
offline fallback that still uses the real scheduler and contract layer.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from .timeutil import TZ, monday_of

_WEEKDAY = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
VAGUE_TITLES = {"学习", "复习", "任务", "事情", "安排", "作业", "准备"}


class NeedClarification(ValueError):
    """信息不足，不能进入排程。调用方应把 questions 原样返回给前端。"""

    def __init__(self, message: str, questions: list[dict] | None = None, partial: dict | None = None,
                 code: str = "NEED_CLARIFICATION"):
        super().__init__(message)
        self.message = message
        self.questions = questions or []
        self.partial = partial or {}
        self.code = code


@dataclass
class MessageAnalysis:
    intent: str
    text: str
    title: str | None = None
    duration_minutes: int | None = None
    target_date: str | None = None
    deadline: str | None = None
    window: dict | None = None
    explicit_start: str | None = None
    missing: list[str] = field(default_factory=list)
    questions: list[dict] = field(default_factory=list)
    past: bool = False
    note: str = ""
    target_title: str | None = None
    operation: str = "create"
    confidence: float = 0.9
    allowed_dates: list[str] = field(default_factory=list)
    day_window_start: str | None = None
    day_window_end: str | None = None
    max_chunk_minutes: int | None = None
    daily_cap_minutes: int | None = None

    @property
    def complete(self) -> bool:
        return not self.missing and not self.past and self.intent in ("task", "amend_duration", "update_task")

    def to_dict(self) -> dict:
        return {
            "intent": self.intent,
            "title": self.title,
            "duration_minutes": self.duration_minutes,
            "target_date": self.target_date,
            "deadline": self.deadline,
            "window": self.window,
            "explicit_start": self.explicit_start,
            "missing": list(self.missing),
            "questions": list(self.questions),
            "past": self.past,
            "note": self.note,
            "target_title": self.target_title,
            "operation": self.operation,
            "confidence": self.confidence,
            "allowed_dates": list(self.allowed_dates),
            "day_window_start": self.day_window_start,
            "day_window_end": self.day_window_end,
            "max_chunk_minutes": self.max_chunk_minutes,
            "daily_cap_minutes": self.daily_cap_minutes,
        }


def _safe_date(year: int, month: int, day: int, fallback: datetime) -> datetime:
    try:
        return datetime(year, month, day, tzinfo=TZ)
    except ValueError:
        return fallback


_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_NUM = r"(?:\d{1,2}|[零一二两三四五六七八九十]{1,3})"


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
    cleaned = re.sub(r"^(?:这周|本周|下周|每周)(?![一二三四五六日天])", "", cleaned.strip())
    cleaned = re.sub(r"(?<![\d:])\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?", "", cleaned)
    cleaned = re.sub(r"(?:这|下)?(?:周|星期)[一二三四五六日天]", "", cleaned)
    cleaned = re.sub(r"今天|明天|后天|今晚|明晚|全天|整天", "", cleaned)
    cleaned = re.sub(
        rf"(?:上午|下午|晚上|傍晚|中午|早上|凌晨)?\s*{_CN_NUM}\s*(?::|点|時|时)\s*(?:{_CN_NUM})?\s*(?:到|至|-|~|—)\s*{_CN_NUM}\s*(?::|点|時|时)\s*(?:{_CN_NUM})?",
        "",
        cleaned,
    )
    cleaned = re.sub(r"\d{1,2}\s*[:：]\s*\d{2}", "", cleaned)
    cleaned = re.sub(rf"(上午|下午|晚上|傍晚|中午|早上)?\s*{_CN_NUM}\s*[点時时](?:{_CN_NUM}分?)?", "", cleaned)
    cleaned = re.sub(r"\d+(?:\.\d+)?\s*个?\s*小时|\d+\s*分钟|半小时|预计", "", cleaned)
    cleaned = re.sub(r"(?:应该|该|要)?(?:怎么|如何|怎样)(?:排|安排|规划|做)?[？?]?$", "", cleaned.strip())
    if "上课" in cleaned:
        return "上课"
    cleaned = re.split(r"[，。；;,.!?！？]", cleaned)[0]
    cleaned = re.sub(r"^(请帮我安排|请帮我|帮我安排|我要|我想|请|帮我|安排|去|在|于|到|上|有|参加|进行)[：:\s]*", "", cleaned.strip())
    cleaned = re.sub(r"^(交|完成|写|做|上|有|参加|进行)\s*", "", cleaned)
    cleaned = re.sub(r"(之前|以前|前)$", "", cleaned)
    cleaned = cleaned.replace("*", "").replace("`", "").replace("**", "")
    cleaned = re.sub(r"^(以下信息均为|信息均为)", "", cleaned).strip(" ：:，。")
    if "虚构示例" in cleaned:
        return "虚构示例"
    keyword_match = re.search(r"西安交通大学观光|比赛材料|竞赛申报|实验报告|课程报告|会议|开会|报告|作业|复习|观光|旅行|项目|计划|活动", cleaned)
    if keyword_match:
        matched = keyword_match.group(0)
        if matched in VAGUE_TITLES and len(cleaned.strip()) > len(matched):
            return cleaned.strip()[:40]
        return matched[:18]
    return cleaned[:18] or "安排任务"


def validate_natural_language(message: str) -> None:
    """Reject obvious non-tasks before invoking the scheduler."""
    analysis = analyze_message(message)
    if not analysis.complete:
        question = analysis.questions[0]["question"] if analysis.questions else "请补充任务名称、时长和最晚时间。"
        raise NeedClarification(question, analysis.questions, analysis.to_dict())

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


# ---------------------------------------------------------------- 意图 / 槽位
# 上面的函数服务于 /api/plan 的兼容路径；下面这组是 /api/chat 的唯一入口。

_GREETING = re.compile(r"^(你好|您好|hi|hello|谢谢|在吗|嗯|ok|okay)[!！。,.，\s]*$", re.I)
_HELP = re.compile(r"(怎么用|如何使用|使用说明|能做什么|帮助|help)", re.I)
_CONFIRM = re.compile(r"^(确认|确定|就按这个来|写入|确认写入|可以确认)$")
_AFFIRM = re.compile(r"^(可以|好的|好|行|嗯|是|对|不要|取消)$")
_PERIODS = {
    "凌晨": (0, 6),
    "早上": (6, 9),
    "上午": (8, 12),
    "中午": (11, 14),
    "下午": (12, 18),
    "傍晚": (17, 19),
    "晚上": (18, 23),
}
_DURATION = rf"(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十]{{1,3}})\s*个?\s*(?:小时|钟头)|(?:\d+|[零一二两三四五六七八九十]{{1,3}})\s*分钟|半小时"


@lru_cache(maxsize=1)
def _intent_rules() -> dict:
    path = Path(__file__).with_name("intent_rules.json")
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("rules", {})
    except (OSError, json.JSONDecodeError):
        return {}


def _rule_match(rules: dict, intent: str, text: str) -> bool:
    for pattern in rules.get(intent, []):
        try:
            if re.search(pattern, text, re.I):
                return True
        except re.error:
            continue
    return False


def _parse_period(text: str) -> tuple[str, int, int] | None:
    for word, span in _PERIODS.items():
        if word in text:
            return word, span[0], span[1]
    return None


def _time_source(text: str) -> str:
    """移除截止时间从句，避免把截止 23:59 误当成开始时间。"""
    return re.sub(
        r"(?:截止|deadline|due)\s*(?:到|至|于)?[^，。；;\n]*",
        "",
        text,
        flags=re.I,
    ).strip()


def _parse_time_range(text: str) -> tuple[int, int, int, int] | None:
    match = re.search(
        rf"(?P<h1>{_CN_NUM})\s*(?::|点|時|时)\s*(?P<m1>{_CN_NUM})?\s*(?:到|至|-|~|—)\s*"
        rf"(?P<h2>{_CN_NUM})\s*(?::|点|時|时)\s*(?P<m2>{_CN_NUM})?",
        text,
    )
    if not match:
        return None
    h1, m1 = _cn_number(match.group("h1")), _cn_number(match.group("m1") or "0")
    h2, m2 = _cn_number(match.group("h2")), _cn_number(match.group("m2") or "0")
    period = _parse_period(text[: match.start()])
    if period and period[0] in ("中午", "下午", "晚上", "傍晚") and h1 < 12:
        h1 += 12
    if period and period[0] in ("中午", "下午", "晚上", "傍晚") and h2 < 12:
        h2 += 12
    if not (0 <= h1 <= 23 and 0 <= h2 <= 23 and 0 <= m1 <= 59 and 0 <= m2 <= 59):
        return None
    return h1, m1, h2, m2


def _parse_exact_time(text: str) -> tuple[int, int] | None:
    match = re.search(rf"(?P<hour>{_CN_NUM})\s*[:：]\s*(?P<minute>{_CN_NUM})", text)
    if match:
        hour, minute = _cn_number(match.group("hour")), _cn_number(match.group("minute"))
        return (hour, minute) if 0 <= hour <= 23 and 0 <= minute <= 59 else None
    match = re.search(
        rf"(?P<period>上午|下午|晚上|傍晚|中午|早上|凌晨)?\s*(?P<hour>{_CN_NUM})\s*[点時时]\s*(?P<minute>{_CN_NUM})?\s*分?",
        text,
    )
    if not match:
        return None
    hour = _cn_number(match.group("hour"))
    minute = _cn_number(match.group("minute") or "0")
    if match.group("period") in ("中午", "下午", "晚上", "傍晚") and hour < 12:
        hour += 12
    return (hour, minute) if 0 <= hour <= 23 and 0 <= minute <= 59 else None


def _parse_max_chunk_exact(text: str) -> int | None:
    match = re.search(
        rf"(?:每次|单次|每段)?\s*(?:不超过|最多|最多安排|控制在)\s*(?P<num>{_CN_NUM})\s*个?\s*(?:小时|钟头|分钟)",
        text,
    )
    if not match:
        return None
    unit = match.group(0)
    value = _cn_number(match.group("num"))
    return value * 60 if ("小时" in unit or "钟头" in unit) else value


def _scope_dates(text: str, now: datetime) -> list[str]:
    """解析“本周/下周”或“周一到周五”这类多日范围。"""
    this_monday = monday_of(now).date()
    next_monday = this_monday + timedelta(days=7)

    range_match = re.search(
        r"(?:(下周|这周|本周)\s*)?(?:周|星期)([一二三四五六日天])\s*(?:到|至|-|~)\s*(?:周|星期)([一二三四五六日天])",
        text,
    )
    if range_match:
        prefix = range_match.group(1)
        start_idx = _WEEKDAY[range_match.group(2)]
        end_idx = _WEEKDAY[range_match.group(3)]
        if end_idx < start_idx:
            end_idx += 7
        monday = next_monday if prefix == "下周" else this_monday
        dates = [monday + timedelta(days=start_idx + offset) for offset in range(end_idx - start_idx + 1)]
        if prefix != "下周":
            dates = [day for day in dates if day >= now.date()]
            if not dates:
                dates = [monday + timedelta(days=7 + start_idx + offset) for offset in range(end_idx - start_idx + 1)]
        return [day.isoformat() for day in dates]

    if re.search(r"(?<![周星期])(?:本周|这周|下周)(?![一二三四五六日天])", text):
        monday = next_monday if "下周" in text else this_monday
        dates = [monday + timedelta(days=offset) for offset in range(7)]
        if "下周" not in text:
            dates = [day for day in dates if day >= now.date()]
        if not dates:
            dates = [monday + timedelta(days=7 + offset) for offset in range(7)]
        return [day.isoformat() for day in dates]
    return []


def _parse_duration_exact(text: str) -> int | None:
    if "半小时" in text:
        return 30
    match = re.search(rf"(?P<num>\d+(?:\.\d+)?|[零一二两三四五六七八九十]{{1,3}})\s*个?\s*(?:小时|钟头)", text)
    if match:
        return int(float(_cn_number(match.group("num")) if not match.group("num").replace(".", "", 1).isdigit()
                       else float(match.group("num"))) * 60)
    match = re.search(r"(?P<num>\d+|[零一二两三四五六七八九十]{1,3})\s*分钟", text)
    if match:
        return _cn_number(match.group("num"))
    return None


def _has_deadline_wording(text: str) -> bool:
    """判断日期是在说截止期限，而不是指定当天执行。"""
    return bool(re.search(
        r"(?:截止|最晚|不晚于|ddl|due|(?:周|星期)[一二三四五六日天](?:之前|以前|前))",
        text,
        re.I,
    ))


def infer_schedule_window(text: str, deadline: str | None, duration_minutes: int | None = None) -> dict | None:
    """为旧会话中的任务补出“指定日/时段”窗口，不改变明确的截止期限。"""
    if not text or not deadline or _has_deadline_wording(text):
        return None
    try:
        deadline_dt = datetime.fromisoformat(str(deadline))
    except ValueError:
        return None
    day = deadline_dt.date()
    time_text = _time_source(text)
    time_range = _parse_time_range(time_text)
    if time_range:
        sh, sm, eh, em = time_range
        start = datetime(day.year, day.month, day.day, sh, sm, tzinfo=TZ)
        end = datetime(day.year, day.month, day.day, eh, em, tzinfo=TZ)
        return {"start": start.isoformat(), "end": end.isoformat()} if end > start else None
    exact = _parse_exact_time(time_text)
    if exact and duration_minutes:
        start = datetime(day.year, day.month, day.day, exact[0], exact[1], tzinfo=TZ)
        return {"start": start.isoformat(), "end": (start + timedelta(minutes=duration_minutes)).isoformat()}
    period = _parse_period(time_text)
    if period:
        _, start_h, end_h = period
        start = datetime(day.year, day.month, day.day, start_h, 0, tzinfo=TZ)
        end = datetime(day.year, day.month, day.day, end_h, 0, tzinfo=TZ)
        return {"start": start.isoformat(), "end": end.isoformat()}
    start = datetime(day.year, day.month, day.day, 0, 0, tzinfo=TZ)
    end = datetime(day.year, day.month, day.day, 23, 59, tzinfo=TZ)
    return {"start": start.isoformat(), "end": end.isoformat()}


def _parse_target_date(text: str, now: datetime) -> tuple[date | None, str | None]:
    """只解析用户明确说出的日期；没说返回 (None, None)，不默认今天。"""
    match = re.search(r"(20\d{2})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})", text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3))), None
        except ValueError:
            return None, f"日期 {match.group(1)}-{match.group(2)}-{match.group(3)} 不存在"
    match = re.search(rf"(?P<month>{_CN_NUM})\s*月\s*(?P<day>{_CN_NUM})\s*[日号]?", text)
    if match:
        month, day = _cn_number(match.group("month")), _cn_number(match.group("day"))
        try:
            target = date(now.year, month, day)
            if target < now.date() and month < now.month:
                target = date(now.year + 1, month, day)
            return target, None
        except ValueError:
            return None, f"日期 {month} 月 {day} 日不存在"
    match = re.search(r"(?<!\d)(?P<month>\d{1,2})\s*[./]\s*(?P<day>\d{1,2})(?!\d)", text)
    if match:
        month, day = int(match.group("month")), int(match.group("day"))
        try:
            target = date(now.year, month, day)
            if target < now.date() and month < now.month:
                target = date(now.year + 1, month, day)
            return target, None
        except ValueError:
            return None, f"日期 {month}.{day} 不存在"
    if "后天" in text:
        return now.date() + timedelta(days=2), None
    if "明天" in text or "明晚" in text:
        return now.date() + timedelta(days=1), None
    if "今天" in text or "今晚" in text:
        return now.date(), None
    match = re.search(r"(下)?(?:周|星期)([一二三四五六日天])", text)
    if match:
        monday = monday_of(now).date()
        target = monday + timedelta(days=_WEEKDAY[match.group(2)] + (7 if match.group(1) else 0))
        if target < now.date():
            target += timedelta(days=7)
        return target, None
    return None, None


def _clean_title(text: str) -> str | None:
    cleaned = _parse_title(text)
    cleaned = re.sub(r"[零一二两三四五六七八九十]{1,3}\s*月\s*[零一二两三四五六七八九十]{1,3}\s*[日号]?", "", cleaned)
    cleaned = re.sub(r"(每周|这周|本周|下周)", "", cleaned)
    cleaned = re.sub(r"(上午|下午|晚上|傍晚|中午|早上|凌晨)", "", cleaned)
    cleaned = re.sub(r"^(完|好)", "", cleaned.strip())
    cleaned = re.sub(r"^(前|在|于|到|去)", "", cleaned.strip())
    cleaned = re.sub(r"(?:应该|该|要)?(?:怎么|如何|怎样)(?:排|安排|规划|做)?[？?]?$", "", cleaned.strip())
    cleaned = cleaned.strip(" ：:，。！？、,.!?")
    # “学习/复习”单独出现也可以作为任务名，避免把“学习怎么排”误判成缺任务名。
    if cleaned in {"学习", "复习"}:
        return cleaned
    if not cleaned or cleaned in VAGUE_TITLES or cleaned == "安排任务" or len(cleaned) < 2:
        return None
    return cleaned[:40]


def classify_intent(text: str) -> str:
    compact = re.sub(r"\s+", "", str(text or ""))
    if not compact:
        return "empty"
    rules = _intent_rules()
    if rules:
        if _rule_match(rules, "help", compact):
            return "help"
        if _rule_match(rules, "chitchat", compact) or _rule_match(rules, "thanks", compact):
            return "chitchat"
        if _rule_match(rules, "garbage", compact):
            return "garbage"
        if _rule_match(rules, "confirm", compact):
            return "confirm"
    if _GREETING.match(compact):
        return "chitchat"
    if _HELP.search(compact):
        return "help"
    if _CONFIRM.match(compact):
        return "confirm"
    if re.match(r"^把.+?(改|改到|调整|挪|移到|换成)", compact):
        return "update_task"
    if re.fullmatch(r"[0-9]+", compact):
        return "option"
    date_only = re.fullmatch(
        rf"(今天|今晚|明天|明晚|后天|(?:下)?(?:周|星期)[一二三四五六日天](?:前|之前)?|"
        rf"(?:{_CN_NUM})月(?:{_CN_NUM})[日号]?(?:前|之前)?|"
        rf"20\d{{2}}[-./]\d{{1,2}}[-./]\d{{1,2}}|\d{{1,2}}[./]\d{{1,2}}(?:前|之前)?)",
        compact,
    )
    if date_only:
        return "date_only"
    duration_only = re.fullmatch(rf"(每周|这周|本周|下周)?(?:{_DURATION})", compact)
    if duration_only:
        return "amend_duration"
    if _AFFIRM.match(compact):
        return "affirm"
    return "task"


def _make_questions(missing: list[str], *, past_reason: str | None = None) -> list[dict]:
    questions: list[dict] = []
    if "task_name" in missing:
        questions.append(
            {
                "id": "q_subject",
                "question": "具体要完成什么？比如「高等数学第三章复习」「实验报告正文」。",
                "options": [{"id": "q_subject_free", "label": "我来填写"}],
                "free_input": True,
            }
        )
    if "duration" in missing:
        questions.append(
            {
                "id": "q_duration",
                "question": "大概需要多久？",
                "options": [
                    {"id": "q_duration_30", "label": "30 分钟"},
                    {"id": "q_duration_60", "label": "1 小时"},
                    {"id": "q_duration_120", "label": "2 小时"},
                ],
                "free_input": True,
            }
        )
    if "target_date_range" in missing:
        question = past_reason or "这件事最晚什么时候要完成？"
        questions.append(
            {
                "id": "q_deadline",
                "question": question,
                "options": [
                    {"id": "q_deadline_today", "label": "今天"},
                    {"id": "q_deadline_tomorrow", "label": "明天"},
                    {"id": "q_deadline_friday", "label": "本周五"},
                ],
                "free_input": True,
            }
        )
    return questions[:3]


def analyze_message(text: str, now: datetime | None = None, draft: dict | None = None) -> MessageAnalysis:
    """意图识别 + 槽位合并。纯函数，不写会话、不调用 Scheduler。"""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    text = str(text or "").strip()
    draft = draft or {}
    intent = classify_intent(text)

    if intent == "empty":
        return MessageAnalysis(intent=intent, text=text, questions=[
            {"id": "q_empty", "question": "把本周要做的事说一下，比如「周五前写完实验报告，大概 4 小时」。",
             "options": [{"id": "q_empty_a", "label": "我来输入"}], "free_input": True}
        ], note="empty")
    if intent == "chitchat":
        return MessageAnalysis(intent=intent, text=text, questions=[
            {"id": "q_intro", "question": "你好。告诉我具体要安排什么，比如「周五前写完实验报告，大概 4 小时」。",
             "options": [{"id": "q_intro_free", "label": "我来输入"}], "free_input": True}
        ], note="chitchat")
    if intent == "help":
        return MessageAnalysis(intent=intent, text=text, questions=[
            {"id": "q_help", "question": "把要做的事、预计多久、最晚什么时候说完，我会先给方案，确认后才写入日历。",
             "options": [{"id": "q_help_example", "label": "用示例：周五前交实验报告 4 小时"}], "free_input": True}
        ], note="help")
    if intent == "option":
        return MessageAnalysis(intent=intent, text=text, questions=[
            {"id": "q_option", "question": "这是选项编号。请直接说要做的事和时间，比如「1 小时，周五前交报告」。",
             "options": [{"id": "q_option_free", "label": "我来输入"}], "free_input": True}
        ], note="option")
    if intent == "affirm":
        return MessageAnalysis(intent=intent, text=text, questions=[
            {"id": "q_affirm", "question": "如果要确认方案，请回复「确认」；如果还要改时间或任务，请直接说。",
             "options": [{"id": "q_affirm_free", "label": "我来输入"}], "free_input": True}
        ], note="affirm")
    if intent == "confirm":
        return MessageAnalysis(intent=intent, text=text, note="confirm")
    if intent == "update_task":
        match = re.match(r"^把(.+?)(?:改到|改|调整到|调整|挪到|移到|换成)(.*)$", text)
        if match:
            target, rest = match.group(1).strip(), match.group(2).strip()
            analysis = analyze_message(f"{target} {rest}", now=now, draft=draft)
            analysis.intent = "update_task"
            analysis.operation = "update"
            analysis.target_title = target
            analysis.note = "update_task"
            return analysis
    if intent == "date_only":
        target, date_error = _parse_target_date(text, now)
        title = draft.get("title")
        duration = draft.get("duration_minutes")
        if target is not None and title and duration and not date_error and target >= now.date():
            deadline_dt = datetime(target.year, target.month, target.day, 23, 59, tzinfo=TZ)
            if deadline_dt > now:
                window = None
                if not _has_deadline_wording(text):
                    day_start = datetime(target.year, target.month, target.day, 0, 0, tzinfo=TZ)
                    day_end = datetime(target.year, target.month, target.day, 23, 59, tzinfo=TZ)
                    window = {"start": day_start.isoformat(), "end": day_end.isoformat()}
                return MessageAnalysis(
                    intent="task",
                    text=text,
                    title=title,
                    duration_minutes=duration,
                    target_date=target.isoformat(),
                    deadline=deadline_dt.isoformat(),
                    window=window,
                    questions=[],
                    note="date_only_with_draft",
                )
        questions = _make_questions(["task_name", "duration"], past_reason=date_error)
        return MessageAnalysis(
            intent=intent,
            text=text,
            target_date=target.isoformat() if target else None,
            questions=questions,
            past=bool(date_error),
            note=date_error or "date_only",
        )

    correction_match = re.fullmatch(
        r"(?:改到|改成|调整到|调整成|挪到|移到|从)?\s*"
        r"(?:(?:今天|明天|后天|本周|下周|周[一二三四五六日天]|星期[一二三四五六日天]|上午|下午|中午|晚上)?\s*)?"
        r"(?:\d{1,2}|[零一二两三四五六七八九十]{1,3})\s*(?::|点|时)\s*"
        r"(?:\d{1,2}|[零一二两三四五六七八九十]{1,3})?\s*(?:开始|起)?[。！？!?]*",
        text.strip(),
    )
    draft_correction = bool(draft.get("title") and correction_match)
    if draft_correction:
        title = draft.get("title")
    elif intent == "amend_duration":
        title = draft.get("title") or _clean_title(text)
    else:
        title = _clean_title(text) or draft.get("title")
    duration = _parse_duration_exact(text)
    if duration is None:
        duration = draft.get("duration_minutes")
    max_chunk_minutes = _parse_max_chunk_exact(text) or draft.get("max_chunk_minutes")
    daily_cap_minutes = None
    duration_error = None
    if duration is not None and duration < 15:
        duration_error = "单次任务至少 15 分钟，请重新确认时长。"
        duration = None
    target, date_error = _parse_target_date(text, now)
    scope_dates = _scope_dates(text, now)
    if scope_dates:
        target = date.fromisoformat(scope_dates[0])
    elif target is None and draft.get("target_date"):
        try:
            target = date.fromisoformat(str(draft["target_date"]))
        except ValueError:
            target = None
    time_text = _time_source(text)
    all_day = "全天" in time_text or "整天" in time_text
    explicit_start = _parse_exact_time(time_text)
    time_range = _parse_time_range(time_text)
    period = _parse_period(time_text)
    if explicit_start and period and period[0] in ("中午", "下午", "晚上", "傍晚") and explicit_start[0] < 12:
        explicit_start = (explicit_start[0] + 12, explicit_start[1])
    if not time_range and not explicit_start and not period and draft.get("explicit_start"):
        try:
            drafted_start = datetime.fromisoformat(str(draft["explicit_start"]))
            if target is None or drafted_start.date() == target:
                explicit_start = (drafted_start.hour, drafted_start.minute)
                target = drafted_start.date()
        except ValueError:
            pass
    window = None
    deadline_dt: datetime | None = None
    past_reason = None
    explicit_iso = None
    allowed_dates: list[str] = list(scope_dates)
    day_window_start: str | None = None
    day_window_end: str | None = None
    deadline_wording = _has_deadline_wording(text)

    if date_error:
        past_reason = f"{date_error}，换一个日期？"
    elif allowed_dates:
        last_day = date.fromisoformat(allowed_dates[-1])
        if period:
            _, start_h, end_h = period
            day_window_start = f"{start_h:02d}:00"
            day_window_end = f"{end_h:02d}:00"
            deadline_dt = datetime(last_day.year, last_day.month, last_day.day, end_h, 0, tzinfo=TZ)
        else:
            day_window_start = "08:00"
            day_window_end = "23:00"
            deadline_dt = datetime(last_day.year, last_day.month, last_day.day, 23, 59, tzinfo=TZ)
        if duration and allowed_dates:
            raw_daily = duration / len(allowed_dates)
            daily_cap_minutes = max(30, int((raw_daily + 29) // 30 * 30))
        if deadline_dt <= now:
            past_reason = "这个时间范围已经过去，换一个日期范围？"
    elif target is not None:
        if target < now.date():
            past_reason = f"{target.isoformat()} 已经过去，换一个日期？"
        elif all_day:
            past_reason = "全天安排暂不支持，请给一个具体时间段，例如 10:00–12:00。"
        elif time_range:
            sh, sm, eh, em = time_range
            start_dt = datetime(target.year, target.month, target.day, sh, sm, tzinfo=TZ)
            end_dt = datetime(target.year, target.month, target.day, eh, em, tzinfo=TZ)
            if end_dt <= start_dt:
                past_reason = "结束时间必须晚于开始时间，换一个时间段？"
            elif end_dt <= now:
                past_reason = "这个时间段已经过去，换一个时间？"
            else:
                deadline_dt = end_dt
                window = {"start": start_dt.isoformat(), "end": end_dt.isoformat()}
                duration = int((end_dt - start_dt).total_seconds() // 60)
                explicit_iso = start_dt.isoformat()
        elif explicit_start:
            hour, minute = explicit_start
            start_dt = datetime(target.year, target.month, target.day, hour, minute, tzinfo=TZ)
            if start_dt <= now:
                past_reason = "这个时间已经过去，换一个时间？"
            else:
                explicit_iso = start_dt.isoformat()
                if duration:
                    deadline_dt = start_dt + timedelta(minutes=duration)
                    window = {"start": start_dt.isoformat(), "end": deadline_dt.isoformat()}
        elif period:
            _, start_h, end_h = period
            deadline_dt = datetime(target.year, target.month, target.day, end_h, 0, tzinfo=TZ)
            if deadline_dt <= now:
                past_reason = "这个时间段已经过去，换一个时间？"
            elif not deadline_wording:
                window = {
                    "start": datetime(target.year, target.month, target.day, start_h, 0, tzinfo=TZ).isoformat(),
                    "end": deadline_dt.isoformat(),
                }
        else:
            deadline_dt = datetime(target.year, target.month, target.day, 23, 59, tzinfo=TZ)
            if deadline_dt <= now:
                past_reason = "这个日期已经过去，换一个日期？"
            elif not deadline_wording:
                window = {
                    "start": datetime(target.year, target.month, target.day, 0, 0, tzinfo=TZ).isoformat(),
                    "end": deadline_dt.isoformat(),
                }

    missing: list[str] = []
    if not title:
        missing.append("task_name")
    if not duration:
        missing.append("duration")
    if past_reason:
        missing.append("target_date_range")
    elif deadline_dt is None and not explicit_iso and not allowed_dates:
        missing.append("target_date_range")

    questions = _make_questions(missing, past_reason=past_reason)
    if duration_error:
        questions = [q for q in questions if q.get("id") != "q_duration"]
        questions.insert(
            0,
            {
                "id": "q_duration_min",
                "question": duration_error,
                "options": [
                    {"id": "q_duration_min_15", "label": "15 分钟"},
                    {"id": "q_duration_min_30", "label": "30 分钟"},
                    {"id": "q_duration_min_60", "label": "1 小时"},
                ],
                "free_input": True,
            },
        )
    if title and duration and (deadline_dt or explicit_iso or allowed_dates) and not past_reason:
        questions = []

    return MessageAnalysis(
        intent="amend_duration" if intent == "amend_duration" else "task",
        text=text,
        title=title,
        duration_minutes=duration if duration is not None else None,
        target_date=target.isoformat() if target else None,
        deadline=deadline_dt.isoformat() if deadline_dt else None,
        window=window,
        explicit_start=explicit_iso,
        missing=missing,
        questions=questions,
        past=bool(past_reason),
        note=duration_error or past_reason or ("draft_correction" if draft_correction else ""),
        allowed_dates=allowed_dates,
        day_window_start=day_window_start,
        day_window_end=day_window_end,
        max_chunk_minutes=max_chunk_minutes if isinstance(max_chunk_minutes, int) else None,
        daily_cap_minutes=daily_cap_minutes,
    )


def analysis_to_contract(
    analysis: MessageAnalysis,
    existing_tasks: list[dict[str, Any]] | None = None,
    week_start: str | None = None,
) -> dict[str, Any]:
    if not analysis.complete:
        raise NeedClarification(
            analysis.questions[0]["question"] if analysis.questions else "信息还不完整，先补充一下。",
            analysis.questions,
            analysis.to_dict(),
        )
    assert analysis.deadline and analysis.title and analysis.duration_minutes
    task: dict[str, Any] = {
        "task_id": _next_task_id(existing_tasks),
        "title": analysis.title,
        "deadline": analysis.deadline,
        "priority": "high" if re.search(r"报告|作业|考试|截止|ddl|交", analysis.text, re.I) else "medium",
        "estimated_minutes": analysis.duration_minutes,
        "constraint_type": "hard",
        "dependencies": [],
        "assumed": False,
        "source_text": analysis.text,
    }
    if analysis.explicit_start:
        start = datetime.fromisoformat(analysis.explicit_start)
        task.update(
            {
                "date": start.date().isoformat(),
                "start_time": start.strftime("%H:%M"),
                "end_time": (start + timedelta(minutes=analysis.duration_minutes)).strftime("%H:%M"),
            }
        )
    if analysis.window:
        task["window_start"] = analysis.window["start"]
        task["window_end"] = analysis.window["end"]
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
    existing = [dict(item) for item in (existing_tasks or []) if isinstance(item, dict)]
    first = date.fromisoformat(analysis.target_date) if analysis.target_date else date.today()
    week = monday_of(datetime.combine(first, datetime.min.time(), tzinfo=TZ)).date()
    if week_start:
        try:
            week = date.fromisoformat(week_start)
        except ValueError:
            pass
    horizon_days = max(7, (date.fromisoformat(analysis.deadline[:10]) - week).days + 1)
    return {
        "week_start": week.isoformat(),
        "horizon_days": horizon_days,
        "tasks": existing + [task],
        "calendar_events": [],
        "constraints": {"horizonStart": week.isoformat()},
    }


def analyze_message_set(text: str, now: datetime | None = None, draft: dict | None = None) -> list[MessageAnalysis]:
    """一次返回多条任务；至少覆盖“先 A 再 B，各 1 小时，明天晚上”。"""
    now = (now or datetime.now(TZ)).astimezone(TZ)
    raw = str(text or "").strip()
    match = re.search(r"先(.+?)再(.+?)(?:[，,。；;]|$)", raw)
    if match:
        first, second = match.group(1).strip(), match.group(2).strip()
        suffix = raw[match.end():].strip("，,。；; ")
        duration = _parse_duration_exact(suffix)
        duration_text = f"{duration}分钟" if duration else ""
        # 去掉“各1小时”这类数量词，只保留日期/时段
        date_text = re.sub(r"各?\s*\d+(?:\.\d+)?\s*个?\s*(?:小时|钟头|分钟)|各\s*[零一二两三四五六七八九十]{1,3}\s*个?\s*(?:小时|钟头|分钟)", "", suffix).strip("，,。；; ")
        analyses = [
            analyze_message(f"{title}，{duration_text}，{date_text}", now=now, draft=draft)
            for title in (first, second)
        ]
        if all(analysis.complete for analysis in analyses):
            return analyses
    parts = [
        part.strip("，,。；; ")
        for part in re.split(r"(?:[，,；;]\s*)?(?:另外|还有|同时|以及)\s*", raw)
        if part.strip("，,。；; ")
    ]
    if len(parts) <= 1 and "；" in raw:
        parts = [part.strip() for part in raw.split("；") if part.strip()]
    if len(parts) > 1:
        analyses = [analyze_message(part, now=now, draft=draft) for part in parts]
        if sum(1 for analysis in analyses if analysis.title) >= 2:
            return analyses
    return [analyze_message(raw, now=now, draft=draft)]