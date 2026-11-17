"""校验器测试：每一种违约都要能被确定性代码抓到。"""

from __future__ import annotations

import unittest
from datetime import datetime

from weavetime.models import Issue, PlanBlock, ScheduleRequest
from weavetime.timeutil import TZ, parse_dt
from weavetime.validator import validate

REQUEST = {
    "constraints": {
        "horizonStart": "2026-10-26T00:00:00+08:00",
        "horizonDays": 7,
        "sleepStart": "23:30",
        "sleepEnd": "07:30",
        "workWindowStart": "08:00",
        "workWindowEnd": "23:00",
        "dailyTaskLimitMinutes": 240,
        "focusBlockMinutes": 90,
        "bufferMinutes": 15,
    },
    "events": [
        {
            "id": "e_class",
            "title": "机器学习课",
            "start": "2026-10-26T08:00:00+08:00",
            "end": "2026-10-26T09:40:00+08:00",
            "recurrence": "none",
        }
    ],
    "tasks": [
        {
            "id": "t_a",
            "title": "任务A",
            "deadline": "2026-10-27T18:00:00+08:00",
            "estimateMinutes": 120,
            "minChunkMinutes": 30,
        },
        {
            "id": "t_b",
            "title": "任务B",
            "deadline": "2026-10-27T18:00:00+08:00",
            "estimateMinutes": 60,
            "minChunkMinutes": 30,
            "dependsOn": ["t_a"],
        },
    ],
}


def block(task_id: str, title: str, start: str, end: str, chunk_minutes: int | None = None, index: int = 1) -> PlanBlock:
    start_dt, end_dt = parse_dt(start), parse_dt(end)
    return PlanBlock(
        task_id=task_id,
        task_title=title,
        start=start_dt,
        end=end_dt,
        chunk_index=index,
        chunk_minutes=chunk_minutes or duration(start_dt, end_dt),
        reason="测试",
        evidence="测试",
        confidence="high",
    )


def duration(start, end) -> int:
    return int((end - start).total_seconds() // 60)


def codes(blocks) -> list[str]:
    request = ScheduleRequest.parse(REQUEST)
    return [i.code for i in validate(request, blocks)]


class TestValidator(unittest.TestCase):
    def test_clean_plan_has_no_error(self):
        blocks = [
            block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T12:00:00+08:00"),
            block("t_b", "任务B", "2026-10-26T13:00:00+08:00", "2026-10-26T14:00:00+08:00"),
        ]
        request = ScheduleRequest.parse(REQUEST)
        issues = validate(request, blocks)
        self.assertEqual([i for i in issues if i.severity == "error"], [])

    def test_overlap_detected(self):
        blocks = [
            block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T12:00:00+08:00"),
            block("t_b", "任务B", "2026-10-26T11:00:00+08:00", "2026-10-26T12:00:00+08:00"),
        ]
        self.assertIn("OVERLAP", codes(blocks))

    def test_dependency_order_detected(self):
        blocks = [
            block("t_a", "任务A", "2026-10-26T14:00:00+08:00", "2026-10-26T16:00:00+08:00"),
            block("t_b", "任务B", "2026-10-26T10:00:00+08:00", "2026-10-26T11:00:00+08:00"),
        ]
        self.assertIn("DEPENDENCY_ORDER", codes(blocks))

    def test_deadline_miss_detected(self):
        blocks = [block("t_a", "任务A", "2026-10-27T16:00:00+08:00", "2026-10-27T19:00:00+08:00")]
        self.assertIn("DEADLINE_MISS", codes(blocks))

    def test_daily_overload_detected(self):
        blocks = [
            block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T12:00:00+08:00"),
            block("t_b", "任务B", "2026-10-26T13:00:00+08:00", "2026-10-26T18:00:00+08:00"),
        ]
        self.assertIn("DAILY_OVERLOAD", codes(blocks))

    def test_sleep_violation_detected(self):
        blocks = [block("t_a", "任务A", "2026-10-26T23:00:00+08:00", "2026-10-27T00:30:00+08:00")]
        found = codes(blocks)
        self.assertTrue({"SLEEP_VIOLATION", "WORKWINDOW_VIOLATION"} & set(found))

    def test_event_conflict_detected(self):
        blocks = [block("t_a", "任务A", "2026-10-26T08:30:00+08:00", "2026-10-26T10:00:00+08:00")]
        self.assertIn("EVENT_CONFLICT", codes(blocks))

    def test_buffer_violation_is_warning(self):
        blocks = [
            block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T11:00:00+08:00"),
            block("t_b", "任务B", "2026-10-26T11:05:00+08:00", "2026-10-26T12:00:00+08:00"),
        ]
        request = ScheduleRequest.parse(REQUEST)
        issues = validate(request, blocks)
        buffer_issues = [i for i in issues if i.code == "BUFFER_VIOLATION"]
        self.assertEqual(len(buffer_issues), 1)
        self.assertEqual(buffer_issues[0].severity, "warning")

    def test_missing_task_severity_follows_constraint_level(self):
        request = ScheduleRequest.parse(REQUEST)
        issues = validate(request, [block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T12:00:00+08:00")])
        missing = [i for i in issues if i.code == "MISSING_TASK"]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0].severity, "error")  # t_b 是硬约束

    def test_soft_task_missing_is_warning(self):
        raw = {
            "constraints": REQUEST["constraints"],
            "tasks": [
                {"id": "t_soft", "title": "软任务", "estimateMinutes": 60, "constraintLevel": "soft"},
            ],
        }
        request = ScheduleRequest.parse(raw)
        issues = validate(request, [])
        self.assertEqual([i.code for i in issues], ["MISSING_TASK"])
        self.assertEqual(issues[0].severity, "warning")

    def test_min_chunk_violation_only_for_non_last_chunk(self):
        blocks = [
            block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T10:20:00+08:00", index=1),
            block("t_a", "任务A", "2026-10-26T11:00:00+08:00", "2026-10-26T13:00:00+08:00", index=2),
        ]
        # 末段可以短，非末段 20 分钟 < 30 分钟最小块 -> 必须报错
        self.assertIn("MIN_CHUNK_VIOLATION", codes(blocks))

    def test_issue_serialization(self):
        issue = Issue(code="TEST", severity="error", message="测试", task_ids=["t_a"])
        data = issue.to_dict()
        self.assertEqual(data["code"], "TEST")
        self.assertEqual(data["taskIds"], ["t_a"])
        self.assertNotIn("start", data)

    def test_past_time_only_checked_when_now_given(self):
        past_block = block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T12:00:00+08:00")
        request = ScheduleRequest.parse(REQUEST)
        self.assertNotIn("PAST_TIME", [i.code for i in validate(request, [past_block])])
        issues = validate(request, [past_block], now=datetime(2026, 11, 17, 10, 0, tzinfo=TZ))
        self.assertIn("PAST_TIME", [i.code for i in issues])

    def test_total_duration_overbooked(self):
        # 任务A 预计 120 分钟，却排了 150 分钟
        blocks = [block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T12:30:00+08:00")]
        self.assertIn("TOTAL_DURATION_MISMATCH", codes(blocks))

    def test_total_duration_short_is_warning(self):
        blocks = [block("t_a", "任务A", "2026-10-26T10:00:00+08:00", "2026-10-26T11:00:00+08:00")]
        request = ScheduleRequest.parse(REQUEST)
        issues = [i for i in validate(request, blocks) if i.code == "TOTAL_DURATION_SHORT"]
        self.assertTrue(issues)
        self.assertEqual(issues[0].severity, "warning")


if __name__ == "__main__":
    unittest.main()
