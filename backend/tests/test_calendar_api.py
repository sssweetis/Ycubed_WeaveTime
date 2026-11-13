"""日历读取 / 计划提交接口测试（含一次真实 HTTP 冒烟）。"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from weavetime import store
from weavetime.service import (
    Handler,
    handle_calendar_get,
    handle_event_create,
    handle_event_delete,
    handle_plan,
    handle_plan_commit,
    handle_plan_get,
    handle_task_create,
    handle_task_update,
)

WEEK = "2026-11-02"

TASKS = [
    {
        "task_id": "T01",
        "title": "人工智能实验报告",
        "deadline": "2026-11-06T18:00:00+08:00",
        "priority": "high",
        "estimated_minutes": 240,
        "constraint_type": "hard",
        "dependencies": [],
    },
    {
        "task_id": "T02",
        "title": "竞赛作品信息表",
        "deadline": "2026-11-05T18:00:00+08:00",
        "priority": "high",
        "estimated_minutes": 90,
        "constraint_type": "hard",
        "dependencies": [],
    },
]
EVENTS = [
    {"event_id": "e01", "title": "机器学习课", "date": "2026-11-03", "start_time": "08:00", "end_time": "09:40"}
]


class StoreTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        store.reset()

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)

    def seed(self):
        for event in EVENTS:
            store.add_event(WEEK, dict(event))
        for task in TASKS:
            store.add_task(WEEK, dict(task))


class TestCalendarRead(StoreTestBase):
    def test_empty_week_returns_empty_arrays(self):
        status, payload = handle_calendar_get({"week_start": [WEEK]})
        self.assertEqual(status, 200)
        self.assertEqual(payload["events"], [])
        self.assertEqual(payload["tasks"], [])
        self.assertFalse(payload["plan_committed"])

    def test_missing_week_uses_current_week(self):
        """不传 week_start 时必须使用真实当天所在周，而不是报错。"""
        from weavetime.week import current_week_start

        status, payload = handle_calendar_get({})
        self.assertEqual(status, 200)
        self.assertEqual(payload["week_start"], current_week_start().isoformat())
        self.assertEqual(payload["week_start_source"], "today")

    def test_explicit_week_is_normalised_to_monday(self):
        status, payload = handle_calendar_get({"week_start": ["2026-11-04"]})  # 周三
        self.assertEqual(status, 200)
        self.assertEqual(payload["week_start"], "2026-11-02")

    def test_bad_week_format_rejected(self):
        from weavetime.adapter import ContractError

        with self.assertRaises(ContractError):
            handle_calendar_get({"week_start": ["2026/11/02"]})

    def test_read_returns_sorted_data(self):
        self.seed()
        _, payload = handle_calendar_get({"week_start": [WEEK]})
        self.assertEqual([e["event_id"] for e in payload["events"]], ["e01"])
        self.assertEqual([t["task_id"] for t in payload["tasks"]], ["T01", "T02"])

    def test_repeated_reads_are_identical(self):
        self.seed()
        first = handle_calendar_get({"week_start": [WEEK]})[1]
        second = handle_calendar_get({"week_start": [WEEK]})[1]
        self.assertEqual(first, second)


class TestCalendarWrite(StoreTestBase):
    def test_create_event_generates_id(self):
        status, payload = handle_event_create({"week_start": WEEK, "title": "社团", "date": "2026-11-05", "start_time": "19:00", "end_time": "21:00"})
        self.assertEqual(status, 201)
        self.assertTrue(payload["event"]["event_id"].startswith("e"))

    def test_duplicate_event_id_rejected(self):
        self.seed()
        from weavetime.store import StoreError

        with self.assertRaises(StoreError) as ctx:
            handle_event_create({**EVENTS[0], "week_start": WEEK})
        self.assertEqual(ctx.exception.status, 409)

    def test_bad_time_rejected(self):
        from weavetime.store import StoreError

        with self.assertRaises(StoreError):
            handle_event_create({"week_start": WEEK, "title": "x", "date": "2026-11-05", "start_time": "25:00", "end_time": "26:00"})

    def test_delete_event(self):
        self.seed()
        status, payload = handle_event_delete(f"/api/calendar/events/e01", {"week_start": [WEEK]})
        self.assertEqual(status, 200)
        self.assertTrue(payload["deleted"])
        self.assertEqual(handle_calendar_get({"week_start": [WEEK]})[1]["events"], [])

    def test_delete_missing_event_404(self):
        from weavetime.store import StoreError

        with self.assertRaises(StoreError) as ctx:
            handle_event_delete("/api/calendar/events/nope", {"week_start": [WEEK]})
        self.assertEqual(ctx.exception.status, 404)

    def test_update_task_status(self):
        self.seed()
        status, payload = handle_task_update("/api/calendar/tasks/T01", {"week_start": [WEEK]}, {"status": "done"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["task"]["status"], "done")

    def test_invalid_task_status_rejected(self):
        self.seed()
        from weavetime.store import StoreError

        with self.assertRaises(StoreError):
            handle_task_update("/api/calendar/tasks/T01", {"week_start": [WEEK]}, {"status": "finished"})

    def test_task_requires_estimate(self):
        from weavetime.store import StoreError

        with self.assertRaises(StoreError):
            handle_task_create({"week_start": WEEK, "title": "没有时长"})


class TestCommitPlan(StoreTestBase):
    def _draft(self):
        payload = {"week_start": WEEK, "tasks": TASKS, "calendar_events": EVENTS}
        plan = handle_plan(payload)[1]
        self.assertEqual(plan["validation_result"]["status"], "pass")
        return plan["schedule_draft"]

    def test_commit_and_read_back(self):
        self.seed()
        draft = self._draft()
        status, payload = handle_plan_commit({"week_start": WEEK, "schedule_draft": draft})
        self.assertEqual(status, 200)
        self.assertTrue(payload["committed"])
        self.assertEqual(payload["plan_fingerprint"], payload["plan"]["plan_fingerprint"])

        _, stored = handle_plan_get({"week_start": [WEEK]})
        self.assertTrue(stored["committed"])
        self.assertEqual(stored["plan"]["plan_fingerprint"], payload["plan_fingerprint"])
        self.assertEqual(handle_calendar_get({"week_start": [WEEK]})[1]["plan_committed"], True)

    def test_commit_is_idempotent(self):
        self.seed()
        draft = self._draft()
        first = handle_plan_commit({"week_start": WEEK, "schedule_draft": draft})[1]
        second = handle_plan_commit({"week_start": WEEK, "schedule_draft": draft})[1]
        self.assertEqual(first["plan_fingerprint"], second["plan_fingerprint"])

    def test_invalid_draft_rejected_and_not_persisted(self):
        self.seed()
        bad = [
            {"task_id": "T01", "date": "2026-11-02", "start_time": "09:00", "end_time": "11:00"},
            {"task_id": "T01", "date": "2026-11-02", "start_time": "10:00", "end_time": "12:00"},
        ]
        status, payload = handle_plan_commit({"week_start": WEEK, "schedule_draft": bad})
        self.assertEqual(status, 422)
        self.assertEqual(payload["error"]["code"], "PLAN_INVALID")
        self.assertFalse(handle_plan_get({"week_start": [WEEK]})[1]["committed"])

    def test_unknown_task_rejected(self):
        self.seed()
        from weavetime.adapter import ContractError

        with self.assertRaises(ContractError):
            handle_plan_commit(
                {"week_start": WEEK, "schedule_draft": [{"task_id": "T99", "date": "2026-11-02", "start_time": "09:00", "end_time": "10:00"}]}
            )

    def test_empty_draft_rejected(self):
        self.seed()
        from weavetime.adapter import ContractError

        with self.assertRaises(ContractError):
            handle_plan_commit({"week_start": WEEK, "schedule_draft": []})


class TestHttpSmoke(StoreTestBase):
    """一次真实 HTTP 往返，确保路由与 CORS 没写错。"""

    def setUp(self):
        super().setUp()
        self.seed()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def _get(self, path):
        with urllib.request.urlopen(f"{self.base}{path}", timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def _post(self, path, body):
        request = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def test_calendar_over_http(self):
        status, payload = self._get(f"/api/calendar?week_start={WEEK}")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["tasks"]), 2)

    def test_commit_over_http(self):
        plan = handle_plan({"week_start": WEEK, "tasks": TASKS, "calendar_events": EVENTS})[1]
        status, payload = self._post("/api/plan/commit", {"week_start": WEEK, "schedule_draft": plan["schedule_draft"]})
        self.assertEqual(status, 200)
        self.assertTrue(payload["committed"])

    def test_health_reports_mode(self):
        status, payload = self._get("/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("today", payload["week"])
        self.assertIn("currentWeekStart", payload["week"])
        self.assertIn("file", payload["store"])
        self.assertIn("sources", payload["knowledge"])
        self.assertTrue(payload["attachments"]["enabled"])


if __name__ == "__main__":
    unittest.main()
