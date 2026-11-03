"""契约 v1 ↔ 工具内部结构的适配层测试。"""

from __future__ import annotations

import json
import unittest

from weavetime.adapter import (
    ContractError,
    to_contract_response,
    to_schedule_request,
    validate_contract,
)
from weavetime.models import ScheduleRequest
from weavetime.orchestrator import local_plan
from weavetime.scheduler import schedule

CONTRACT_REQUEST = {
    "week_start": "2026-11-02",
    "daily_load_limit_minutes": 360,
    "calendar_events": [
        {"event_id": "e_ml", "title": "机器学习课", "date": "2026-11-03", "start_time": "08:00", "end_time": "09:40"}
    ],
    "tasks": [
        {
            "task_id": "T1",
            "title": "人工智能实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "priority": "urgent",
            "estimated_minutes": 240,
            "constraint_type": "hard",
            "dependencies": [],
            "assumed": True,
        },
        {
            "task_id": "T2",
            "title": "竞赛作品信息表",
            "deadline": "2026-11-05",
            "priority": "high",
            "estimated_minutes": 90,
            "constraint_type": "hard",
            "dependencies": ["T1"],
        },
    ],
}


class TestContractToTool(unittest.TestCase):
    def test_maps_fields(self):
        request = ScheduleRequest.parse(to_schedule_request(CONTRACT_REQUEST))
        report, form = request.tasks
        self.assertEqual(report.id, "T1")
        self.assertEqual(report.estimate_minutes, 240)
        self.assertEqual(report.priority, "high")  # urgent -> high
        self.assertEqual(report.estimate_source, "model")  # assumed -> model
        self.assertEqual(report.constraint_level, "hard")
        self.assertEqual(form.depends_on, ["T1"])
        self.assertEqual(form.deadline.day, 5)
        self.assertEqual((form.deadline.hour, form.deadline.minute), (23, 59))  # 纯日期补到当天 23:59

    def test_maps_calendar_event(self):
        request = ScheduleRequest.parse(to_schedule_request(CONTRACT_REQUEST))
        event = request.events[0]
        self.assertEqual(event.id, "e_ml")
        self.assertEqual(event.start.strftime("%H:%M"), "08:00")
        self.assertEqual(event.end.strftime("%H:%M"), "09:40")

    def test_rejects_bad_priority(self):
        bad = json.loads(json.dumps(CONTRACT_REQUEST))
        bad["tasks"][0]["priority"] = "asap"
        with self.assertRaises(ContractError):
            to_schedule_request(bad)

    def test_rejects_missing_estimate(self):
        bad = json.loads(json.dumps(CONTRACT_REQUEST))
        bad["tasks"][0].pop("estimated_minutes")
        with self.assertRaises(ContractError):
            to_schedule_request(bad)

    def test_rejects_missing_task_id(self):
        bad = json.loads(json.dumps(CONTRACT_REQUEST))
        bad["tasks"][0].pop("task_id")
        with self.assertRaises(ContractError):
            to_schedule_request(bad)


class TestToolToContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = ScheduleRequest.parse(to_schedule_request(CONTRACT_REQUEST))
        cls.plan = schedule(cls.request)
        cls.response = to_contract_response(cls.plan, cls.request, echo_tasks=CONTRACT_REQUEST["tasks"])

    def test_response_shape(self):
        for key in (
            "assistant_message",
            "clarifying_questions",
            "tasks",
            "schedule_draft",
            "validation_result",
            "need_confirmation",
        ):
            self.assertIn(key, self.response)

    def test_block_fields_and_key_rule(self):
        blocks = self.response["schedule_draft"]
        self.assertTrue(blocks)
        for block in blocks:
            self.assertEqual(block["block_id"], f"{block['task_id']}#{block['date']}#{block['start_time']}")
            self.assertIsInstance(block["evidence"], list)
            self.assertIn(block["confidence"], {"high", "medium", "low"})
            self.assertRegex(block["start_time"], r"^\d{2}:\d{2}$")

    def test_status_pass(self):
        self.assertEqual(self.response["validation_result"]["status"], "pass")
        self.assertFalse(self.response["need_confirmation"])

    def test_echo_tasks_keep_contract_fields(self):
        first = self.response["tasks"][0]
        self.assertEqual(first["task_id"], "T1")
        self.assertEqual(first["priority"], "urgent")  # 回显不降级
        self.assertTrue(first["assumed"])

    def test_deterministic_output(self):
        again = to_contract_response(schedule(self.request), self.request, echo_tasks=CONTRACT_REQUEST["tasks"])
        self.assertEqual(self.response["plan_fingerprint"], again["plan_fingerprint"])
        self.assertEqual(self.response["schedule_draft"], again["schedule_draft"])

    def test_evidence_marks_system_estimate(self):
        for block in self.response["schedule_draft"]:
            if block["task_id"] == "T1":
                self.assertTrue(any("系统估计" in item for item in block["evidence"]))


