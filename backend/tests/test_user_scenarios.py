"""用户场景（5 条）回归：与边界场景共用执行器与断言。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from weavetime.scenarios import evaluate, load_cases, load_user_cases, run_case

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]


class TestUserScenarios(unittest.TestCase):
    def test_five_user_cases(self):
        self.assertEqual(len(load_user_cases()), 5)

    def test_all_user_cases_pass(self):
        failures = []
        for case in load_user_cases():
            problems = evaluate(case, run_case(case))
            if problems:
                failures.append(f"{case['id']}: " + "；".join(problems))
        self.assertEqual(failures, [], "\n".join(failures))

    def test_eval_set_has_30_cases(self):
        total = len(GOLDEN) + len(load_cases()) + len(load_user_cases())
        self.assertEqual(total, 30)

    def test_categories_are_distinct(self):
        categories = [case["category"] for case in load_user_cases()]
        self.assertEqual(len(categories), len(set(categories)))


if __name__ == "__main__":
    unittest.main()
