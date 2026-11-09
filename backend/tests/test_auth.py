"""工具令牌鉴权测试：/v1/* 必须带 X-WeaveTime-Token，/api/* 不拦。"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from http import client as http_client
from http.server import ThreadingHTTPServer

from weavetime import service
from weavetime.service import Handler

SAMPLE = {
    "constraints": {"horizonStart": "2026-11-02T00:00:00+08:00"},
    "tasks": [
        {
            "id": "T01",
            "title": "实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "estimateMinutes": 120,
            "priority": "high",
        }
    ],
}


class TestTokenAuth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self._original = service.TOOL_TOKEN
        service.TOOL_TOKEN = "test-token-123"

    def tearDown(self):
        service.TOOL_TOKEN = self._original

    def _post(self, path, body, token=None):
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["X-WeaveTime-Token"] = token
        request = urllib.request.Request(
            f"{self.base}{path}", data=json.dumps(body).encode(), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def test_schedule_without_token_401(self):
        status, payload = self._post("/v1/schedule", SAMPLE)
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"]["code"], "UNAUTHORIZED")

    def test_schedule_with_wrong_token_401(self):
        status, _ = self._post("/v1/schedule", SAMPLE, token="wrong")
        self.assertEqual(status, 401)

    def test_schedule_with_correct_token_200(self):
        status, payload = self._post("/v1/schedule", SAMPLE, token="test-token-123")
        self.assertEqual(status, 200)
        self.assertTrue(payload["plan"]["blocks"])

    def test_bearer_fallback(self):
        """部分平台的工具配置只支持 Authorization: Bearer。"""
        request = urllib.request.Request(
            f"{self.base}/v1/schedule",
            data=json.dumps(SAMPLE).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer test-token-123"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)

    def test_bearer_wrong_token_401(self):
        request = urllib.request.Request(
            f"{self.base}/v1/schedule",
            data=json.dumps(SAMPLE).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer nope"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(ctx.exception.code, 401)

    def test_validate_also_protected(self):
        status, _ = self._post("/v1/validate", {**SAMPLE, "blocks": []})
        self.assertEqual(status, 401)

    def test_api_plan_not_gated(self):
        body = {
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
        status, payload = self._post("/api/plan", body)
        self.assertEqual(status, 200)
        self.assertIn("schedule_draft", payload)

    def test_healthz_public(self):
        with urllib.request.urlopen(f"{self.base}/healthz", timeout=5) as response:
            self.assertEqual(response.status, 200)

    def test_no_token_configured_allows_all(self):
        service.TOOL_TOKEN = ""
        status, _ = self._post("/v1/schedule", SAMPLE)
        self.assertEqual(status, 200)

    def test_401_keeps_connection_usable(self):
        """401 拒绝后同一条 keep-alive 连接必须还能继续用（请求体要被读掉）。"""
        host, port = self.server.server_address
        connection = http_client.HTTPConnection(host, port, timeout=5)
        body = json.dumps(SAMPLE)
        try:
            connection.request("POST", "/v1/schedule", body=body, headers={"Content-Type": "application/json"})
            first = connection.getresponse()
            first.read()
            self.assertEqual(first.status, 401)

            connection.request(
                "POST",
                "/v1/schedule",
                body=body,
                headers={"Content-Type": "application/json", "X-WeaveTime-Token": "test-token-123"},
            )
            second = connection.getresponse()
            second.read()
            self.assertEqual(second.status, 200)
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
