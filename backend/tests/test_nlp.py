from __future__ import annotations

import unittest
from datetime import datetime

from weavetime.nlp import natural_language_to_contract
from weavetime.orchestrator import local_plan
from weavetime.timeutil import TZ


NOW = datetime(2026, 11, 12, 10, 0, tzinfo=TZ)


class NaturalLanguageAdapterTest(unittest.TestCase):
    def test_numeric_date_time_and_title(self):
        payload = natural_language_to_contract(
            "请帮我安排：2026年11月13日晚上7点去西安交通大学观光，预计2小时。",
            now=NOW,
        )
        task = payload["tasks"][0]
        self.assertEqual(task["date"], "2026-11-13")
        self.assertEqual(task["start_time"], "19:00")
        self.assertEqual(task["end_time"], "21:00")
        self.assertEqual(task["title"], "去西安交通大学观光")
        self.assertEqual(task["priority"], "medium")

    def test_weekday_and_report_is_hard(self):
        payload = natural_language_to_contract("周五交报告，大概2小时", now=NOW)
        task = payload["tasks"][0]
        self.assertEqual(task["deadline"], "2026-11-13T21:00:00+08:00")
        self.assertEqual(task["constraint_type"], "hard")
        self.assertEqual(task["priority"], "high")

    def test_local_plan_accepts_message(self):
        response = local_plan({"message": "11.13晚上7点去西安交通大学观光，预计2小时"})
        self.assertEqual(response["mode"], "local")
        self.assertEqual(response["validation_result"]["status"], "pass")
        self.assertEqual(response["schedule_draft"][0]["date"], "2026-11-13")
        self.assertEqual(response["schedule_draft"][0]["start_time"], "19:00")


if __name__ == "__main__":
    unittest.main()