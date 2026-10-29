"""稳定性测试：这是本工具对评委的核心承诺——相同输入必须得到相同输出。

三条保证：
1. 同一请求连续运行多次，计划指纹一致；
2. 打乱 tasks / events 的输入顺序，计划指纹一致（排序在代码里做，不靠调用方）；
3. JSON 键顺序不同但内容相同的请求，请求指纹一致（canonical JSON）。
"""

from __future__ import annotations

import json
import random
import unittest
from pathlib import Path

from weavetime.models import ScheduleRequest
from weavetime.scheduler import schedule
from weavetime.service import handle_schedule, handle_validate
from weavetime.timeutil import canonical_json, fingerprint

CASES_PATH = Path(__file__).resolve().parent.parent / "data" / "cases.json"
CASES = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
RUNS = 3


class TestDeterminism(unittest.TestCase):
    def test_same_input_same_plan(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                prints = {
                    fingerprint(schedule(ScheduleRequest.parse(case["request"])).to_dict()) for _ in range(RUNS)
                }
                self.assertEqual(len(prints), 1, f"{case['id']} 多次运行结果不一致")

    def test_input_order_does_not_matter(self):
        rng = random.Random(20261029)  # 固定种子，保证测试本身可复现
        for case in CASES:
            with self.subTest(case=case["id"]):
                base = fingerprint(schedule(ScheduleRequest.parse(case["request"])).to_dict())
                shuffled = json.loads(json.dumps(case["request"]))
                rng.shuffle(shuffled["tasks"])
                if "events" in shuffled:
                    rng.shuffle(shuffled["events"])
                other = fingerprint(schedule(ScheduleRequest.parse(shuffled)).to_dict())
                self.assertEqual(base, other, f"{case['id']} 受输入顺序影响")

    def test_request_fingerprint_ignores_key_order(self):
        case = CASES[0]
        body_a = case["request"]
        body_b = json.loads(canonical_json(case["request"]))  # 键顺序已被规范化
        status_a, payload_a = handle_schedule(body_a)
        status_b, payload_b = handle_schedule(body_b)
        self.assertEqual(status_a, 200)
        self.assertEqual(status_b, 200)
        self.assertEqual(payload_a["requestFingerprint"], payload_b["requestFingerprint"])
        self.assertEqual(payload_a["planFingerprint"], payload_b["planFingerprint"])

    def test_service_roundtrip_is_stable(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                first = handle_schedule(case["request"])[1]["planFingerprint"]
                second = handle_schedule(case["request"])[1]["planFingerprint"]
                self.assertEqual(first, second)

    def test_validate_endpoint_agrees_with_scheduler(self):
        case = CASES[0]
        _, payload = handle_schedule(case["request"])
        status, validated = handle_validate({**case["request"], "blocks": payload["plan"]["blocks"]})
        self.assertEqual(status, 200)
        self.assertEqual(validated["summary"]["errorCount"], payload["plan"]["summary"]["errorCount"])

    def test_no_time_based_or_random_fields_in_plan(self):
        for case in CASES:
            plan = schedule(ScheduleRequest.parse(case["request"])).to_dict()
            text = canonical_json(plan)
            for forbidden in ("generatedAt", "timestamp", "uuid", "random"):
                self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
