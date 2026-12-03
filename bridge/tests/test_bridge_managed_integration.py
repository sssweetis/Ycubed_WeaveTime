# -*- coding: utf-8 -*-
"""桥接端到端测试：/plan -> agentarts_http_client -> 本地 Managed Agent HTTP 桩。

不连 AgentArts；验证真实 HTTP 路径、Managed Agent 请求体和 SSE 解析。
"""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BRIDGE_DIR))

import server as bridge_server  # noqa: E402

CONTRACT = {
    "assistant_message": "已排好",
    "clarifying_questions": [],
    "tasks": [{"task_id": "T1", "title": "实验报告"}],
    "schedule_draft": [{"task_id": "T1", "date": "2026-12-04", "start_time": "08:00", "end_time": "10:00"}],
    "validation_result": {"status": "pass", "reason": "ok", "errors": [], "warnings": []},
    "need_confirmation": True,
    "week_start": "2026-11-30",
}
PAYLOAD = {"message": "周五前交实验报告，4小时", "week_start": "2026-11-30"}


class Upstream(BaseHTTPRequestHandler):
    mode = "ok"
    last_body = None
    last_path = None
    last_auth = None

    def log_message(self, *args):  # noqa: A003
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        type(self).last_body = self.rfile.read(length).decode("utf-8")
        type(self).last_path = self.path
        type(self).last_auth = self.headers.get("Authorization")
        if self.mode == "error":
            payload = json.dumps({"code": 401, "message": "Authentication failed!"}).encode("utf-8")
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        text = json.dumps(CONTRACT, ensure_ascii=False)
        half = len(text) // 2
        frames = (
            "event: chat.delta\ndata: "
            + json.dumps({"content": text[:half]}, ensure_ascii=False)
            + "\n\n"
            "event: chat.delta\ndata: "
            + json.dumps({"content": text[half:]}, ensure_ascii=False)
            + "\n\n"
            'event: chat.final\ndata: {"content": ""}\n\n'
        )
        payload = frames.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class TestBridgeManagedAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        threading.Thread(target=cls.upstream.serve_forever, daemon=True).start()
        cls.upstream_url = (
            f"http://127.0.0.1:{cls.upstream.server_address[1]}"
            "/runtimes/runtime-test/invocations/v1/chat/completions"
        )

    @classmethod
    def tearDownClass(cls):
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def setUp(self):
        Upstream.mode = "ok"
        self.env = mock.patch.dict(
            os.environ,
            {
                "BRIDGE_CLIENT": "agentarts_http_client:call",
                "AGENTARTS_HTTP_URL": self.upstream_url,
                "AGENTARTS_API_STYLE": "managed_chat",
                "AGENTARTS_AUTH_MODE": "api_key",
                "AGENTARTS_API_KEY": "test-api-key",
                "AGENTARTS_BODY_MODE": "query",
                "AGENTARTS_HTTP_TIMEOUT": "5",
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.bridge = ThreadingHTTPServer(("127.0.0.1", 0), bridge_server.Handler)
        threading.Thread(target=self.bridge.serve_forever, daemon=True).start()
        self.bridge_url = f"http://127.0.0.1:{self.bridge.server_address[1]}"
        self.addCleanup(self._stop_bridge)

    def _stop_bridge(self):
        self.bridge.shutdown()
        self.bridge.server_close()

    def _plan(self) -> tuple[int, dict]:
        body = json.dumps(PAYLOAD, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.bridge_url + "/plan",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_plan_through_managed_agent_sse(self):
        status, result = self._plan()
        self.assertEqual(status, 200, result)
        self.assertEqual(result["bridge"], "agentarts-http")
        self.assertEqual(result["upstream_style"], "managed_chat")
        self.assertEqual(result["validation_result"]["status"], "pass")
        self.assertEqual(result["tasks"][0]["title"], "实验报告")
        self.assertEqual(Upstream.last_path, "/runtimes/runtime-test/invocations/v1/chat/completions")
        self.assertEqual(Upstream.last_auth, "Bearer test-api-key")
        self.assertIn("query", json.loads(Upstream.last_body))

    def test_plan_upstream_401_becomes_502(self):
        Upstream.mode = "error"
        status, result = self._plan()
        self.assertEqual(status, 502)
        self.assertEqual(result["error"]["code"], "BRIDGE_UPSTREAM_ERROR")
        self.assertNotIn("test-api-key", json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
