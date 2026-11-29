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
    r"截止|提交|交(?:作业|报告|材料|论文)|报名|考试|会议|开会|作业|实验报告|课程论文|答辩|DDL|deadline",
    re.I,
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
    for sentence in _sentences(text):
        if not TASK_WORDS.search(sentence):
            continue
        analysis = analyze_message(sentence, now=now)
        title = (analysis.title or "").strip()
        if not title:
            # 文档里的句子通常以“请于/关于”开头，去掉这些壳再取一次
            cleaned = re.sub(r"^(请|关于|通知|各位|同学)[：:\s]*", "", sentence)
            analysis = analyze_message(cleaned, now=now)
            title = (analysis.title or "").strip()
        if not title or title in seen:
            continue
        seen.add(title)
        duration = _parse_duration_exact(sentence)
        deadline = analysis.deadline if analysis.complete or analysis.deadline else None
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
                "deadline_text": sentence if TASK_WORDS.search(sentence) else "",
                "resolved_deadline": deadline,
                "estimated_minutes": duration,
                "confidence": confidence,
                "source_page": 1,
                "source_quote": sentence[:300],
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
