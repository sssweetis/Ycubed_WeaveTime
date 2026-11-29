"""对话澄清与附件：先澄清不建任务、附件只解析文本、坏输入不影响存储。"""

from __future__ import annotations

import base64
import io
import os
import tempfile
import unittest
import zipfile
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
        for ext in ("txt", "md", "docx", "pdf", "png", "jpg"):
            self.assertIn(ext, cap["types"])
        self.assertGreaterEqual(cap["maxBytes"], 5 * 1024 * 1024)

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
        status, payload = handle_attachment_parse({"filename": "a.exe", "content": "x"})
        self.assertEqual(status, 415)
        self.assertEqual(payload["error"]["code"], "ATTACHMENT_UNSUPPORTED")

    def test_docx_text(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "word/document.xml",
                "<w:document><w:body><w:p><w:r><w:t>周五前交实验报告</w:t></w:r></w:p></w:body></w:document>",
            )
        status, payload = handle_attachment_parse(
            {"filename": "通知.docx", "content_base64": base64.b64encode(buffer.getvalue()).decode()}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["type"], "docx")
        self.assertEqual(payload["parse_status"], "parsed")
        self.assertIn("实验报告", payload["text"])

    def test_pdf_text(self):
        body = b"%PDF-1.4\n1 0 obj<<>>stream\nBT (Hello PDF report) Tj ET\nendstream\nendobj\n%%EOF"
        status, payload = handle_attachment_parse(
            {"filename": "a.pdf", "content_base64": base64.b64encode(body).decode()}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["type"], "pdf")
        self.assertIn("Hello PDF", payload["text"])

    def test_image_metadata(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (320).to_bytes(4, "big") + (200).to_bytes(4, "big")
        status, payload = handle_attachment_parse(
            {"filename": "截图.png", "content_base64": base64.b64encode(png).decode()}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["parse_status"], "metadata_only")
        self.assertEqual(payload["meta"]["width"], 320)

    def test_binary_requires_base64(self):
        status, payload = handle_attachment_parse({"filename": "a.pdf", "content": "not base64"})
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "ATTACHMENT_BINARY_REQUIRED")

    def test_corrupt_binary_returns_422(self):
        status, payload = handle_attachment_parse(
            {"filename": "a.pdf", "content_base64": base64.b64encode(b"not a pdf").decode()}
        )
        self.assertEqual(status, 422)
        self.assertEqual(payload["error"]["code"], "ATTACHMENT_TYPE_MISMATCH")

    def test_docx_candidates_without_writing(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "word/document.xml",
                "<w:document><w:body><w:p><w:r><w:t>课程通知：请于2026-12-20前提交实验报告，预计2小时</w:t></w:r></w:p></w:body></w:document>",
            )
        status, payload = handle_attachment_parse(
            {
                "filename": "通知.docx",
                "content_base64": base64.b64encode(buffer.getvalue()).decode(),
                "document_date": "2026-12-01",
            }
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["document_type"], "课程通知")
        self.assertEqual(len(payload["candidates"]), 1)
        candidate = payload["candidates"][0]
        self.assertIn("实验报告", candidate["title"])
        self.assertTrue(candidate["resolved_deadline"].startswith("2026-12-20"))
        self.assertEqual(candidate["estimated_minutes"], 120)
        self.assertEqual(candidate["missing"], [])
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)

    def test_document_without_duration_has_missing(self):
        text = "请于2026-12-20前提交课程论文"
        status, payload = handle_attachment_parse({"filename": "a.txt", "content": text})
        self.assertEqual(status, 200)
        candidate = payload["candidates"][0]
        self.assertIsNone(candidate["estimated_minutes"])
        self.assertIn("estimated_minutes", candidate["missing"])

    def test_ambiguous_deadline_is_not_guessed(self):
        text = "近期提交比赛材料"
        status, payload = handle_attachment_parse({"filename": "a.txt", "content": text})
        self.assertEqual(status, 200)
        candidate = payload["candidates"][0]
        self.assertIsNone(candidate["resolved_deadline"])
        self.assertIn("deadline", candidate["missing"])

    def test_image_requires_ocr_and_no_candidates(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (10).to_bytes(4, "big") + (10).to_bytes(4, "big")
        status, payload = handle_attachment_parse(
            {"filename": "通知.png", "content_base64": base64.b64encode(png).decode()}
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ocr_required"])
        self.assertEqual(payload["candidates"], [])

    def test_too_large(self):
        status, payload = handle_attachment_parse({"filename": "a.txt", "content": "x" * (65 * 1024)})
        self.assertEqual(status, 413)

    def test_missing_content(self):
        from weavetime.adapter import ContractError

        with self.assertRaises(ContractError):
            handle_attachment_parse({"filename": "a.txt"})


    def test_docx_table_does_not_leak_xml(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "word/document.xml",
                (
                    "<w:document><w:body><w:tbl><w:tr>"
                    "<w:tc><w:p><w:r><w:t>实验报告</w:t></w:r></w:p></w:tc>"
                    "<w:tc><w:p><w:r><w:t>2026-12-08 23:59</w:t></w:r></w:p></w:tc>"
                    "</w:tr></w:tbl></w:body></w:document>"
                ),
            )
        status, payload = handle_attachment_parse(
            {"filename": "课程大纲.docx", "content_base64": base64.b64encode(buffer.getvalue()).decode()}
        )
        self.assertEqual(status, 200)
        self.assertIn("实验报告", payload["text"])
        self.assertIn("2026-12-08 23:59", payload["text"])
        self.assertNotIn("<w:", payload["text"])


    def test_docx_table_candidate_keeps_row_fields(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "word/document.xml",
                (
                    "<w:document><w:body><w:tbl><w:tr>"
                    "<w:tc><w:p><w:r><w:t>实验报告</w:t></w:r></w:p></w:tc>"
                    "<w:tc><w:p><w:r><w:t>2026-12-08 23:59</w:t></w:r></w:p></w:tc>"
                    "<w:tc><w:p><w:r><w:t>预计需要4小时</w:t></w:r></w:p></w:tc>"
                    "</w:tr></w:tbl></w:body></w:document>"
                ),
            )
        status, payload = handle_attachment_parse(
            {"filename": "课程大纲.docx", "content_base64": base64.b64encode(buffer.getvalue()).decode()}
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["candidates"]), 1)
        candidate = payload["candidates"][0]
        self.assertEqual(candidate["title"], "实验报告")
        self.assertEqual(candidate["resolved_deadline"], "2026-12-08T23:59:00+08:00")
        self.assertEqual(candidate["estimated_minutes"], 240)


    def test_numbered_text_tasks_get_clean_titles(self):
        text = (
            "课程作业通知\n"
            "1. 第三章习题：请在11月28日23:59前提交，预计需要2小时。\n"
            "2. 英语听力训练：请在12月1日前完成，预计1小时。\n"
            "请同学们按时完成。"
        )
        status, payload = handle_attachment_parse({"filename": "通知.txt", "content": text})
        self.assertEqual(status, 200)
        self.assertEqual([item["title"] for item in payload["candidates"]], ["第三章习题", "英语听力训练"])
        self.assertEqual(payload["candidates"][0]["resolved_deadline"], "2026-11-28T23:59:00+08:00")

    def test_metadata_row_is_not_task(self):
        status, payload = handle_attachment_parse(
            {"filename": "通知.txt", "content": "提交方式：课程平台。"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["candidates"], [])

    def test_relative_document_deadline_uses_document_date(self):
        status, payload = handle_attachment_parse(
            {
                "filename": "项目通知.txt",
                "content": "请在下周五前提交创新项目中期报告，预计需要3小时。",
                "document_date": "2026-11-20",
            }
        )
        self.assertEqual(status, 200)
        candidate = payload["candidates"][0]
        self.assertEqual(candidate["title"], "创新项目中期报告")
        self.assertEqual(candidate["resolved_deadline"], "2026-11-27T23:59:00+08:00")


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
