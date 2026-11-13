"""周规则与任务状态：默认本周、显式周归一、逾期派生。"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from weavetime import store
from weavetime.orchestrator import local_plan
from weavetime.week import current_week_start, derive_status, today


class StoreBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        store.reset()

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)


class TestWeekDefaults(unittest.TestCase):
    def test_plan_without_week_uses_current_week(self):
        response = local_plan(
            {"tasks": [{"task_id": "T1", "title": "写作业", "estimated_minutes": 60}]}
        )
        self.assertEqual(response["week_start"], current_week_start().isoformat())
        self.assertEqual(response["week_start_source"], "today")
        self.assertEqual(response["today"], today().isoformat())

    def test_plan_with_explicit_week_is_normalised(self):
        response = local_plan(
            {
                "week_start": "2026-11-04",  # 周三
                "tasks": [{"task_id": "T1", "title": "写作业", "estimated_minutes": 60}],
            }
        )
        self.assertEqual(response["week_start"], "2026-11-02")
        self.assertEqual(response["week_start_source"], "explicit")

    def test_blocks_fall_inside_current_week(self):
        response = local_plan(
            {"tasks": [{"task_id": "T1", "title": "写作业", "estimated_minutes": 120}]}
        )
        monday = current_week_start()
        sunday = monday + timedelta(days=6)
        for block in response["schedule_draft"]:
            self.assertGreaterEqual(block["date"], monday.isoformat())
            self.assertLessEqual(block["date"], sunday.isoformat())

    def test_bad_week_rejected(self):
        from weavetime.adapter import ContractError

        with self.assertRaises(ContractError):
            local_plan({"week_start": "2026/11/02", "tasks": []})


class TestTaskStatus(StoreBase):
    def test_legacy_pending_becomes_todo(self):
        task = store.add_task("2026-11-02", {"title": "A", "estimated_minutes": 60, "status": "pending"})
        self.assertEqual(task["status"], "todo")

    def test_status_derives_overdue(self):
        past = (today() - timedelta(days=1)).isoformat() + "T23:59:00+08:00"
        task = store.add_task("2026-11-02", {"title": "A", "estimated_minutes": 60, "deadline": past})
        self.assertEqual(task["status"], "overdue")

    def test_done_never_overdue(self):
        past = (today() - timedelta(days=1)).isoformat() + "T23:59:00+08:00"
        task = store.add_task(
            "2026-11-02", {"title": "A", "estimated_minutes": 60, "deadline": past, "status": "done"}
        )
        self.assertEqual(task["status"], "done")

    def test_derive_status_pure_function(self):
        past = (today() - timedelta(days=1)).isoformat() + "T23:59:00+08:00"
        self.assertEqual(derive_status("todo", past), "overdue")
        self.assertEqual(derive_status("doing", past), "overdue")
        self.assertEqual(derive_status("done", past), "done")
        self.assertEqual(derive_status("todo", None), "todo")

    def test_status_choices(self):
        for value in ("todo", "doing", "done"):
            task = store.add_task("2026-11-02", {"title": f"T-{value}", "estimated_minutes": 60, "status": value})
            self.assertEqual(task["status"], value)


if __name__ == "__main__":
    unittest.main()
