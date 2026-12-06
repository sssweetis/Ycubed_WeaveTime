from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from weavetime.nlp import analyze_message, natural_language_to_contract, validate_natural_language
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
        self.assertEqual(task["title"], "西安交通大学观光")
        self.assertEqual(task["priority"], "medium")

    def test_weekday_and_report_is_hard(self):
        payload = natural_language_to_contract("周五交报告，大概2小时", now=NOW)
        task = payload["tasks"][0]
        self.assertEqual(task["deadline"], "2026-11-13T21:00:00+08:00")
        self.assertEqual(task["constraint_type"], "hard")
        self.assertEqual(task["priority"], "high")

    def test_local_plan_accepts_message(self):
        target = (datetime.now(TZ) + timedelta(days=1)).date()
        response = local_plan({"message": f"{target.month}.{target.day}晚上7点去西安交通大学观光，预计2小时"})
        self.assertEqual(response["mode"], "local")
        self.assertEqual(response["validation_result"]["status"], "pass")
        self.assertEqual(response["schedule_draft"][0]["date"], target.isoformat())
        self.assertEqual(response["schedule_draft"][0]["start_time"], "19:00")

    def test_explicit_period_creates_scheduling_window(self):
        analysis = analyze_message("周五下午交实验报告，大概2小时", now=NOW)
        self.assertEqual(analysis.target_date, "2026-11-13")
        self.assertEqual(analysis.window, {
            "start": "2026-11-13T12:00:00+08:00",
            "end": "2026-11-13T18:00:00+08:00",
        })

    def test_deadline_wording_does_not_lock_to_the_deadline_day(self):
        analysis = analyze_message("周五前交实验报告，大概2小时", now=NOW)
        self.assertEqual(analysis.target_date, "2026-11-13")
        self.assertIsNone(analysis.window)

    def test_review_subject_keeps_context(self):
        analysis = analyze_message("明天下午3点复习高数，预计1小时")
        self.assertTrue(analysis.complete)
        self.assertEqual(analysis.title, "复习高数")
        self.assertEqual(analysis.duration_minutes, 60)

    def test_obvious_non_task_is_rejected(self):
        for text in ("1", "周五", "可以", "??"):
            with self.assertRaises(ValueError):
                validate_natural_language(text)

    def test_chinese_date_and_time(self):
        payload = natural_language_to_contract("十一月二十一号我要开会上午九点开始", now=NOW)
        task = payload["tasks"][0]
        self.assertEqual(task["date"], "2026-11-21")
        self.assertEqual(task["start_time"], "09:00")
        self.assertEqual(task["end_time"], "10:00")
        self.assertEqual(task["title"], "开会")

    def test_invalid_date_falls_back_without_crashing(self):
        payload = natural_language_to_contract("2026年13月1日开会，预计1小时", now=NOW)
        self.assertEqual(len(payload["tasks"]), 1)
        self.assertIn("开会", payload["tasks"][0]["title"])

    def test_existing_tasks_are_merged(self):
        first_day = (datetime.now(TZ) + timedelta(days=1)).date()
        second_day = first_day + timedelta(days=1)
        first = local_plan({"message": f"{first_day.month}.{first_day.day}晚上7点去西安交通大学观光，预计2小时"})
        second = local_plan({
            "message": f"{second_day.month}.{second_day.day}上午9点开会，预计1小时",
            "existing_tasks": first["tasks"],
        })
        self.assertEqual(len(second["tasks"]), 2)
        self.assertEqual({task["task_id"] for task in second["tasks"]}, {"T1", "T2"})
        self.assertEqual(len(second["schedule_draft"]), 2)

    def test_intent_rules_intercept_and_preserve_title(self):
        from weavetime.nlp import analyze_message, classify_intent

        self.assertEqual(classify_intent("谢谢"), "chitchat")
        self.assertEqual(classify_intent("???"), "garbage")
        analysis = analyze_message("周五前复习高数，2小时", now=NOW)
        self.assertEqual(analysis.title, "复习高数")
        self.assertIn("复习高数", analysis.title)


if __name__ == "__main__":
    unittest.main()