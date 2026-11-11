"""重验流程：生成计划 → 用户手改 → /api/validate → 修正后再验。

对应 11/11 任务「接入 /v1/validate 重验流程」的后端部分。
"""

from __future__ import annotations

import unittest

from weavetime.adapter import validate_contract
from weavetime.orchestrator import local_plan

PAYLOAD = {
    "week_start": "2026-11-02",
    "daily_load_limit_minutes": 360,
    "tasks": [
        {
            "task_id": "T1",
            "title": "实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "priority": "high",
            "estimated_minutes": 180,
            "constraint_type": "hard",
            "dependencies": [],
        },
        {
            "task_id": "T2",
            "title": "小组 PPT",
            "deadline": "2026-11-05T18:00:00+08:00",
            "priority": "medium",
            "estimated_minutes": 90,
            "constraint_type": "hard",
            "dependencies": [],
        },
    ],
}


def draft_of(plan: dict) -> list[dict]:
    return [
        {
            "task_id": block["task_id"],
            "date": block["date"],
            "start_time": block["start_time"],
            "end_time": block["end_time"],
        }
        for block in plan["schedule_draft"]
    ]


class TestRevalidateFlow(unittest.TestCase):
    def setUp(self):
        self.plan = local_plan(PAYLOAD)
        self.assertTrue(self.plan["schedule_draft"])
        self.base_payload = {
            "week_start": PAYLOAD["week_start"],
            "tasks": PAYLOAD["tasks"],
            "daily_load_limit_minutes": 360,
        }

    def test_generated_plan_is_valid(self):
        result = validate_contract({**self.base_payload, "schedule_draft": draft_of(self.plan)})
        self.assertTrue(result["valid"], result["errors"])

    def test_hand_edit_causing_overlap_is_rejected(self):
        draft = draft_of(self.plan)
        edited = draft + [
            {
                "task_id": "T2",
                "date": draft[0]["date"],
                "start_time": draft[0]["start_time"],
                "end_time": draft[0]["end_time"],
            }
        ]
        result = validate_contract({**self.base_payload, "schedule_draft": edited})
        self.assertFalse(result["valid"])
        self.assertIn("OVERLAP", [issue["code"] for issue in result["errors"]])

    def test_fixed_draft_passes_again(self):
        draft = draft_of(self.plan)
        overlap = draft + [
            {
                "task_id": "T2",
                "date": draft[0]["date"],
                "start_time": draft[0]["start_time"],
                "end_time": draft[0]["end_time"],
            }
        ]
        self.assertFalse(validate_contract({**self.base_payload, "schedule_draft": overlap})["valid"])
        fixed = draft
        self.assertTrue(validate_contract({**self.base_payload, "schedule_draft": fixed})["valid"])

    def test_deadline_miss_is_reported_after_edit(self):
        draft = draft_of(self.plan)
        late = [
            {
                "task_id": "T1",
                "date": "2026-11-10",
                "start_time": "09:00",
                "end_time": "12:00",
            }
        ]
        result = validate_contract({**self.base_payload, "schedule_draft": draft + late})
        self.assertFalse(result["valid"])
        codes = [issue["code"] for issue in result["errors"]]
        self.assertIn("DEADLINE_MISS", codes)


if __name__ == "__main__":
    unittest.main()
