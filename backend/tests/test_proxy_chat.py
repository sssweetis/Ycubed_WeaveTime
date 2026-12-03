# -*- coding: utf-8 -*-
"""Proxy 模式：/api/chat 通过 HTTP bridge 拿 AgentArts 契约，再本地确认写入。"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from weavetime import sessions, store
from weavetime.chat_flow import chat_turn, confirm_proposal
from weavetime.timeutil import TZ
from datetime import datetime

NOW = datetime(2026, 12, 3, 10, 0, tzinfo=TZ)
CONTRACT = {
    "assistant_message": "AgentArts 已生成方案",
    "clarifying_questions": [],
    "tasks": [
        {
            "task_id": "T1",
            "title": "实验报告",
            "deadline": "2026-12-05T18:00:00+08:00",
            "priority": "high",
            "estimated_minutes": 120,
            "constraint_type": "hard",
            "dependencies": [],
        }
    ],
    "schedule_draft": [
        {"task_id": "T1", "date": "2026-12-04", "start_time": "08:00", "end_time": "10:00", "minutes": 120}
    ],
    "validation_result": {"status": "pass", "reason": "ok", "errors": [], "warnings": []},
    "need_confirmation": True,
    "week_start": "2026-11-30",
}


class Stub(BaseHTTPRequestHandler):
    status = 200
    body = CONTRACT

    def log_message(self, *args):  # noqa: A003
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        payload = json.dumps(type(self).body, ensure_ascii=False).encode("utf-8")
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class TestProxyChat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/plan"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        os.environ["WEAVETIME_SESSION_PATH"] = str(Path(self.tmp.name) / "sessions.json")
        store.reset()
        sessions.reset()
        Stub.status = 200
        Stub.body = CONTRACT
        self.env = mock.patch.dict(
            os.environ,
            {"PLAN_UPSTREAM_MODE": "proxy", "PLAN_UPSTREAM_URL": self.url},
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)
        os.environ.pop("WEAVETIME_SESSION_PATH", None)

    def test_proxy_chat_returns_proposal_and_confirm_writes(self):
        result = chat_turn("周五前交实验报告，4小时", now=NOW)
        self.assertEqual(result["type"], "proposal", result)
        self.assertEqual(result["source"], "agentarts")
        self.assertEqual(result["tasks_preview"][0]["title"], "实验报告")
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)
        confirmed = confirm_proposal(
            result["session_id"], result["proposal_id"], result["version"], now=NOW
        )
        self.assertEqual(confirmed["type"], "confirmed")
        self.assertEqual(len(store.get_calendar("2026-11-30", result["session_id"])["tasks"]), 1)

    def test_proxy_failure_rolls_back_without_tasks(self):
        Stub.status = 500
        Stub.body = {"error": "upstream failed"}
        with self.assertRaises(Exception):
            chat_turn("周五前交实验报告，4小时", now=NOW)
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)
        self.assertEqual(sessions.info()["sessions"], 1)
        self.assertIsNone(sessions.get(sessions.list_sessions()[0]["session_id"]).get("proposal"))


if __name__ == "__main__":
    unittest.main()
