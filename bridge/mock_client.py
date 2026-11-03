"""桥的 mock 客户端：不连 AgentArts、不花 token，用于本地验证代理链路。

返回结构与契约 v1 一致；`validation_result.status` 固定为 `not_run`，
明确表示"没有真的调用校验/AgentArts"，避免演示时误读。
"""

from __future__ import annotations


def call(payload: dict, headers: dict) -> dict:
    week = payload.get("week_start", "2026-11-02")
    tasks = payload.get("tasks") or []
    blocks = []
    for index, task in enumerate(tasks):
        task_id = task.get("task_id") or f"T{index + 1}"
        start_hour = 8 + index
        end_hour = start_hour + 1
        blocks.append(
            {
                "block_id": f"{task_id}#{week}#0{start_hour}:00",
                "task_id": task_id,
                "title": task.get("title", task_id),
                "date": week,
                "start_time": f"0{start_hour}:00",
                "end_time": f"0{end_hour}:30",
                "chunk_index": 1,
                "minutes": 90,
                "reason": "mock 桥：仅用于验证代理链路，不是真实排程",
                "evidence": ["mock"],
                "confidence": "low",
            }
        )
    return {
        "assistant_message": f"[MOCK 桥] 收到 {len(tasks)} 个任务，返回 {len(blocks)} 个占位时间块。",
        "clarifying_questions": [],
        "tasks": tasks,
        "schedule_draft": blocks,
        "validation_result": {
            "status": "not_run",
            "reason": "mock 桥未调用真实 AgentArts / 校验器",
            "errors": [],
            "warnings": [],
        },
        "need_confirmation": False,
        "bridge": "mock",
    }
