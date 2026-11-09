"""agentarts_client 适配器测试：不联网，用假客户端验证调用与解析。"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BRIDGE_DIR))

import agentarts_client  # noqa: E402

FAKE = str(Path(__file__).resolve().parent / "fake_client.py")
PAYLOAD = {
    "week_start": "2026-11-02",
    "tasks": [{"task_id": "T1", "title": "实验报告", "estimated_minutes": 120, "priority": "high"}],
}


class Base(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(
            os.environ,
            {
                "AGENTARTS_CLIENT_PATH": FAKE,
                "AGENTARTS_WS_URL": "ws://example.invalid/ws",
                "AGENTARTS_AK": "test-ak-123",
                "AGENTARTS_SK": "test-sk-456",
                "AGENTARTS_PYTHON": sys.executable,
                "AGENTARTS_TIMEOUT": "20",
                "FAKE_MODE": "contract",
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)


class TestRealClientAdapter(Base):
    def test_parses_contract_reply(self):
        result = agentarts_client.call(PAYLOAD)
        self.assertEqual(result["bridge"], "agentarts-cli")
        self.assertEqual(result["schedule_draft"][0]["block_id"], "T1#2026-11-02#08:00")
        self.assertEqual(result["validation_result"]["status"], "pass")

    def test_parses_fenced_json(self):
        os.environ["FAKE_MODE"] = "fenced"
        result = agentarts_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "pass")

    def test_text_only_marks_not_run(self):
        os.environ["FAKE_MODE"] = "text"
        result = agentarts_client.call(PAYLOAD)
        self.assertEqual(result["validation_result"]["status"], "not_run")
        self.assertIn("请补充", result["assistant_message"])
        self.assertEqual(result["schedule_draft"], [])

    def test_nonzero_exit_raises_and_redacts(self):
        os.environ["FAKE_MODE"] = "fail"
        os.environ["WEAVETIME_TOOL_TOKEN"] = "test-tool-token-789"
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_client.call(PAYLOAD)
        message = str(ctx.exception)
        self.assertNotIn("test-sk-456", message)
        self.assertNotIn("test-ak-123", message)
        self.assertNotIn("test-tool-token-789", message)
        self.assertIn("***", message)

    def test_missing_client_path_fails_fast(self):
        os.environ.pop("AGENTARTS_CLIENT_PATH", None)
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_client.call(PAYLOAD)
        self.assertIn("AGENTARTS_CLIENT_PATH", str(ctx.exception))

    def test_missing_credentials_fails_fast(self):
        os.environ.pop("AGENTARTS_AK", None)
        os.environ.pop("HW_AK", None)
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_client.call(PAYLOAD)
        self.assertIn("AK", str(ctx.exception))

    def test_client_timeout(self):
        os.environ["FAKE_MODE"] = "slow"
        os.environ["AGENTARTS_TIMEOUT"] = "1"
        with self.assertRaises(RuntimeError) as ctx:
            agentarts_client.call(PAYLOAD)
        self.assertIn("超时", str(ctx.exception))


class TestHelpers(unittest.TestCase):
    def test_session_id_is_deterministic(self):
        first = agentarts_client._session_id(PAYLOAD)
        second = agentarts_client._session_id(PAYLOAD)
        self.assertEqual(first, second)
        self.assertTrue(first.startswith("bridge-2026-11-02-"))

    def test_session_id_changes_with_payload(self):
        other = dict(PAYLOAD, week_start="2026-11-09")
        self.assertNotEqual(agentarts_client._session_id(PAYLOAD), agentarts_client._session_id(other))

    def test_health_does_not_leak_secrets(self):
        with mock.patch.dict(
            os.environ,
            {
                "AGENTARTS_CLIENT_PATH": FAKE,
                "AGENTARTS_WS_URL": "ws://x",
                "AGENTARTS_AK": "SECRET-AK-XYZ",
                "AGENTARTS_SK": "SECRET-SK-XYZ",
            },
        ):
            info = agentarts_client.health()
        self.assertTrue(info["credentialsConfigured"])
        self.assertNotIn("SECRET-AK-XYZ", str(info))
        self.assertNotIn("SECRET-SK-XYZ", str(info))


if __name__ == "__main__":
    unittest.main()
