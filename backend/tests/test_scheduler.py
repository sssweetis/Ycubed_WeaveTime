"""排程器行为测试：直接对 5 条测试样例断言。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from weavetime.models import ScheduleRequest
from weavetime.scheduler import schedule
from weavetime.timeutil import duration_minutes, parse_dt

CASES_PATH = Path(__file__).resolve().parent.parent / "data" / "cases.json"
CASES = {case["id"]: case for case in json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]}


def run(case_id: str):
    request = ScheduleRequest.parse(CASES[case_id]["request"])
    return request, schedule(request)


def blocks_of(plan, task_id: str):
    return sorted((b for b in plan.blocks if b.task_id == task_id), key=lambda b: b.start)


class TestCaseA(unittest.TestCase):
    """竞赛冲刺周：固定课表 + 依赖 + 偏好。"""

    @classmethod
    def setUpClass(cls):
        cls.request, cls.plan = run("case_a")

    def test_all_hard_tasks_scheduled(self):
        self.assertEqual(self.plan.summary["unscheduledCount"], 0)
        self.assertEqual(self.plan.summary["errorCount"], 0)
        self.assertTrue(self.plan.summary["hardConstraintSatisfied"])

    def test_total_minutes_match_estimates(self):
        expected = sum(t.estimate_minutes for t in self.request.tasks)
        self.assertEqual(self.plan.summary["scheduledMinutes"], expected)

    def test_report_finished_before_deadline(self):
        blocks = blocks_of(self.plan, "t_report")
        self.assertTrue(blocks)
        deadline = parse_dt("2026-10-30T18:00:00+08:00")
        self.assertLessEqual(max(b.end for b in blocks), deadline)

    def test_no_block_inside_sleep_window(self):
        for block in self.plan.blocks:
            minutes = block.start.hour * 60 + block.start.minute
            end_minutes = block.end.hour * 60 + block.end.minute
            self.assertGreaterEqual(minutes, 8 * 60, f"{block.task_title} 早于 08:00")
            self.assertLessEqual(end_minutes, 23 * 60, f"{block.task_title} 晚于 23:00")
            self.assertFalse(
                block.start.hour >= 23 or block.end.hour < 8, f"{block.task_title} 落在睡眠时段"
            )

    def test_locked_events_never_overlapped(self):
        for event in self.request.events:
            for start, end in event.occurrences(
                self.request.constraints.horizon_start, self.request.constraints.horizon_end
            ):
                for block in self.plan.blocks:
                    self.assertFalse(
                        block.start < end and start < block.end,
                        f"{block.task_title} 与 {event.title} 重叠",
                    )

    def test_listening_split_into_30_minutes_chunks(self):
        blocks = blocks_of(self.plan, "t_listening")
        self.assertEqual(len(blocks), 3)
        for block in blocks:
            self.assertEqual(block.chunk_minutes, 30)

    def test_unsplittable_task_is_single_block(self):
        blocks = blocks_of(self.plan, "t_entry_form")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].chunk_minutes, 120)

    def test_daily_limit_respected(self):
        self.assertLessEqual(self.plan.summary["maxDailyLoadMinutes"], 360)

    def test_every_block_has_reason_and_evidence(self):
        for block in self.plan.blocks:
            self.assertTrue(block.reason)
            self.assertTrue(block.evidence)
            self.assertIn(block.confidence, {"high", "medium", "low"})

    def test_gap_between_different_tasks(self):
        ordered = sorted(self.plan.blocks, key=lambda b: b.start)
        for prev, nxt in zip(ordered, ordered[1:]):
            if prev.task_id == nxt.task_id:
                continue
            gap = duration_minutes((prev.end, nxt.start))
            self.assertGreaterEqual(gap, 0)


class TestCaseB(unittest.TestCase):
    """考试周 + 跨人依赖。"""

    @classmethod
    def setUpClass(cls):
        cls.request, cls.plan = run("case_b")

    def test_all_hard_tasks_scheduled(self):
        self.assertEqual(self.plan.summary["errorCount"], 0)

    def test_ppt_starts_after_data_ready(self):
        data_blocks = blocks_of(self.plan, "t_teammate_data")
        ppt_blocks = blocks_of(self.plan, "t_ppt")
        self.assertTrue(data_blocks and ppt_blocks)
        self.assertGreaterEqual(min(b.start for b in ppt_blocks), max(b.end for b in data_blocks))

    def test_math_finished_before_exam(self):
        blocks = blocks_of(self.plan, "t_math_review")
        exam = parse_dt("2026-11-11T09:00:00+08:00")
        self.assertTrue(blocks)
        self.assertLessEqual(max(b.end for b in blocks), exam)

    def test_physics_finished_before_exam(self):
        blocks = blocks_of(self.plan, "t_physics_review")
        exam = parse_dt("2026-11-13T09:00:00+08:00")
        self.assertTrue(blocks)
        self.assertLessEqual(max(b.end for b in blocks), exam)

    def test_no_dependency_order_issue(self):
        codes = {i.code for i in self.plan.issues}
        self.assertNotIn("DEPENDENCY_ORDER", codes)


class TestCaseC(unittest.TestCase):
    """多 DDL 冲突：必须敢说排不下。"""

    @classmethod
    def setUpClass(cls):
        cls.request, cls.plan = run("case_c")

    def test_something_is_unscheduled_with_reason(self):
        self.assertGreaterEqual(self.plan.summary["unscheduledCount"], 1)
        for item in self.plan.unscheduled:
            self.assertTrue(item.reason_code)
            self.assertTrue(item.reason)
            self.assertTrue(item.options)

    def test_hard_task_not_partially_placed(self):
        paper = next((u for u in self.plan.unscheduled if u.task_id == "t_paper"), None)
        self.assertIsNotNone(paper)
        self.assertEqual(paper.placed_minutes, 0)
        self.assertEqual(blocks_of(self.plan, "t_paper"), [])

    def test_no_overlap_and_no_overload(self):
        ordered = sorted(self.plan.blocks, key=lambda b: b.start)
        for prev, nxt in zip(ordered, ordered[1:]):
            self.assertLessEqual(prev.end, nxt.start)
        self.assertLessEqual(self.plan.summary["maxDailyLoadMinutes"], 240)

    def test_no_block_after_deadline(self):
        for task in self.request.tasks:
            if task.constraint_level != "hard" or task.deadline is None:
                continue
            for block in blocks_of(self.plan, task.id):
                self.assertLessEqual(block.end, task.deadline, f"{task.title} 超过截止")

    def test_missing_task_reported_as_error(self):
        codes = [i.code for i in self.plan.issues if i.severity == "error"]
        self.assertIn("MISSING_TASK", codes)


class TestCaseD(unittest.TestCase):
    """极简输入：系统估计要标注清楚。"""

    @classmethod
    def setUpClass(cls):
        cls.request, cls.plan = run("case_d")

    def test_scheduled(self):
        self.assertEqual(self.plan.summary["errorCount"], 0)
        self.assertEqual(self.plan.summary["unscheduledCount"], 0)

    def test_evidence_marks_system_estimate(self):
        for block in self.plan.blocks:
            self.assertIn("系统估计", block.evidence)

    def test_every_block_has_reason(self):
        for block in self.plan.blocks:
            self.assertTrue(block.reason)


class TestCaseE(unittest.TestCase):
    """不可行 + 依赖阻塞。"""

    @classmethod
    def setUpClass(cls):
        cls.request, cls.plan = run("case_e")

    def test_reason_codes(self):
        codes = {u.task_id: u.reason_code for u in self.plan.unscheduled}
        self.assertEqual(codes.get("t_early_talk"), "NO_SLOT_BEFORE_DEADLINE")
        self.assertEqual(codes.get("t_defense_ppt"), "DEPENDENCY_BLOCKED")

    def test_soft_task_still_scheduled(self):
        self.assertTrue(blocks_of(self.plan, "t_vocabulary"))

    def test_hard_task_not_partially_placed(self):
        self.assertEqual(blocks_of(self.plan, "t_early_talk"), [])

    def test_missing_hard_tasks_reported(self):
        errors = [i for i in self.plan.issues if i.severity == "error" and i.code == "MISSING_TASK"]
        self.assertGreaterEqual(len(errors), 2)


class TestSchedulerConstraints(unittest.TestCase):
    """90 分钟专注上限与休息缓冲（同一任务的多段之间也要有间隔）。"""

    def test_blocks_within_focus_limit(self):
        for case_id, case in CASES.items():
            request = ScheduleRequest.parse(case["request"])
            plan = schedule(request)
            tasks = {task.id: task for task in request.tasks}
            for block in plan.blocks:
                task = tasks[block.task_id]
                if task.splittable and not task.locked:
                    self.assertLessEqual(
                        block.chunk_minutes,
                        request.constraints.focus_block_minutes,
                        f"{case_id}: {block.task_title} 单块 {block.chunk_minutes} 分钟超过专注上限",
                    )

    def test_buffer_between_every_pair(self):
        for case_id, case in CASES.items():
            request = ScheduleRequest.parse(case["request"])
            plan = schedule(request)
            ordered = sorted(plan.blocks, key=lambda b: (b.start, b.end))
            for prev, nxt in zip(ordered, ordered[1:]):
                if prev.end.date() != nxt.start.date():
                    continue
                gap = int((nxt.start - prev.end).total_seconds() // 60)
                self.assertGreaterEqual(
                    gap,
                    request.constraints.buffer_minutes,
                    f"{case_id}: {prev.task_title} 与 {nxt.task_title} 之间只有 {gap} 分钟",
                )


if __name__ == "__main__":
    unittest.main()
