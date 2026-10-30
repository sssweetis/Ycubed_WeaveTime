"""黄金快照测试：5 条样例的计划输出必须与仓库中的快照完全一致。

这层测试的作用：
- 防止“改一个排序、动一个边界条件”悄悄改变已有场景的排程结果；
- 给 11/8 的重规划重构兜底：重构前后，旧场景的输出必须逐字段一致；
- 让“相同输入 → 相同输出”从一句口号变成可执行的回归测试。

如果确实需要改变输出（例如修 bug），运行 `python -m tests.regen_golden` 更新快照，
并在提交信息里说明原因。
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from weavetime.models import ScheduleRequest
from weavetime.scheduler import schedule
from weavetime.timeutil import fingerprint

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
CASES = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]


class TestGoldenSnapshots(unittest.TestCase):
    def test_golden_files_exist(self):
        for case in CASES:
            target = GOLDEN_DIR / f"{case['id']}.json"
            self.assertTrue(target.exists(), f"缺少快照 {target}，请运行 python -m tests.regen_golden")

    def test_plan_matches_golden(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                expected = json.loads((GOLDEN_DIR / f"{case['id']}.json").read_text(encoding="utf-8"))
                actual = schedule(ScheduleRequest.parse(case["request"])).to_dict()
                if actual != expected:
                    diff_hint = (
                        f"\n{case['id']} 输出与快照不一致："
                        f"\n  期望指纹 {fingerprint(expected)}"
                        f"\n  实际指纹 {fingerprint(actual)}"
                        "\n若变化是有意的，运行 python -m tests.regen_golden 更新快照并说明原因。"
                    )
                    self.fail(diff_hint)

    def test_golden_fingerprints_are_stable_across_runs(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                expected = fingerprint(json.loads((GOLDEN_DIR / f"{case['id']}.json").read_text(encoding="utf-8")))
                for _ in range(3):
                    actual = fingerprint(schedule(ScheduleRequest.parse(case["request"])).to_dict())
                    self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
