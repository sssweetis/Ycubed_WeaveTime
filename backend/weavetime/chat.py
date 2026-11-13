"""对话入口：先澄清、再给任务草案；永远不直接写任务或日历。

规则：
- 缺截止时间、缺时长、或对象太模糊（"学习""复习"）→ 返回澄清问题，`tasks_preview` 为空；
- 信息齐全 → 返回 `propose`，带任务草案与 `need_confirmation=true`，但仍不落库；
- 用户后续确认由前端调用 `/api/calendar/tasks` 或 `/api/plan/commit` 完成。

这是确定性的规则解析，不调用模型；模型接入后仍应遵守同一返回结构。
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from .week import current_week_start, resolve_week, today

DURATION_PATTERNS = (
    (re.compile(r"(\d+(?:\.\d+)?)\s*(?:小时|钟头|h|H)"), 60),
    (re.compile(r"(\d+)\s*(?:分钟|min|mins)"), 1),
)
WEEKDAYS = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
VAGUE_TITLES = {"学习", "复习", "任务", "事情", "安排", "作业", "准备"}


def _duration(text: str) -> int | None:
    for pattern, factor in DURATION_PATTERNS:
        match = pattern.search(text)
        if match:
            return int(float(match.group(1)) * factor)
    return None


def _deadline(text: str, base: date) -> tuple[str | None, str | None]:
    """返回 (ISO 截止时间, 无法解析时的原因)。"""
    if re.search(r"今天|今晚", text):
        return f"{base.isoformat()}T23:59:00+08:00", None
    if "明天" in text:
        return f"{(base + timedelta(days=1)).isoformat()}T23:59:00+08:00", None
    if "后天" in text:
        return f"{(base + timedelta(days=2)).isoformat()}T23:59:00+08:00", None

    match = re.search(r"(?:周|星期)([一二三四五六日天])", text)
    if match:
        target = WEEKDAYS[match.group(1)]
        delta = (target - base.weekday()) % 7
        if delta == 0 and "前" not in text:
            delta = 7
        day = base + timedelta(days=delta)
        return f"{day.isoformat()}T23:59:00+08:00", None

    match = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]", text)
    if match:
        month, day = int(match.group(1)), int(match.group(2))
        try:
            due = date(base.year, month, day)
        except ValueError:
            return None, f"日期 {month} 月 {day} 日不存在"
        if due < base:
            due = date(base.year + 1, month, day)
        return f"{due.isoformat()}T23:59:00+08:00", None

    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return f"{match.group(0)}T23:59:00+08:00", None

    return None, None


def _title(text: str) -> str:
    cleaned = re.sub(r"\d+(?:\.\d+)?\s*(?:小时|钟头|分钟|h|H|min|mins)", "", text)
    cleaned = re.sub(r"(今天|明天|后天|(?:周|星期)[一二三四五六日天]前?|\d{1,2}\s*月\s*\d{1,2}\s*[日号])", "", cleaned)
    cleaned = re.sub(r"(帮我|我要|我想|安排|排一下|做一下|大概|左右|之前|前)", "", cleaned)
    return cleaned.strip(" ，。！？、,.!?")


def chat(text: str, week_start: str | None = None) -> dict:
    week_day, source = resolve_week(week_start)
    base = today()
    text = (text or "").strip()
    questions: list[dict] = []

    if not text:
        return _clarify(
            week_day,
            source,
            [
                {
                    "id": "q_empty",
                    "question": "把本周要做的事说一下，比如「周五前写完实验报告，大概 4 小时」。",
                    "options": [{"id": "q_empty_a", "label": "我来输入"}],
                    "free_input": True,
                }
            ],
        )

    minutes = _duration(text)
    deadline, date_error = _deadline(text, base)
    title = _title(text)

    if date_error:
        questions.append(
            {
                "id": "q_deadline",
                "question": f"{date_error}，换一个日期？",
                "options": [
                    {"id": "q_deadline_today", "label": "今天"},
                    {"id": "q_deadline_tomorrow", "label": "明天"},
                    {"id": "q_deadline_free", "label": "我自己填"},
                ],
                "free_input": True,
            }
        )
    elif deadline is None:
        questions.append(
            {
                "id": "q_deadline",
                "question": "这件事最晚什么时候要完成？",
                "options": [
                    {"id": "q_deadline_today", "label": "今天"},
                    {"id": "q_deadline_tomorrow", "label": "明天"},
                    {"id": "q_deadline_friday", "label": "本周五"},
                ],
                "free_input": True,
            }
        )

    if minutes is None:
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
    elif minutes > 1440:
        questions.append(
            {
                "id": "q_duration_split",
                "question": f"{minutes // 60} 小时超过单任务上限 24 小时，要不要拆成几个任务？",
                "options": [{"id": "q_duration_split_yes", "label": "拆开"}, {"id": "q_duration_split_no", "label": "先按 24 小时"}],
                "free_input": False,
            }
        )

    if not title or title in VAGUE_TITLES:
        questions.append(
            {
                "id": "q_subject",
                "question": "具体要完成什么？比如「高等数学第三章复习」「实验报告正文」。",
                "options": [{"id": "q_subject_free", "label": "我来填写"}],
                "free_input": True,
            }
        )

    if len(questions) >= 2:
        questions = questions[:2]
    if questions:
        return _clarify(week_day, source, questions, title=title, minutes=minutes, deadline=deadline)

    preview = {
        "task_id": "preview_1",
        "title": title,
        "deadline": deadline,
        "priority": "medium",
        "estimated_minutes": minutes,
        "constraint_type": "hard",
        "dependencies": [],
        "assumed": False,
        "status": "todo",
    }
    return {
        "mode": "propose",
        "week_start": week_day.isoformat(),
        "week_start_source": source,
        "today": base.isoformat(),
        "assistant_message": (
            f"我理解的是：{title}，最晚 {deadline[:10]}，预计 {minutes} 分钟。确认后我再写入任务列表。"
        ),
        "clarifying_questions": [],
        "tasks_preview": [preview],
        "need_confirmation": True,
        "written": False,
    }


def _clarify(week_day, source, questions, *, title="", minutes=None, deadline=None) -> dict:
    return {
        "mode": "clarify",
        "week_start": week_day.isoformat(),
        "week_start_source": source,
        "today": today().isoformat(),
        "assistant_message": "先确认两个信息，确认后我再排，不会提前创建任务。",
        "clarifying_questions": questions,
        "tasks_preview": [],
        "need_confirmation": False,
        "written": False,
        "partial": {"title": title, "estimated_minutes": minutes, "deadline": deadline},
    }
