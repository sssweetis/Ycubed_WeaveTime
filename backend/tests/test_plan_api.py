"""/api/plan 统一入口测试：本地模式、代理模式的配置校验。"""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from weavetime.adapter import ContractError
from weavetime.orchestrator import current_mode, plan_from_contract
from weavetime.service import handle_contract_validate, handle_plan

SAMPLE = {
    "week_start": "2026-11-02",
    "daily_load_limit_minutes": 360,
    "tasks": [
        {
            "task_id": "T1",
            "title": "实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "priority": "high",
            "estimated_minutes": 180,
            "constraint_type": "hard",
            "dependencies": [],
        }
    ],
}


class TestPlanApi(unittest.TestCase):
    def test_default_mode_is_local(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PLAN_UPSTREAM_MODE", None)
            self.assertEqual(current_mode()["mode"], "local")

    def test_local_plan_returns_contract_shape(self):
        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_MODE": "local"}):
            status, payload = handle_plan(SAMPLE)
        self.assertEqual(status, 200)
        self.assertEqual(payload["mode"], "local")
        self.assertEqual(payload["validation_result"]["status"], "pass")
        self.assertTrue(payload["schedule_draft"])
        self.assertIn("plan_fingerprint", payload)
        message = payload["assistant_message"]
        self.assertNotIn("时间块", message)
        self.assertNotIn("硬约束", message)
        self.assertIn("件事", message)
        self.assertIn("08:00", message)
        self.assertIn("确认后", message)
        self.assertNotIn("硬约束", payload["validation_result"]["reason"])

    def test_local_plan_is_deterministic(self):
        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_MODE": "local"}):
            first = handle_plan(SAMPLE)[1]
            second = handle_plan(SAMPLE)[1]
        self.assertEqual(first["plan_fingerprint"], second["plan_fingerprint"])
        self.assertEqual(first["schedule_draft"], second["schedule_draft"])

    def test_proxy_without_url_fails_loudly(self):
        env = {"PLAN_UPSTREAM_MODE": "proxy"}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("PLAN_UPSTREAM_URL", None)
            with self.assertRaises(ContractError) as ctx:
                plan_from_contract(SAMPLE)
        self.assertIn("PLAN_UPSTREAM_URL", ctx.exception.message)

    def test_unknown_mode_rejected(self):
        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_MODE": "cloud"}):
            with self.assertRaises(ContractError):
                plan_from_contract(SAMPLE)

    def test_contract_validate_endpoint(self):
        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_MODE": "local"}):
            plan = handle_plan(SAMPLE)[1]
        status, result = handle_contract_validate({**SAMPLE, "schedule_draft": plan["schedule_draft"]})
        self.assertEqual(status, 200)
        self.assertTrue(result["valid"])

    def test_health_reports_mode(self):
        from weavetime.service import Handler  # noqa: F401  仅确认模块可加载

        with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_MODE": "local"}):
            info = current_mode()
        self.assertEqual(info["mode"], "local")
        self.assertFalse(info["upstreamConfigured"])


if __name__ == "__main__":
    unittest.main()
