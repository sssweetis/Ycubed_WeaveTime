"""数据结构与 JSON 解析的单元测试。"""

from __future__ import annotations

import unittest

from weavetime.models import Constraints, ScheduleRequest, SchemaError, Task
from weavetime.timeutil import TZ, parse_dt

VALID_REQUEST = {
    "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00", "horizonDays": 7},
    "events": [
        {
            "id": "e_class",
            "title": "机器学习课",
            "start": "2026-10-26T08:00:00+08:00",
            "end": "2026-10-26T09:40:00+08:00",
            "recurrence": "weekly",
        }
    ],
    "tasks": [
        {
            "id": "t_report",
            "title": "人工智能实验报告",
            "deadline": "2026-10-30T18:00:00+08:00",
            "estimateMinutes": 360,
            "priority": "high",
            "minChunkMinutes": 45,
        }
    ],
}


class TestModels(unittest.TestCase):
    def test_parse_valid_request(self):
        request = ScheduleRequest.parse(VALID_REQUEST)
        self.assertEqual(len(request.tasks), 1)
        self.assertEqual(len(request.events), 1)
        task = request.tasks[0]
        self.assertEqual(task.priority, "high")
        self.assertEqual(task.constraint_level, "hard")
        self.assertTrue(task.splittable)
        self.assertEqual(task.min_chunk_minutes, 45)
        self.assertEqual(task.deadline, parse_dt("2026-10-30T18:00:00+08:00"))

    def test_constraint_defaults(self):
        constraints = Constraints.parse({"horizonStart": "2026-10-26T00:00:00+08:00"}, "$")
        self.assertEqual(constraints.horizon_days, 7)
        self.assertEqual(constraints.sleep_start, 23 * 60 + 30)
        self.assertEqual(constraints.sleep_end, 7 * 60 + 30)
        self.assertEqual(constraints.work_window_start, 8 * 60)
        self.assertEqual(constraints.work_window_end, 23 * 60)
        self.assertEqual(constraints.daily_task_limit_minutes, 360)
        self.assertEqual(constraints.focus_block_minutes, 90)
        self.assertEqual(constraints.buffer_minutes, 15)

    def test_missing_estimate_minutes(self):
        raw = {"tasks": [{"id": "t1", "title": "写报告"}], "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"}}
        with self.assertRaises(SchemaError) as ctx:
            ScheduleRequest.parse(raw)
        self.assertIn("estimateMinutes", ctx.exception.message)

    def test_unknown_field_rejected(self):
        raw = {
            "tasks": [
                {
                    "id": "t1",
                    "title": "写报告",
                    "estimateMinutes": 60,
                    "estimateMintes": 60,  # 故意拼错
                }
            ],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError) as ctx:
            ScheduleRequest.parse(raw)
        self.assertIn("estimateMintes", ctx.exception.message)

    def test_invalid_priority(self):
        raw = {
            "tasks": [{"id": "t1", "title": "写报告", "estimateMinutes": 60, "priority": "urgent"}],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError):
            ScheduleRequest.parse(raw)

    def test_invalid_datetime(self):
        raw = {
            "tasks": [{"id": "t1", "title": "写报告", "estimateMinutes": 60, "deadline": "周五下午"}],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError) as ctx:
            ScheduleRequest.parse(raw)
        self.assertIn("ISO8601", ctx.exception.message)

    def test_duplicate_id(self):
        raw = {
            "tasks": [
                {"id": "t1", "title": "A", "estimateMinutes": 60},
                {"id": "t1", "title": "B", "estimateMinutes": 60},
            ],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError) as ctx:
            ScheduleRequest.parse(raw)
        self.assertIn("重复", ctx.exception.message)

    def test_unknown_dependency(self):
        raw = {
            "tasks": [{"id": "t1", "title": "A", "estimateMinutes": 60, "dependsOn": ["t_missing"]}],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError):
            ScheduleRequest.parse(raw)

    def test_self_dependency(self):
        raw = {
            "tasks": [{"id": "t1", "title": "A", "estimateMinutes": 60, "dependsOn": ["t1"]}],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError):
            ScheduleRequest.parse(raw)

    def test_end_before_start(self):
        raw = {
            "events": [
                {"id": "e1", "title": "会议", "start": "2026-10-26T10:00:00+08:00", "end": "2026-10-26T09:00:00+08:00"}
            ],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        with self.assertRaises(SchemaError):
            ScheduleRequest.parse(raw)

    def test_horizon_start_defaults_to_monday_of_earliest_time(self):
        raw = {
            "tasks": [
                {"id": "t1", "title": "A", "estimateMinutes": 60, "deadline": "2026-10-28T18:00:00+08:00"}
            ]
        }
        request = ScheduleRequest.parse(raw)
        # 2026-10-28 是周三，应回推到周一 2026-10-26
        self.assertEqual(request.constraints.horizon_start.date().isoformat(), "2026-10-26")
        self.assertEqual(request.constraints.horizon_start.tzinfo, TZ)

    def test_naive_datetime_assumed_east8(self):
        raw = {
            "tasks": [{"id": "t1", "title": "A", "estimateMinutes": 60, "deadline": "2026-10-30T18:00:00"}],
            "constraints": {"horizonStart": "2026-10-26T00:00:00+08:00"},
        }
        request = ScheduleRequest.parse(raw)
        self.assertEqual(request.tasks[0].deadline.utcoffset().total_seconds(), 8 * 3600)

    def test_recurrence_expansion(self):
        request = ScheduleRequest.parse(VALID_REQUEST)
        occurrences = request.events[0].occurrences(
            request.constraints.horizon_start, request.constraints.horizon_end
        )
        self.assertEqual(len(occurrences), 1)  # 周期内只有一个周一
        self.assertEqual(occurrences[0][0].date().isoformat(), "2026-10-26")

    def test_priority_rank(self):
        self.assertEqual(Task.parse({"id": "a", "title": "A", "estimateMinutes": 60, "priority": "high"}, "$").priority_rank, 0)
        self.assertEqual(Task.parse({"id": "b", "title": "B", "estimateMinutes": 60, "priority": "low"}, "$").priority_rank, 2)


if __name__ == "__main__":
    unittest.main()
