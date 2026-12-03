# -*- coding: utf-8 -*-
"""HTTP Runtime Invocation 客户端测试（本地真实 HTTP，不连 AgentArts）。"""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BRIDGE_DIR))

import agentarts_http_client  # noqa: E402

CONTRACT = {
    "assistant_message": "已排好",
    "clarifying_questions": [],
    "tasks": [{"task_id": "T1", "title": "实验报告"}],
    "schedule_draft": [{"task_id": "T1", "date": "2026-12-05", "start_time": "08:00", "end_time": "09:00"}],
    "validation_result": {"status": "pass", "reason": "ok", "errors": [], "warnings": []},
    "need_confirmation": True,
}
PAYLOAD = {"message": "周五前交实验报告，4小时", "week_start": "2026-11-30"}


class Stub(BaseHTTPRequestHandler):
    mode = "json"
    last_body = None
    last_headers = None
    last_path = None

    def log_message(self, *args):  # noqa: A003
        pass

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        type(self).last_body = self.rfile.read(length).decode("utf-8")
        type(self).last_headers = dict(self.headers)
        type(self).last_path = self.path
        if self.mode == "error":
            payload = json.dumps({"code": 401, "message": "Authorization failed!"}).encode()
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.mode in ("managed", "managed_error", "managed_ask"):
            contract_text = json.dumps(CONTRACT, ensure_ascii=False)
            half = len(contract_text) // 2
            if self.mode == "managed_error":
                frames = 'event: chat.error\ndata: {"error": "model boom"}\n\n'
            elif self.mode == "managed_ask":
                frames = (
                    "event: chat.ask_user_question\n"
                    'data: {"questions": [{"question": "报告截止到几点？", "header": "截止时间", '
                    '"options": [{"label": "18:00"}, {"label": "22:00"}]}]}\n\n'
                )
            else:
                frames = (
                    'event: web.response\ndata: {"accepted": true, "session_id": "sess-001"}\n\n'
                    'event: chat.reasoning\ndata: {"content": "先看看任务"}\n\n'
                    "event: chat.delta\ndata: "
                    + json.dumps({"content": contract_text[:half]}, ensure_ascii=False)
                    + "\n\n"
                    "event: chat.delta\ndata: "
                    + json.dumps({"content": contract_text[half:]}, ensure_ascii=False)
                    + "\n\n"
                    'event: chat.final\ndata: {"content": ""}\n\n'
                )
            payload = frames.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.mode == "sse":
            payload = (
                "data: " + json.dumps({"output": "我先理解一下"}) + "\n\n"
                "data: " + json.dumps({"output": json.dumps(CONTRACT, ensure_ascii=False)}) + "\n\n"
                "data: [DONE]\n\n"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        payload = json.dumps({"output": json.dumps(CONTRACT, ensure_ascii=False)}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class TestHttpRuntimeClient(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/runtimes/runtime-test/invocations"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.env = mock.patch.dict(
            os.environ,
            {
                "AGENTARTS_HTTP_URL": self.url,
                "AGENTARTS_AUTH_MODE": "api_key",
                "AGENTARTS_API_KEY": "test-api-key",
                "AGENTARTS_BODY_MODE": "input",
                "AGENTARTS_HTTP_TIMEOUT": "5",
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        Stub.mode = "json"

    def test_json_output_contract(self):
        result = agentarts_http_client.call(PAYLOAD)
        self.assertEqual(result["bridge"], "agentarts-http")
        self.assertEqual(result["validation_result"]["status"], "pass")
        body = json.loads(Stub.last_body)
        self.assertIn("input", body)
        self.assertIn("周五前交实验报告", body["input"])
        self.assertEqual(Stub.last_headers.get("Authorization"), "Bearer test-api-key")
        self.assertTrue(
            any(k.lower() == "x-hw-agentarts-session-id" for k in Stub.last_headers)
        )

    def test_sse_output_contract(self):
        Stub.mode = "sse"
        result = agentarts_http_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "pass")
        self.assertEqual(result["bridge"], "agentarts-http")

    def test_managed_chat_path_body_and_sse(self):
        os.environ["AGENTARTS_API_STYLE"] = "managed_chat"
        os.environ["AGENTARTS_BODY_MODE"] = "query"
        Stub.mode = "managed"
        result = agentarts_http_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "pass")
        self.assertEqual(result["upstream_style"], "managed_chat")
        self.assertEqual(Stub.last_path, "/runtimes/runtime-test/invocations/v1/chat/completions")
        body = json.loads(Stub.last_body)
        self.assertIn("query", body)
        self.assertIn("周五前交实验报告", body["query"])

    def test_managed_chat_full_url_not_duplicated(self):
        os.environ["AGENTARTS_API_STYLE"] = "managed_chat"
        os.environ["AGENTARTS_HTTP_URL"] = self.url + "/v1/chat/completions"
        Stub.mode = "managed"
        result = agentarts_http_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "pass")
        self.assertEqual(Stub.last_path, "/runtimes/runtime-test/invocations/v1/chat/completions")

    def test_managed_chat_error_event_raises(self):
        os.environ["AGENTARTS_API_STYLE"] = "managed_chat"
        Stub.mode = "managed_error"
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_http_client.call(PAYLOAD)
        self.assertIn("model boom", str(ctx.exception))

    def test_managed_chat_ask_user_question(self):
        os.environ["AGENTARTS_API_STYLE"] = "managed_chat"
        Stub.mode = "managed_ask"
        result = agentarts_http_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "not_run")
        self.assertEqual(len(result["clarifying_questions"]), 1)
        self.assertEqual(result["clarifying_questions"][0]["question"], "报告截止到几点？")

    def test_http_401_raises_and_redacts(self):
        Stub.mode = "error"
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_http_client.call(PAYLOAD)
        message = str(ctx.exception)
        self.assertIn("401", message)
        self.assertNotIn("test-api-key", message)

    def test_body_mode_query(self):
        os.environ["AGENTARTS_BODY_MODE"] = "query"
        result = agentarts_http_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "pass")
        self.assertIn("query", json.loads(Stub.last_body))

    def test_missing_api_key_fails_fast(self):
        os.environ.pop("AGENTARTS_API_KEY", None)
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_http_client.call(PAYLOAD)
        self.assertIn("AGENTARTS_API_KEY", str(ctx.exception))

    def test_no_partial_success_on_bad_json(self):
        original = Stub.do_POST

        def bad(self):
            payload = b"not-json"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        Stub.do_POST = bad
        try:
            with self.assertRaises(RuntimeError):
                agentarts_http_client.call(PAYLOAD)
        finally:
            Stub.do_POST = original

    def test_health_does_not_leak_key(self):
        info = agentarts_http_client.health()
        self.assertTrue(info["apiKeyConfigured"])
        self.assertNotIn("test-api-key", str(info))


if __name__ == "__main__":
    unittest.main()