class TestInfeasible(unittest.TestCase):
    def test_status_fail_and_need_confirmation(self):
        payload = {
            "week_start": "2026-11-02",
            "tasks": [
                {
                    "task_id": "T_late",
                    "title": "临时汇报",
                    "deadline": "2026-11-02T09:00:00+08:00",
                    "priority": "high",
                    "estimated_minutes": 120,
                    "constraint_type": "hard",
                    "dependencies": [],
                }
            ],
        }
        response = local_plan(payload)
        self.assertEqual(response["validation_result"]["status"], "fail")
        self.assertTrue(response["need_confirmation"])
        self.assertEqual(response["schedule_draft"], [])
        self.assertTrue(response["validation_result"]["errors"])


class TestContractValidate(unittest.TestCase):
    def test_valid_draft(self):
        response = local_plan(CONTRACT_REQUEST)
        payload = {
            "tasks": CONTRACT_REQUEST["tasks"],
            "calendar_events": CONTRACT_REQUEST["calendar_events"],
            "daily_load_limit_minutes": 360,
            "week_start": "2026-11-02",
            "schedule_draft": response["schedule_draft"],
        }
        result = validate_contract(payload)
        self.assertTrue(result["valid"], result["errors"])
        self.assertEqual(result["errors"], [])
        self.assertGreater(result["metrics"]["scheduled_minutes"], 0)

    def test_overlap_detected(self):
        payload = {
            "tasks": CONTRACT_REQUEST["tasks"][:1],
            "week_start": "2026-11-02",
            "schedule_draft": [
                {"task_id": "T1", "date": "2026-11-02", "start_time": "09:00", "end_time": "11:00"},
                {"task_id": "T1", "date": "2026-11-02", "start_time": "10:00", "end_time": "12:00"},
            ],
        }
        result = validate_contract(payload)
        self.assertFalse(result["valid"])
        self.assertTrue(any(e["code"] == "OVERLAP" for e in result["errors"]))

    def test_warnings_only_still_valid(self):
        """只有 warning（任务间隔不足）时 valid 仍为 True，供前端区分"通过但有提醒"。"""
        payload = {
            "week_start": "2026-11-02",
            "tasks": [
                {
                    "task_id": "T1",
                    "title": "A",
                    "estimated_minutes": 60,
                    "constraint_type": "hard",
                    "dependencies": [],
                    "deadline": "2026-11-06T18:00:00+08:00",
                },
                {
                    "task_id": "T2",
                    "title": "B",
                    "estimated_minutes": 60,
                    "constraint_type": "hard",
                    "dependencies": [],
                    "deadline": "2026-11-06T18:00:00+08:00",
                },
            ],
            "schedule_draft": [
                {"task_id": "T1", "date": "2026-11-02", "start_time": "09:00", "end_time": "10:00"},
                {"task_id": "T2", "date": "2026-11-02", "start_time": "10:05", "end_time": "11:05"},
            ],
        }
        result = validate_contract(payload)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(any(w["code"] == "BUFFER_VIOLATION" for w in result["warnings"]))


if __name__ == "__main__":
    unittest.main()
