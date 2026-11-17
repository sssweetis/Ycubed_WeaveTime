"""无状态对话适配器（兼容旧测试/旧调用）。

真正的会话状态在 ``chat_flow`` + ``sessions``；这个模块只保留一个纯函数
``chat(text)``，用于旧调用和单元测试。它不写任何存储。
"""

from __future__ import annotations

from datetime import datetime

from .nlp import NeedClarification, analysis_to_contract, analyze_message
from .orchestrator import local_plan
from .timeutil import TZ
from .week import resolve_week, today


def chat(text: str, week_start: str | None = None) -> dict:
    now = datetime.now(TZ)
    analysis = analyze_message(text, now=now)
    week_day, source = resolve_week(week_start)

    if not analysis.complete:
        questions = analysis.questions or [
            {
                "id": "q_intro",
                "question": "请补充任务名称、预计时长和最晚完成时间。",
                "options": [{"id": "q_intro_free", "label": "我来输入"}],
                "free_input": True,
            }
        ]
        return {
            "mode": "clarify",
            "type": "clarification",
            "week_start": week_day.isoformat(),
            "week_start_source": source,
            "today": today().isoformat(),
            "assistant_message": questions[0]["question"],
            "clarifying_questions": questions,
            "tasks_preview": [],
            "need_confirmation": False,
            "written": False,
            "partial": analysis.to_dict(),
        }

    try:
        contract = analysis_to_contract(analysis, week_start=week_start)
    except NeedClarification as exc:
        return {
            "mode": "clarify",
            "type": "clarification",
            "week_start": week_day.isoformat(),
            "week_start_source": source,
            "today": today().isoformat(),
            "assistant_message": exc.message,
            "clarifying_questions": exc.questions,
            "tasks_preview": [],
            "need_confirmation": False,
            "written": False,
            "partial": exc.partial,
        }

    response = local_plan(contract)
    return {
        "mode": "propose",
        "type": "proposal",
        "week_start": response.get("week_start") or week_day.isoformat(),
        "week_start_source": response.get("week_start_source") or source,
        "today": today().isoformat(),
        "assistant_message": response.get("assistant_message"),
        "clarifying_questions": [],
        "tasks_preview": contract["tasks"],
        "schedule_draft": response.get("schedule_draft") or [],
        "unscheduled": response.get("unscheduled") or [],
        "validation_result": response.get("validation_result"),
        "need_confirmation": True,
        "written": False,
        "partial": analysis.to_dict(),
    }
