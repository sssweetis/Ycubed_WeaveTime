"""proxy 模式端到端测试：用本地假上游证明 /api/plan 的转发链路。

不需要 ECS、不消耗 token：起一个本地 stub 当 AgentArts 网关，
验证请求体转发、鉴权头透传、响应透传，以及上游异常时的错误码。
"""

from __future__ import annotations

import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from weavetime.service import Handler

CONTRACT_RESPONSE = {
    "assistant_message": "已生成 2 个时间块",
    "clarifying_questions": [],
    "tasks": [],
    "schedule_draft": [
        {
            "block_id": "T01#2026-11-02#08:00",
            "task_id": "T01",
            "date": "2026-11-02",
            "start_time": "08:00",
            "end_time": "09:30",
            "reason": "上游返回",
            "evidence": ["用户输入"],
            "confidence": "high",
        }
    ],
    "validation_result": {"status": "pass", "reason": "所有硬约束通过", "errors": [], "warnings": []},
    "need_confirmation": False,
}

REQUEST = {
    "week_start": "2026-11-02",
    "tasks": [
        {
            "task_id": "T01",
            "title": "实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "priority": "high",
            "estimated_minutes": 120,
            "constraint_type": "hard",
            "dependencies": [],
        }
    ],
}


class StubUpstream(BaseHTTPRequestHandler):
    behaviour = "ok"
    received: list[dict] = []

    def log_message(self, *args):  # noqa: A003
        return

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            body = None
        StubUpstream.received.append(
            {"path": self.path, "body": body, "auth": self.headers.get("Authorization")}
        )

        if StubUpstream.behaviour.startswith("http_"):
            code = int(StubUpstream.behaviour.split("_", 1)[1])
            self.send_response(code)
            self.end_headers()
            self.wfile.write(b"upstream error")
            return

        if StubUpstream.behaviour == "slow":
            time.sleep(3)

        if StubUpstream.behaviour == "bad_json":
            payload = b"not-json"
        elif StubUpstream.behaviour == "missing_keys":
            payload = json.dumps({"assistant_message": "x"}).encode()
        else:
            payload = json.dumps(CONTRACT_RESPONSE, ensure_ascii=False).encode()

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ProxyTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), StubUpstream)
        cls.upstream_thread = threading.Thread(target=cls.upstream.serve_forever, daemon=True)
        cls.upstream_thread.start()
        cls.upstream_url = f"http://127.0.0.1:{cls.upstream.server_address[1]}/agent/plan"

        cls.service = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.service_thread = threading.Thread(target=cls.service.serve_forever, daemon=True)
        cls.service_thread.start()
        cls.base = f"http://127.0.0.1:{cls.service.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.service.shutdown()
        cls.service.server_close()
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def setUp(self):
        StubUpstream.received = []
        StubUpstream.behaviour = "ok"
        self.env = mock.patch.dict(
            os.environ,
            {
                "PLAN_UPSTREAM_MODE": "proxy",
                "PLAN_UPSTREAM_URL": self.upstream_url,
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def _post(self, body):
        request = urllib.request.Request(
            f"{self.base}/api/plan",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())


class TestProxyOk(ProxyTestBase):
    def test_forwards_and_returns_upstream(self):
        status, payload = self._post(REQUEST)
        self.assertEqual(status, 200)
        self.assertEqual(payload["mode"], "proxy")
        self.assertEqual(payload["schedule_draft"][0]["block_id"], "T01#2026-11-02#08:00")
        self.assertEqual(len(StubUpstream.received), 1)
        self.assertEqual(StubUpstream.received[0]["body"]["week_start"], "2026-11-02")

    def test_forwards_authorization_header(self):
        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_AUTH": "Bearer test-abc"}):
            self._post(REQUEST)
        self.assertEqual(StubUpstream.received[0]["auth"], "Bearer test-abc")

    def test_health_reports_proxy_mode(self):
        with urllib.request.urlopen(f"{self.base}/healthz", timeout=5) as response:
            payload = json.loads(response.read().decode())
        self.assertEqual(payload["planApi"]["mode"], "proxy")
        self.assertTrue(payload["planApi"]["upstreamConfigured"])


class TestProxyErrors(ProxyTestBase):
    def test_upstream_500_maps_to_502(self):
        StubUpstream.behaviour = "http_500"
        status, payload = self._post(REQUEST)
        self.assertEqual(status, 502)
        self.assertEqual(payload["error"]["code"], "UPSTREAM_BAD_RESPONSE")

    def test_upstream_auth_and_rate_limit_errors_are_not_passed_through(self):
        """上游 401/403/429 不能原样透传给前端，否则会被误认为"我们的令牌错了"。"""
        for code in (401, 403, 429):
            with self.subTest(upstream=code):
                StubUpstream.behaviour = f"http_{code}"
                status, payload = self._post(REQUEST)
                self.assertEqual(status, 502)
                self.assertEqual(payload["error"]["code"], "UPSTREAM_BAD_RESPONSE")
                self.assertIn(str(code), payload["error"]["message"])

    def test_token_never_echoed_in_error_response(self):
        secret = "should-not-appear-12345"
        body = ""
        with mock.patch.dict(os.environ, {"WEAVETIME_TOOL_TOKEN": secret}):
            request = urllib.request.Request(
                f"{self.base}/api/plan",
                data=json.dumps({"week_start": "bad"}).encode(),
                headers={"Content-Type": "application/json", "X-WeaveTime-Token": secret},
                method="POST",
            )
            try:
                urllib.request.urlopen(request, timeout=5)
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", errors="replace")
        self.assertNotIn(secret, body)

    def test_upstream_bad_json_maps_to_502(self):
        StubUpstream.behaviour = "bad_json"
        status, payload = self._post(REQUEST)
        self.assertEqual(status, 502)
        self.assertIn("JSON", payload["error"]["message"])

    def test_upstream_missing_keys_maps_to_502(self):
        StubUpstream.behaviour = "missing_keys"
        status, payload = self._post(REQUEST)
        self.assertEqual(status, 502)
        self.assertIn("契约 v1", payload["error"]["message"])

    def test_unreachable_maps_to_503(self):
        # 占一个端口再释放，拿到一个几乎肯定没人监听的端口
        probe = ThreadingHTTPServer(("127.0.0.1", 0), StubUpstream)
        dead_port = probe.server_address[1]
        probe.server_close()

        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_URL": f"http://127.0.0.1:{dead_port}/x"}):
            status, payload = self._post(REQUEST)
        self.assertEqual(status, 503)
        self.assertEqual(payload["error"]["code"], "UPSTREAM_UNAVAILABLE")

    def test_missing_url_maps_to_503(self):
        os.environ.pop("PLAN_UPSTREAM_URL", None)
        status, payload = self._post(REQUEST)
        self.assertEqual(status, 503)
        self.assertIn("PLAN_UPSTREAM_URL", payload["error"]["message"])

    def test_upstream_timeout_maps_to_503(self):
        StubUpstream.behaviour = "slow"
        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_TIMEOUT": "1"}):
            status, payload = self._post(REQUEST)
        self.assertEqual(status, 503)
        self.assertEqual(payload["error"]["code"], "UPSTREAM_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
