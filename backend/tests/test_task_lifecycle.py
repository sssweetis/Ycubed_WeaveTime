"""任务生命周期：编辑、删除、改截止、合并、重新校验与“坏请求不落库”。"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from weavetime import store
from weavetime.service import handle_plan_commit, handle_plan_regenerate, handle_tasks_merge, handle_task_update
from weavetime.store import StoreError

WEEK = "2026-11-02"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        store.reset()
        self.t1 = store.add_task(WEEK, {"task_id": "T1", "title": "A", "estimated_minutes": 120, "deadline": "2026-11-06T18:00:00+08:00"})
        self.t2 = store.add_task(WEEK, {"task_id": "T2", "title": "B", "estimated_minutes": 60, "deadline": "2026-11-07T18:00:00+08:00"})

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)

    def commit(self):
        plan = handle_plan_regenerate({"week_start": WEEK})[1]
        handle_plan_commit({"week_start": WEEK, "schedule_draft": plan["schedule_draft"]})
        return plan


class TestEditDelete(Base):
    def test_edit_deadline_and_priority(self):
        task = store.update_task(WEEK, "T1", {"deadline": "2026-11-05T12:00:00+08:00", "priority": "urgent"})
        self.assertEqual(task["deadline"], "2026-11-05T12:00:00+08:00")
        self.assertEqual(task["priority"], "urgent")

    def test_edit_invalidates_committed_plan(self):
        self.commit()
        self.assertFalse(store.get_plan(WEEK)["stale"])
        handle_task_update(f"/api/calendar/tasks/T1", {"week_start": [WEEK]}, {"deadline": "2026-11-05T12:00:00+08:00"})
        self.assertTrue(store.get_plan(WEEK)["stale"])

    def test_delete_task(self):
        store.delete_task(WEEK, "T2")
        ids = [t["task_id"] for t in store.get_calendar(WEEK)["tasks"]]
        self.assertEqual(ids, ["T1"])

    def test_delete_missing_404(self):
        with self.assertRaises(StoreError) as ctx:
            store.delete_task(WEEK, "T404")
        self.assertEqual(ctx.exception.status, 404)

    def test_unknown_edit_field_rejected_and_not_written(self):
        before = store.get_calendar(WEEK)["tasks"]
        with self.assertRaises(StoreError):
            store.update_task(WEEK, "T1", {"estimateMinutes": 60})
        self.assertEqual(store.get_calendar(WEEK)["tasks"], before)

    def test_invalid_deadline_rejected_and_not_written(self):
        before = store.get_calendar(WEEK)["tasks"]
        with self.assertRaises(StoreError):
            store.update_task(WEEK, "T1", {"deadline": "周五下午"})
        self.assertEqual(store.get_calendar(WEEK)["tasks"], before)

    def test_invalid_status_rejected(self):
        with self.assertRaises(StoreError):
            store.update_task(WEEK, "T1", {"status": "finished"})


class TestMerge(Base):
    def test_merge_sums_minutes_and_removes_sources(self):
        status, payload = handle_tasks_merge({"week_start": WEEK, "task_ids": ["T1", "T2"], "title": "合并任务"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["task"]["estimated_minutes"], 180)
        self.assertEqual(payload["task"]["deadline"], "2026-11-06T18:00:00+08:00")
        ids = [t["task_id"] for t in store.get_calendar(WEEK)["tasks"]]
        self.assertEqual(ids, ["T1"])
        self.assertEqual(store.get_calendar(WEEK)["tasks"][0]["title"], "合并任务")

    def test_merge_requires_two(self):
        with self.assertRaises(Exception):
            handle_tasks_merge({"week_start": WEEK, "task_ids": ["T1"]})

    def test_merge_revalidates_committed_plan(self):
        self.commit()
        payload = handle_tasks_merge({"week_start": WEEK, "task_ids": ["T1", "T2"]})[1]
        self.assertTrue(payload["plan_stale"])
        self.assertIsNotNone(payload["revalidation"])
        self.assertIn("valid", payload["revalidation"])


class TestRegenerate(Base):
    def test_regenerate_uses_current_week_by_default(self):
        status, payload = handle_plan_regenerate({})
        self.assertEqual(status, 200)
        from weavetime.week import current_week_start

        self.assertEqual(payload["week_start"], current_week_start().isoformat())
        self.assertEqual(payload["week_start_source"], "today")
        self.assertTrue(payload["generated"])

    def test_regenerate_does_not_write_plan(self):
        handle_plan_regenerate({"week_start": WEEK})
        self.assertFalse(store.get_plan(WEEK)["committed"])


if __name__ == "__main__":
    unittest.main()
