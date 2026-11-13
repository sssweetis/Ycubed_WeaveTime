"""对话澄清与附件：先澄清不建任务、附件只解析文本、坏输入不影响存储。"""

from __future__ import annotations

import base64
import os
import tempfile
import unittest
from pathlib import Path

from weavetime import store
from weavetime.chat import chat
from weavetime.service import attachment_capability, handle_attachment_parse, handle_plan_reschedule
from weavetime.week import current_week_start


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        store.reset()

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)

    def task_count(self):
        return len(store.get_calendar(None)["tasks"])


class TestChat(Base):
    def test_vague_input_returns_questions_without_creating_task(self):
        result = chat("学习20小时")
        self.assertEqual(result["mode"], "clarify")
        self.assertTrue(result["clarifying_questions"])
        self.assertEqual(result["tasks_preview"], [])
        self.assertFalse(result["written"])
        self.assertEqual(self.task_count(), 0)

    def test_complete_input_returns_proposal_without_writing(self):
        result = chat("周五前写完实验报告，大概4小时")
        self.assertEqual(result["mode"], "propose")
        self.assertEqual(len(result["tasks_preview"]), 1)
        self.assertTrue(result["need_confirmation"])
        self.assertFalse(result["written"])
        self.assertEqual(self.task_count(), 0)

    def test_empty_input_asks_for_input(self):
        result = chat("")
        self.assertEqual(result["mode"], "clarify")
        self.assertEqual(self.task_count(), 0)

    def test_missing_duration_asks(self):
        result = chat("明天交实验报告")
        self.assertEqual(result["mode"], "clarify")
        ids = [q["id"] for q in result["clarifying_questions"]]
        self.assertIn("q_duration", ids)

    def test_invalid_date_asks_instead_of_crashing(self):
        result = chat("2月30日写完报告，4小时")
        self.assertEqual(result["mode"], "clarify")
        ids = [q["id"] for q in result["clarifying_questions"]]
        self.assertIn("q_deadline", ids)

    def test_week_defaults_to_current(self):
        result = chat("学习20小时")
        self.assertEqual(result["week_start"], current_week_start().isoformat())
        self.assertEqual(result["week_start_source"], "today")


class TestAttachments(Base):
    def test_supported_types(self):
        cap = attachment_capability()
        self.assertTrue(cap["enabled"])
        self.assertIn("txt", cap["types"])
        self.assertIn("md", cap["types"])

    def test_parse_txt(self):
        status, payload = handle_attachment_parse({"filename": "课程通知.txt", "content": "周五前交实验报告"})
        self.assertEqual(status, 200)
        self.assertTrue(payload["supported"])
        self.assertIn("实验报告", payload["text"])
        self.assertEqual(self.task_count(), 0)

    def test_parse_base64(self):
        content = "作业：第三章习题"
        status, payload = handle_attachment_parse(
            {"filename": "a.md", "content_base64": base64.b64encode(content.encode()).decode()}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["text"], content)

    def test_unsupported_type(self):
        status, payload = handle_attachment_parse({"filename": "a.pdf", "content": "x"})
        self.assertEqual(status, 415)
        self.assertEqual(payload["error"]["code"], "ATTACHMENT_UNSUPPORTED")

    def test_too_large(self):
        status, payload = handle_attachment_parse({"filename": "a.txt", "content": "x" * (65 * 1024)})
        self.assertEqual(status, 413)

    def test_missing_content(self):
        from weavetime.adapter import ContractError

        with self.assertRaises(ContractError):
            handle_attachment_parse({"filename": "a.txt"})


class TestReschedule(Base):
    def test_reschedule_returns_diff_and_does_not_write(self):
        store.add_task("2026-11-02", {"task_id": "T1", "title": "A", "estimated_minutes": 120, "deadline": "2026-11-06T18:00:00+08:00"})
        status, payload = handle_plan_reschedule({"week_start": "2026-11-02"})
        self.assertEqual(status, 200)
        self.assertIn("changes", payload)
        self.assertIn("added", payload["changes"])
        self.assertFalse(store.get_plan("2026-11-02")["committed"])

    def test_reschedule_with_current_draft_counts_unchanged(self):
        store.add_task("2026-11-02", {"task_id": "T1", "title": "A", "estimated_minutes": 120, "deadline": "2026-11-06T18:00:00+08:00"})
        first = handle_plan_reschedule({"week_start": "2026-11-02"})[1]
        second = handle_plan_reschedule(
            {"week_start": "2026-11-02", "current_draft": first["schedule_draft"]}
        )[1]
        self.assertEqual(second["changes"]["added"], 0)
        self.assertEqual(second["changes"]["removed"], 0)
        self.assertGreater(second["changes"]["unchanged"], 0)


if __name__ == "__main__":
    unittest.main()
