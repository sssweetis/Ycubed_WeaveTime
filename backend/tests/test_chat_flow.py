# -*- coding: utf-8 -*-
"""对话状态机测试：意图、槽位、proposal 版本、并发确认、会话隔离。"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from weavetime import service, sessions, store
from weavetime.chat_flow import ChatFlowError, chat_turn, confirm_proposal, regenerate_proposal
from weavetime.nlp import analyze_message
from weavetime.timeutil import TZ, fingerprint, parse_dt
from weavetime.week import week_context

NOW = datetime(2026, 11, 17, 10, 0, tzinfo=TZ)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        os.environ["WEAVETIME_SESSION_PATH"] = str(Path(self.tmp.name) / "sessions.json")
        store.reset()
        sessions.reset()

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)
        os.environ.pop("WEAVETIME_SESSION_PATH", None)

    def turn(self, text, sid=None, now=NOW):
        return chat_turn(text, session_id=sid, now=now)

    def propose(self, text="周五前交实验报告，4小时", sid=None):
        result = self.turn(text, sid)
        self.assertEqual(result["type"], "proposal", result)
        return result

    def confirm(self, proposal, now=NOW):
        return confirm_proposal(proposal["session_id"], proposal["proposal_id"], proposal["version"], now=now)


class TestIntentAndSlots(Base):
    def test_greeting_number_date_and_affirm_do_not_schedule(self):
        for text in ("你好", "1", "周五", "可以", "这个系统怎么用"):
            result = self.turn(text)
            self.assertEqual(result["type"], "clarification", text)
            self.assertEqual(result["tasks_preview"], [], text)
            self.assertFalse(result["written"], text)
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)

    def test_incomplete_slots_are_saved_not_scheduled(self):
        first = self.turn("实验报告，4小时")
        self.assertEqual(first["type"], "clarification")
        sid = first["session_id"]
        draft = sessions.get(sid)["draft"]
        self.assertEqual(draft["title"], "实验报告")
        self.assertEqual(draft["duration_minutes"], 240)
        self.assertIsNone(draft["target_date"])
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)
        self.assertEqual(len(sessions.get(sid)["tasks"]), 0)

        second = self.turn("周五", sid)
        self.assertEqual(second["type"], "proposal")
        self.assertEqual(len(second["tasks_preview"]), 1)
        self.assertEqual(second["tasks_preview"][0]["estimated_minutes"], 240)
        self.assertTrue(second["tasks_preview"][0]["deadline"].startswith("2026-11-20"))

    def test_requested_weekday_period_stays_inside_that_period(self):
        result = self.turn("周五下午交实验报告，大概2小时")
        self.assertEqual(result["type"], "proposal", result)
        blocks = result["schedule_draft"]
        self.assertTrue(blocks)
        self.assertTrue(all(block["date"] == "2026-11-20" for block in blocks), blocks)
        self.assertTrue(all("12:00" <= block["start_time"] < block["end_time"] <= "18:00" for block in blocks), blocks)

    def test_next_week_period_does_not_move_to_current_week(self):
        result = self.turn("下周三上午开会1小时")
        self.assertEqual(result["type"], "proposal", result)
        blocks = result["schedule_draft"]
        self.assertTrue(blocks)
        self.assertTrue(all(block["date"] == "2026-11-25" for block in blocks), blocks)
        self.assertTrue(all("08:00" <= block["start_time"] < block["end_time"] <= "12:00" for block in blocks), blocks)

    def test_explicit_day_without_period_keeps_the_day(self):
        result = self.turn("这周六整理比赛材料，3小时")
        self.assertEqual(result["type"], "proposal", result)
        blocks = result["schedule_draft"]
        self.assertEqual({block["date"] for block in blocks}, {"2026-11-21"}, blocks)

    def test_scheduling_question_is_not_part_of_task_title(self):
        analysis = analyze_message("本周复习6小时怎么排", now=NOW)
        self.assertEqual(analysis.title, "复习")
        self.assertEqual(analysis.duration_minutes, 360)
        self.assertEqual(analysis.missing, [])
        self.assertEqual(analysis.allowed_dates, [
            "2026-11-17",
            "2026-11-18",
            "2026-11-19",
            "2026-11-20",
            "2026-11-21",
            "2026-11-22",
        ])

    def test_exact_start_only_asks_duration_then_keeps_the_time(self):
        first = self.turn("我周五17:30要吃饭")
        self.assertEqual(first["type"], "clarification", first)
        self.assertEqual(first["partial"]["missing"], ["duration"])
        self.assertTrue(first["partial"]["explicit_start"].startswith("2026-11-20T17:30"))
        second = self.turn("30分钟", sid=first["session_id"])
        self.assertEqual(second["type"], "proposal", second)
        self.assertEqual(
            [(b["date"], b["start_time"], b["end_time"]) for b in second["schedule_draft"]],
            [("2026-11-20", "17:30", "18:00")],
        )

    def test_noon_one_oclock_is_13_not_01(self):
        result = self.turn("明天中午我和朋友吃饭，一点钟开始，吃两小时")
        self.assertEqual(result["type"], "proposal", result)
        self.assertEqual(
            [(b["date"], b["start_time"], b["end_time"]) for b in result["schedule_draft"]],
            [("2026-11-18", "13:00", "15:00")],
        )

    def test_time_correction_updates_existing_task_instead_of_duplicating(self):
        first = self.turn("明天中午我和朋友吃饭，一点钟开始，吃两小时")
        self.assertEqual(first["type"], "proposal", first)
        corrected = self.turn("从下午两点开始", sid=first["session_id"])
        self.assertEqual(corrected["type"], "proposal", corrected)
        self.assertEqual(len(corrected["tasks_preview"]), 1)
        self.assertEqual(
            [(b["date"], b["start_time"], b["end_time"]) for b in corrected["schedule_draft"]],
            [("2026-11-18", "14:00", "16:00")],
        )

    def test_alt_separator_generates_two_tasks(self):
        result = self.turn("这周三下午两点到四点上体育课，另外周五晚上复习高数2小时")
        self.assertEqual(result["type"], "proposal", result)
        titles = [task["title"] for task in result["tasks_preview"]]
        self.assertEqual(titles, ["体育课", "复习高数"])
        self.assertEqual({block["date"] for block in result["schedule_draft"]}, {
            "2026-11-18", "2026-11-20",
        })

    def test_week_scope_splits_long_task_across_remaining_days(self):
        result = self.turn("本周复习6小时怎么排")
        self.assertEqual(result["type"], "proposal", result)
        self.assertEqual(sum(block["minutes"] for block in result["schedule_draft"]), 360)
        self.assertGreater(len({block["date"] for block in result["schedule_draft"]}), 1)

    def test_weekday_range_respects_evening_and_chunk_limit(self):
        result = self.turn("本周学习6小时，安排在周一到周日晚上，每次不超过1小时")
        self.assertEqual(result["type"], "proposal", result)
        self.assertTrue(result["schedule_draft"])
        self.assertTrue(all(block["start_time"] >= "18:00" for block in result["schedule_draft"]))
        self.assertTrue(all(block["minutes"] <= 60 for block in result["schedule_draft"]))
        self.assertTrue(all(block["date"] in {
            "2026-11-17", "2026-11-18", "2026-11-19",
            "2026-11-20", "2026-11-21", "2026-11-22"
        } for block in result["schedule_draft"]))

    def test_duration_only_merges_current_draft(self):
        first = self.propose()
        sid = first["session_id"]
        self.assertEqual(first["tasks_preview"][0]["estimated_minutes"], 240)
        second = self.turn("每周两小时", sid)
        self.assertEqual(second["type"], "proposal")
        self.assertEqual(len(second["tasks_preview"]), 1)
        self.assertEqual(second["tasks_preview"][0]["estimated_minutes"], 120)
        self.assertEqual(second["tasks_preview"][0]["title"], "实验报告")
        self.assertGreater(second["version"], first["version"])

    def test_multi_task_input_returns_one_proposal(self):
        result = self.turn("先健身再训练，各1小时，明天晚上")
        self.assertEqual(result["type"], "proposal")
        self.assertEqual(len(result["tasks_preview"]), 2)
        titles = {task["title"] for task in result["tasks_preview"]}
        self.assertIn("健身", "".join(titles))
        self.assertIn("训练", "".join(titles))
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)

    def test_regenerate_migrates_old_task_to_explicit_window(self):
        first = self.propose("周五下午交实验报告，大概2小时")
        sid = first["session_id"]
        session = sessions.get(sid)
        session["tasks"][0].pop("window_start", None)
        session["tasks"][0].pop("window_end", None)
        sessions.save(session)
        regenerated = regenerate_proposal(sid, mode="reschedule", now=NOW)
        blocks = regenerated["schedule_draft"]
        self.assertTrue(blocks)
        self.assertTrue(all(block["date"] == "2026-11-20" for block in blocks), blocks)
        self.assertTrue(all("12:00" <= block["start_time"] < block["end_time"] <= "18:00" for block in blocks), blocks)

    def test_update_task_generates_update_proposal(self):
        first = self.turn("周五前复习高数，2小时")
        self.assertEqual(first["type"], "proposal")
        sid = first["session_id"]
        updated = self.turn("把复习高数改到明天1小时", sid)
        self.assertEqual(updated["type"], "proposal")
        self.assertEqual(updated.get("operation"), "update")
        self.assertTrue(updated.get("target_task_id"))
        self.assertEqual(updated["tasks_preview"][0]["estimated_minutes"], 60)
        self.assertEqual(len(updated["tasks_preview"]), 1)
        self.assertIn("before", updated)
        self.assertIn("after", updated)
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)

    def test_chinese_and_relative_dates(self):
        chinese = analyze_message("十一月二十一号开会，2小时", now=NOW)
        self.assertEqual(chinese.target_date, "2026-11-21")
        self.assertEqual(chinese.duration_minutes, 120)
        self.assertTrue(chinese.complete)

        weekend = analyze_message("周六下午去图书馆，2小时", now=NOW)
        self.assertEqual(weekend.target_date, "2026-11-21")
        self.assertEqual(weekend.deadline, "2026-11-21T18:00:00+08:00")
        self.assertIsNotNone(weekend.window)

        past = analyze_message("11.13写完报告，4小时", now=NOW)
        self.assertTrue(past.past)
        self.assertIn("target_date_range", past.missing)

        merged = analyze_message(
            "每周两小时",
            now=NOW,
            draft={"title": "实验报告", "target_date": "2026-11-21"},
        )
        self.assertEqual(merged.intent, "amend_duration")
        self.assertEqual(merged.duration_minutes, 120)

    def test_server_timezone_is_fixed(self):
        self.assertEqual(week_context()["timezone"], "Asia/Shanghai")


    def test_fixed_time_range_creates_one_locked_block(self):
        result = self.turn("周三上午十点到十二点上体育课")
        self.assertEqual(result["type"], "proposal", result)
        self.assertEqual(len(result["tasks_preview"]), 1)
        task = result["tasks_preview"][0]
        self.assertEqual(task["title"], "体育课")
        self.assertEqual(task["date"], "2026-11-18")
        self.assertEqual(task["start_time"], "10:00")
        self.assertEqual(task["end_time"], "12:00")
        self.assertEqual(task["estimated_minutes"], 120)
        self.assertEqual(len(result["schedule_draft"]), 1)
        block = result["schedule_draft"][0]
        self.assertEqual(block["start_time"], "10:00")
        self.assertEqual(block["end_time"], "12:00")
        self.assertIn("锁定任务", block["reason"])


    def test_too_short_duration_returns_clarification(self):
        result = self.turn("请安排：12月3日 全天，预计2分钟，截止 2026-12-03 23:59")
        self.assertEqual(result["type"], "clarification")
        self.assertEqual(result["tasks_preview"], [])
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)
        self.assertIn("15 分钟", result["assistant_message"])

    def test_all_day_returns_clarification(self):
        result = self.turn("学习高数，12月3日全天，预计20分钟，截止 2026-12-03 23:59")
        self.assertEqual(result["type"], "clarification")
        self.assertEqual(result["tasks_preview"], [])
        self.assertIn("全天安排暂不支持", result["assistant_message"])
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)


class TestProposalAndConfirm(Base):
    def test_proposal_does_not_write(self):
        proposal = self.propose()
        self.assertTrue(proposal["proposal_id"].startswith("p_"))
        self.assertEqual(proposal["version"], 1)
        self.assertTrue(proposal["expires_at"])
        self.assertFalse(proposal["written"])
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)
        self.assertFalse(store.get_plan(None)["committed"])

    def test_confirm_writes_once(self):
        proposal = self.propose()
        confirmed = self.confirm(proposal)
        self.assertEqual(confirmed["type"], "confirmed")
        self.assertTrue(confirmed["written"])
        calendar = store.get_calendar(confirmed["week_start"], proposal["session_id"])
        self.assertEqual(len(calendar["tasks"]), 1)
        self.assertTrue(store.get_plan(confirmed["week_start"], proposal["session_id"])["committed"])

        with self.assertRaises(ChatFlowError) as ctx:
            self.confirm(proposal)
        self.assertEqual(ctx.exception.code, "PROPOSAL_ALREADY_CONFIRMED")

    def test_version_conflict(self):
        proposal = self.propose()
        with self.assertRaises(ChatFlowError) as ctx:
            confirm_proposal(proposal["session_id"], proposal["proposal_id"], proposal["version"] + 1, now=NOW)
        self.assertEqual(ctx.exception.code, "PROPOSAL_VERSION_CONFLICT")

    def test_expired_proposal(self):
        proposal = self.propose()
        session = sessions.get(proposal["session_id"])
        session["proposal"]["expires_at"] = (NOW - timedelta(minutes=1)).isoformat()
        sessions.save(session)
        with self.assertRaises(ChatFlowError) as ctx:
            self.confirm(proposal)
        self.assertEqual(ctx.exception.code, "PROPOSAL_EXPIRED")

    def test_plan_stale_when_tasks_change(self):
        proposal = self.propose()
        session = sessions.get(proposal["session_id"])
        session["tasks"][0]["estimated_minutes"] = 300
        sessions.save(session)
        with self.assertRaises(ChatFlowError) as ctx:
            self.confirm(proposal)
        self.assertEqual(ctx.exception.code, "PLAN_STALE")

    def test_task_expired(self):
        proposal = self.propose()
        session = sessions.get(proposal["session_id"])
        session["tasks"][0]["deadline"] = (NOW - timedelta(hours=1)).isoformat()
        session["proposal"]["draft_fingerprint"] = fingerprint(session["tasks"])
        sessions.save(session)
        with self.assertRaises(ChatFlowError) as ctx:
            self.confirm(proposal)
        self.assertEqual(ctx.exception.code, "TASK_EXPIRED")

    def test_schedule_conflict(self):
        proposal = self.propose()
        session = sessions.get(proposal["session_id"])
        blocks = session["proposal"]["blocks"]
        blocks.append({**blocks[0], "block_id": "overlap", "task_id": "overlap"})
        sessions.save(session)
        with self.assertRaises(ChatFlowError) as ctx:
            self.confirm(proposal)
        self.assertEqual(ctx.exception.code, "SCHEDULE_CONFLICT")

    def test_confirm_rollback_on_store_failure(self):
        proposal = self.propose()
        with mock.patch.object(store, "commit_session_plan", side_effect=RuntimeError("disk full")):
            with self.assertRaises(RuntimeError):
                self.confirm(proposal)
        session = sessions.get(proposal["session_id"])
        self.assertIsNone(session["confirmed_at"])
        self.assertEqual(session["proposal"]["status"], "proposed")
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)

    def test_concurrent_confirm_only_one_wins(self):
        proposal = self.propose()
        barrier = threading.Barrier(2)
        results: list[tuple[bool, str]] = []

        def worker():
            barrier.wait()
            try:
                self.confirm(proposal)
                results.append((True, "ok"))
            except ChatFlowError as exc:
                results.append((False, exc.code))

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sum(1 for ok, _ in results if ok), 1, results)
        self.assertEqual(
            [code for ok, code in results if not ok],
            ["PROPOSAL_ALREADY_CONFIRMED"],
            results,
        )

    def test_regenerate_keeps_task_count_and_returns_new_version(self):
        proposal = self.propose()
        before = len(proposal["tasks_preview"])
        regenerated = regenerate_proposal(proposal["session_id"], now=NOW)
        self.assertEqual(regenerated["type"], "proposal")
        self.assertGreater(regenerated["version"], proposal["version"])
        self.assertEqual(len(regenerated["tasks_preview"]), before)
        self.assertTrue(regenerated["schedule_draft"])
        self.assertEqual(len(store.get_calendar(None)["tasks"]), 0)
        confirmed = self.confirm(regenerated)
        self.assertEqual(confirmed["type"], "confirmed")
        self.assertEqual(len(store.get_calendar(confirmed["week_start"], proposal["session_id"])["tasks"]), before)

    def test_regenerate_reask_updates_instead_of_adding(self):
        proposal = self.propose()
        regenerated = regenerate_proposal(
            proposal["session_id"], mode="reask", text="周五前交实验报告，2小时", now=NOW
        )
        self.assertEqual(regenerated["type"], "proposal")
        self.assertEqual(len(regenerated["tasks_preview"]), 1)
        self.assertEqual(regenerated["tasks_preview"][0]["estimated_minutes"], 120)
        self.assertGreater(regenerated["version"], proposal["version"])

    def test_regenerate_without_session_fails(self):
        with self.assertRaises(ChatFlowError) as ctx:
            regenerate_proposal("s_missing_session", now=NOW)
        self.assertEqual(ctx.exception.code, "SESSION_NOT_FOUND")


class TestNegotiationAndIsolation(Base):
    def test_20h_is_negotiation_not_error(self):
        result = self.turn("明天前完成课程设计，20小时")
        self.assertEqual(result["type"], "negotiation")
        self.assertEqual(result["requested_minutes"], 1200)
        self.assertTrue(result["options"])
        self.assertFalse(result["written"])
        self.assertIsNone(sessions.get(result["session_id"])["proposal"])

    def test_20h_splits_into_focus_blocks(self):
        result = self.turn("本周日前完成课程设计，20小时")
        self.assertIn(result["type"], ("proposal", "negotiation"))
        if result["type"] == "proposal":
            blocks = result["schedule_draft"]
            self.assertGreaterEqual(len(blocks), 10)
            self.assertTrue(all(block["minutes"] <= 90 for block in blocks))

    def test_session_isolation(self):
        first = self.propose("周五前交实验报告，4小时")
        second = self.propose("周六开会，2小时")
        self.assertNotEqual(first["session_id"], second["session_id"])
        confirmed = self.confirm(first)
        week = confirmed["week_start"]
        self.assertEqual(len(store.get_calendar(week, first["session_id"])["tasks"]), 1)
        self.assertEqual(len(store.get_calendar(week, second["session_id"])["tasks"]), 0)
        self.assertEqual(len(store.get_calendar(week)["tasks"]), 1)

    def test_edit_after_confirm_marks_plan_stale(self):
        proposal = self.propose()
        confirmed = self.confirm(proposal)
        task = store.get_calendar(confirmed["week_start"], proposal["session_id"])["tasks"][0]
        store.update_task(confirmed["week_start"], task["task_id"], {"title": "改名后的报告"})
        self.assertTrue(store.get_plan(confirmed["week_start"], proposal["session_id"])["plan_stale"])

    def test_same_session_keeps_old_tasks_after_confirm(self):
        proposal = self.propose()
        confirmed = self.confirm(proposal)
        sid = proposal["session_id"]
        next_turn = self.turn("周六开会，2小时", sid)
        self.assertEqual(next_turn["type"], "proposal")
        titles = {task.get("title") for task in next_turn["tasks_preview"]}
        self.assertIn("实验报告", titles)
        self.assertEqual(len(next_turn["tasks_preview"]), 2)
        self.assertEqual(len(store.get_calendar(confirmed["week_start"], sid)["tasks"]), 1)

    def test_no_proposal_confirm_needs_clarification(self):
        session = sessions.get_or_create(None, NOW)
        with self.assertRaises(ChatFlowError) as ctx:
            confirm_proposal(session["session_id"], "p_missing", 1, now=NOW)
        self.assertEqual(ctx.exception.code, "NEED_CLARIFICATION")

    def test_persistence_across_store_instances(self):
        result = self.turn("周五前交实验报告，4小时")
        self.assertEqual(sessions.info()["sessions"], 1)
        # 模拟“另一个进程”：重新从文件读取
        loaded = sessions.get(result["session_id"])
        self.assertEqual(loaded["proposal"]["proposal_id"], result["proposal_id"])
        sessions.reset()
        self.assertIsNone(sessions.get(result["session_id"]))


class TestCapabilitiesAndPlanStale(Base):
    def test_capabilities_structure_is_fixed(self):
        caps = service.service_capabilities()
        self.assertEqual(caps["version"], "1.0")
        self.assertEqual(caps["week"]["timezone"], "Asia/Shanghai")
        self.assertEqual(caps["chat"]["types"], ["clarification", "proposal", "negotiation", "confirmed"])
        for code in ("NEED_CLARIFICATION", "TASK_EXPIRED", "SCHEDULE_CONFLICT", "PLAN_STALE", "PROPOSAL_ALREADY_CONFIRMED"):
            self.assertIn(code, caps["errorCodes"])

    def test_plan_stale_alias(self):
        store.add_task("2026-11-16", {"task_id": "T1", "title": "A", "estimated_minutes": 60, "deadline": "2026-11-20T18:00:00+08:00"})
        store.commit_plan("2026-11-16", [{"task_id": "T1"}], {"valid": True}, "fp")
        self.assertFalse(store.get_plan("2026-11-16")["plan_stale"])
        store.update_task("2026-11-16", "T1", {"title": "B"})
        self.assertTrue(store.get_plan("2026-11-16")["plan_stale"])


class TestHttpChat(Base):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _post(self, path, body):
        request = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_chat_and_confirm_over_http(self):
        status, proposal = self._post("/api/chat", {"text": "周五前交实验报告，4小时"})
        self.assertEqual(status, 200)
        self.assertEqual(proposal["type"], "proposal")
        status, confirmed = self._post(
            "/api/chat/confirm",
            {
                "session_id": proposal["session_id"],
                "proposal_id": proposal["proposal_id"],
                "version": proposal["version"],
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(confirmed["type"], "confirmed")
        self.assertTrue(confirmed["written"])

    def test_chat_profile_context_is_sanitized_and_saved(self):
        status, payload = self._post(
            "/api/chat",
            {
                "text": "你好",
                "profile_context": {
                    "gender": "female",
                    "age": 20,
                    "school": "  陕西师范大学  ",
                    "grade": "大三",
                    "major": "计算机科学学院",
                    "nickname": "不应保存",
                },
            },
        )
        self.assertEqual(status, 200)
        saved = sessions.get(payload["session_id"])
        self.assertEqual(saved["profile_context"], {
            "gender": "female",
            "age": 20,
            "school": "陕西师范大学",
            "grade": "大三",
            "major": "计算机科学学院",
        })

    def test_chat_rejects_invalid_profile_age(self):
        status, payload = self._post(
            "/api/chat",
            {"text": "你好", "profile_context": {"age": 0}},
        )
        self.assertEqual(status, 400)
        self.assertIn("age", payload["error"]["message"])

    def test_chat_clarification_over_http(self):
        status, payload = self._post("/api/chat", {"text": "你好"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["type"], "clarification")
        self.assertEqual(payload["tasks_preview"], [])

    def _get(self, path):
        with urllib.request.urlopen(f"{self.base}{path}", timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))

    def test_task_list_and_complete_over_http(self):
        status, proposal = self._post("/api/chat", {"text": "周五前交实验报告，4小时"})
        self.assertEqual(status, 200)
        status, confirmed = self._post(
            "/api/chat/confirm",
            {
                "session_id": proposal["session_id"],
                "proposal_id": proposal["proposal_id"],
                "version": proposal["version"],
            },
        )
        self.assertEqual(status, 200)

        week = confirmed["week_start"]
        status, tasks = self._get(f"/api/tasks?week_start={week}&session_id={proposal['session_id']}")
        self.assertEqual(status, 200)
        self.assertEqual(len(tasks["tasks"]), 1)
        task_id = tasks["tasks"][0]["task_id"]

        status, completed = self._post(
            f"/api/tasks/{task_id}/complete?week_start={week}&session_id={proposal['session_id']}",
            {},
        )
        self.assertEqual(status, 200)
        self.assertTrue(completed["completed"])
        self.assertEqual(completed["task"]["status"], "done")
        self.assertTrue(completed["plan_stale"])

    def test_regenerate_over_http_returns_new_proposal(self):
        status, proposal = self._post("/api/chat", {"text": "周五前交实验报告，4小时"})
        self.assertEqual(status, 200)
        status, regenerated = self._post(
            "/api/chat/regenerate",
            {"session_id": proposal["session_id"], "mode": "reschedule"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(regenerated["type"], "proposal")
        self.assertGreater(regenerated["version"], proposal["version"])
        self.assertEqual(len(regenerated["tasks_preview"]), len(proposal["tasks_preview"]))
        self.assertFalse(regenerated["written"])

    def test_block_delete_and_session_list_over_http(self):
        status, proposal = self._post("/api/chat", {"text": "周五前交实验报告，4小时"})
        status, confirmed = self._post(
            "/api/chat/confirm",
            {
                "session_id": proposal["session_id"],
                "proposal_id": proposal["proposal_id"],
                "version": proposal["version"],
            },
        )
        self.assertEqual(status, 200)
        week = confirmed["week_start"]
        block = confirmed["schedule_draft"][0]
        status, deleted = self._post(
            f"/api/tasks/{block['task_id']}/blocks/delete",
            {
                "session_id": proposal["session_id"],
                "week_start": week,
                "block_id": block["block_id"],
            },
        )
        self.assertEqual(status, 200, deleted)
        self.assertFalse(deleted["task_deleted"])
        self.assertGreater(deleted["remaining_minutes"], 0)
        self.assertTrue(deleted["plan_stale"])
        status, listed = self._get("/api/sessions")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["session_id"] == proposal["session_id"] for item in listed["sessions"]))


class _EchoHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # noqa: A003
        pass

    def do_POST(self):  # noqa: N802
        from weavetime.orchestrator import local_plan

        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        payload = json.dumps(local_plan(body), ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class TestMockRealConsistency(Base):
    def test_local_and_proxy_agree_on_non_tasks(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _EchoHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_address[1]}/api/plan"
        try:
            from weavetime.orchestrator import local_plan, plan_from_contract

            with mock.patch.dict(os.environ, {"PLAN_UPSTREAM_MODE": "proxy", "PLAN_UPSTREAM_URL": url}):
                for text in ("1", "你好", "周五", "可以"):
                    local = local_plan({"message": text})
                    proxy = plan_from_contract({"message": text})
                    self.assertEqual(local["tasks"], proxy["tasks"], text)
                    self.assertEqual(local["schedule_draft"], proxy["schedule_draft"], text)
                    self.assertEqual(local["validation_result"]["status"], "not_run", text)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
