# -*- coding: utf-8 -*-
"""文档 -> 候选任务（确定性规则版）。

没有模型/OCR 时也要安全：只抽取明确写出的任务，缺字段就留在 missing 里，
绝不猜日期、猜时长，也绝不调用排程器或写日历。
"""

from __future__ import annotations

import re
from datetime import datetime

from .nlp import analyze_message, _parse_duration_exact
from .timeutil import TZ

TASK_WORDS = re.compile(
    r"提交|上传|完成|交(?:作业|报告|材料|论文)|报名|考试|会议|开会|作业|实验报告|课程论文|答辩|视频|DDL|deadline",
    re.I,
)
HEADER_ROW = re.compile(
    r"^(?:考核项|提交内容|任务|事项)\s*\|\s*(?:截止时间|截止日期|日期)",
    re.I,
)
LIST_PREFIX = re.compile(r"^\s*(?:\d+[.、)]|[一二三四五六七八九十]+[.、)])\s*")
DEADLINE_EXPRESSION = re.compile(
    r"20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}|\d{1,2}\s*月\s*\d{1,2}\s*[日号]?|"
    r"今天|明天|后天|(?:下)?(?:周|星期)[一二三四五六日天]"
)
CLASSIFY = {
    "课程通知": re.compile(r"课程|上课|调课|停课|教室|教师|学期"),
    "课程大纲": re.compile(r"大纲|教学计划|考核方式|课程目标|学分|教材"),
    "比赛通知": re.compile(r"比赛|竞赛|大赛|报名|赛道|作品"),
    "会议纪要": re.compile(r"会议|纪要|参会|议程|讨论|决议"),
}


def classify_document(text: str, filename: str = "") -> str:
    sample = f"{filename}\n{text[:3000]}"
    for kind, pattern in CLASSIFY.items():
        if pattern.search(sample):
            return kind
    return "普通资料"


def _sentences(text: str) -> list[str]:
    parts = re.split(r"[\n\r]+|(?<=[。！？；;])", text)
    return [part.strip(" \t-•·") for part in parts if part and part.strip()]


def _clock_from_tail(tail: str) -> tuple[int, int] | None:
    match = re.search(
        r"(上午|下午|晚上|傍晚|中午|早上)?\s*(\d{1,2})\s*[:：点时]\s*(\d{1,2})?",
        tail,
    )
    if not match:
        return None
    hour = int(match.group(2))
    minute = int(match.group(3) or 0)
    if match.group(1) in ("下午", "晚上", "傍晚") and hour < 12:
        hour += 12
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return hour, minute
    return None


def _explicit_deadline(sentence: str, now: datetime) -> str | None:
    """提取文档明确写出的日期；不把计划时长误当开始时间。"""
    full = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", sentence)
    if full:
        year, month, day = (int(part) for part in full.groups())
        tail = sentence[full.end() : full.end() + 30]
        clock = _clock_from_tail(tail)
        try:
            if clock:
                hour, minute = clock
                return datetime(year, month, day, hour, minute, tzinfo=TZ).isoformat()
            return datetime(year, month, day, 23, 59, tzinfo=TZ).isoformat()
        except ValueError:
            return None

    chinese = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", sentence)
    if chinese:
        month, day = int(chinese.group(1)), int(chinese.group(2))
        tail = sentence[chinese.end() : chinese.end() + 30]
        clock = _clock_from_tail(tail)
        try:
            if clock:
                hour, minute = clock
                return datetime(now.year, month, day, hour, minute, tzinfo=TZ).isoformat()
            return datetime(now.year, month, day, 23, 59, tzinfo=TZ).isoformat()
        except ValueError:
            return None
    return None


def extract_candidates(
    text: str,
    filename: str = "",
    *,
    uploaded_at: datetime | None = None,
    document_date: str | None = None,
) -> dict:
    now = (uploaded_at or datetime.now(TZ)).astimezone(TZ)
    if document_date:
        try:
            now = datetime.fromisoformat(document_date).replace(tzinfo=TZ)
        except ValueError:
            pass
    if not text.strip():
        return {"document_type": classify_document(text, filename), "candidates": [], "ocr_required": True}

    candidates: list[dict] = []
    seen: set[str] = set()
    for raw_sentence in _sentences(text):
        sentence = LIST_PREFIX.sub("", raw_sentence).strip()
        if HEADER_ROW.search(sentence):
            continue
        if re.match(r"^(?:提交方式|提交地点|提交平台|提交时间|发布日期|截止时间|考核项|说明|地点|备注)[：:]", sentence):
            continue
        if "按截止时间完成" in sentence and not re.search(
            r"提交|交(?:作业|报告|材料|论文)|报名|考试|作业|实验报告|答辩",
            sentence,
        ):
            continue
        if not TASK_WORDS.search(sentence):
            continue

        duration = _parse_duration_exact(sentence)
        has_deadline_expression = bool(DEADLINE_EXPRESSION.search(sentence))
        if "每周" in sentence or "每月" in sentence:
            has_deadline_expression = False
        has_action = bool(
            re.search(
                r"提交|上传|完成|报名|考试|答辩|开会|会议|作业|实验报告|课程论文|每周",
                sentence,
            )
        )
        if not has_deadline_expression and duration is None and not has_action:
            continue
        if (
            not has_deadline_expression
            and duration is None
            and re.search(r"(通知|大纲|纪要|说明|安排)$", sentence)
        ):
            continue
        if (
            not has_deadline_expression
            and duration is None
            and re.match(r"^请(?:同学们|大家|各)", sentence)
        ):
            continue

        cells = [part.strip() for part in sentence.split("|")] if "|" in sentence else []
        title = cells[0] if cells and cells[0] else ""
        submit_match = re.search(r"(?:提交|上传|报名)\s*([^，。；;\n]{2,30})", sentence)
        if not title and submit_match:
            title = submit_match.group(1).strip()
        if not title and re.search(r"：|:(?!\d)", sentence):
            prefix = re.split(r"：|:(?!\d)", sentence, maxsplit=1)[0].strip()
            if prefix and not re.search(r"(通知|大纲|纪要|说明|安排)$", prefix):
                title = prefix
        analysis = analyze_message(sentence, now=now)
        if not title:
            title = (analysis.title or "").strip()
        if not title:
            cleaned = re.sub(r"^(请|关于|通知|各位|同学)[：:\s]*", "", sentence)
            analysis = analyze_message(cleaned, now=now)
            title = (analysis.title or "").strip()
        if not title or title in seen:
            continue
        seen.add(title)

        deadline = _explicit_deadline(sentence, now)
        if not deadline and has_deadline_expression:
            deadline = analysis.deadline if analysis.deadline else None

        missing = []
        if not deadline:
            missing.append("deadline")
        if duration is None:
            missing.append("estimated_minutes")
        confidence = 0.85 if deadline and duration else 0.7 if deadline or duration else 0.5
        candidates.append(
            {
                "candidate_id": f"c{len(candidates) + 1}",
                "title": title,
                "deadline_text": raw_sentence,
                "resolved_deadline": deadline,
                "estimated_minutes": duration,
                "confidence": confidence,
                "source_page": 1,
                "source_quote": raw_sentence[:300],
                "missing": missing,
            }
        )
        if len(candidates) >= 10:
            break

    return {
        "document_type": classify_document(text, filename),
        "candidates": candidates,
        "ocr_required": False,
        "reference_time": now.isoformat(),
    }