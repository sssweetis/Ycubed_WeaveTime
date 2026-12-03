# -*- coding: utf-8 -*-
"""AgentArts WebSocket 客户端解析测试（不连 AgentArts）。"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BRIDGE_DIR))

import agentarts_ws_client as ws_client  # noqa: E402

CONTRACT = {
    "assistant_message": "OK",
    "clarifying_questions": [],
    "tasks": [],
    "schedule_draft": [],
    "validation_result": {"status": "not_run", "reason": "", "errors": [], "warnings": []},
    "need_confirmation": False,
}


def text_frame(text: str) -> str:
    return json.dumps(
        {
            "status": "in_progress",
            "is_final": False,
            "body": {"delta_kind": "text", "event_type": "chat.delta", "delta": text},
        },
        ensure_ascii=False,
    )


def custom_frame(event_type: str, payload: dict, *, final: bool = False, status: str = "in_progress") -> str:
    return json.dumps(
        {
            "status": status,
            "is_final": final,
            "body": {
                "delta_kind": "custom",
                "event_type": event_type,
                "delta": {"event_type": event_type, **payload},
            },
        },
        ensure_ascii=False,
    )


class TestWsFrames(unittest.TestCase):
    def setUp(self):
        self.state = {"text": [], "final": "", "questions": []}

    def test_text_deltas_are_collected(self):
        ws_client._handle_frame(text_frame('{"assistant'), self.state)
        ws_client._handle_frame(text_frame('_message":"OK"}'), self.state)
        self.assertEqual("".join(self.state["text"]), '{"assistant_message":"OK"}')

    def test_reasoning_is_ignored(self):
        ws_client._handle_frame(custom_frame("chat.reasoning", {"content": "thinking..."}), self.state)
        self.assertEqual(self.state["text"], [])

    def test_final_fallback(self):
        done = ws_client._handle_frame(
            custom_frame("chat.final", {"content": json.dumps(CONTRACT)}, final=True, status="succeeded"),
            self.state,
        )
        self.assertTrue(done)
        self.assertIn("assistant_message", self.state["final"])

    def test_ask_user_question(self):
        ws_client._handle_frame(
            custom_frame(
                "chat.ask_user_question",
                {"questions": [{"question": "截止到几点？", "options": [{"label": "18:00"}]}]},
            ),
            self.state,
        )
        self.assertEqual(len(self.state["questions"]), 1)
        self.assertEqual(self.state["questions"][0]["question"], "截止到几点？")

    def test_e2a_error_raises(self):
        raw = json.dumps(
            {
                "status": "failed",
                "response_kind": "e2a.error",
                "body": {"code": "E2A.AGENT_ERROR", "message": "model boom"},
            }
        )
        with self.assertRaises(RuntimeError) as ctx:
            ws_client._handle_frame(raw, self.state)
        self.assertIn("model boom", str(ctx.exception))


class TestWsConfig(unittest.TestCase):
    def test_ws_url_from_http_invocations(self):
        with mock.patch.dict(
            os.environ,
            {"AGENTARTS_HTTP_URL": "https://example.com/runtimes/r1/invocations/v1/chat/completions"},
            clear=False,
        ):
            os.environ.pop("AGENTARTS_WS_URL", None)
            self.assertEqual(ws_client._ws_url(), "wss://example.com/runtimes/r1/ws")

    def test_ws_url_from_explicit_ws(self):
        with mock.patch.dict(os.environ, {"AGENTARTS_WS_URL": "ws://example.com/runtimes/r1/ws"}, clear=False):
            self.assertEqual(ws_client._ws_url(), "wss://example.com/runtimes/r1/ws")

    def test_model_config_explicit_env(self):
        with mock.patch.dict(
            os.environ,
            {
                "AGENTARTS_MODEL_API_KEY": "test-model-key",
                "AGENTARTS_MODEL_BASE_URL": "https://model.example/v1",
                "AGENTARTS_MODEL_NAME": "test-model",
            },
            clear=False,
        ):
            cfg = ws_client._model_config()
            self.assertEqual(cfg["api_key"], "test-model-key")
            self.assertEqual(cfg["api_base"], "https://model.example/v1")
            self.assertEqual(cfg["model_name"], "test-model")

    def test_health_does_not_leak_key(self):
        with mock.patch.dict(os.environ, {"AGENTARTS_MODEL_API_KEY": "secret-model-key"}, clear=False):
            info = ws_client.health()
            self.assertTrue(info["modelKeyConfigured"])
            self.assertNotIn("secret-model-key", json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
