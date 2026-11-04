"""20 条边界场景的回归测试（数据源与报告脚本共用）。"""

from __future__ import annotations

import unittest

from weavetime.scenarios import evaluate, load_cases, run_case


class TestBoundaryScenarios(unittest.TestCase):
    def test_all_scenarios_pass(self):
        cases = load_cases()
        self.assertGreaterEqual(len(cases), 15, "边界场景不应少于 15 条")
        self.assertLessEqual(len(cases), 20, "边界场景按计划控制在 20 条以内")
        failures = []
        for case in cases:
            try:
                result = run_case(case)
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{case['id']}: 执行异常 {type(exc).__name__}: {exc}")
                continue
            problems = evaluate(case, result)
            if problems:
                failures.append(f"{case['id']}: " + "；".join(problems))
        self.assertEqual(failures, [], "\n".join(failures))

    def test_categories_cover_required_topics(self):
        categories = {case["category"] for case in load_cases()}
        required = {"时间重叠", "时间不足", "依赖", "无空档", "截止冲突", "非法字段", "计划提交"}
        missing = required - categories
        self.assertEqual(missing, set(), f"缺少这些类别的场景：{missing}")


if __name__ == "__main__":
    unittest.main()
