# -*- coding: utf-8 -*-
"""删除安全、消息会话与版本冲突测试。"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from weavetime import sessions, store
from weavetime.chat_flow import ChatFlowError, chat_turn, confirm_proposal
from weavetime.timeutil import TZ
from weavetime.week import resolve_week

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=TZ)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["WEAVETIME_STORE_PATH"] = str(Path(self.tmp.name) / "store.json")
        os.environ["WEAVETIME_SESSION_PATH"] = str(Path(self.tmp.name) / "sessions.json")
        store.reset()
        sessions.reset()
        self.week = resolve_week(None)[0].isoformat()

    def tearDown(self):
        os.environ.pop("WEAVETIME_STORE_PATH", None)
        os.environ.pop("WEAVETIME_SESSION_PATH", None)

    def confirmed(self, text="周五前交实验报告，4小时"):
        result = chat_turn(text, now=NOW)
        self.assertEqual(result["type"], "proposal", result)
        return confirm_proposal(
            result["session_id"], result["proposal_id"], result["version"], now=NOW
        )


class TestBlockDelete(Base):
    def test_delete_one_block_keeps_task(self):
        confirmed = self.confirmed()
        sid = confirmed["session_id"]
        week = confirmed["week_start"]
        task = store.get_calendar(week, sid)["tasks"][0]
        plan = store.get_plan(week, sid)["plan"]
        block = next(b for b in plan["blocks"] if b["task_id"] == task["task_id"])
        result = store.delete_plan_block(
            week, sid, task["task_id"], block["block_id"], expected_version=plan["version"]
        )
        self.assertTrue(result["deleted"])
        self.assertFalse(result["task_deleted"])
        self.assertGreater(result["remaining_minutes"], 0)
        self.assertTrue(result["plan_stale"])
        self.assertEqual(result["plan_version"], plan["version"] + 1)
        self.assertEqual(len(store.get_calendar(week, sid)["tasks"]), 1)
        self.assertTrue(result["unscheduled"])

    def test_cross_session_delete_is_rejected(self):
        confirmed = self.confirmed()
        other = sessions.get_or_create(None, NOW)
        plan = store.get_plan(confirmed["week_start"], confirmed["session_id"])["plan"]
        task = store.get_calendar(confirmed["week_start"], confirmed["session_id"])["tasks"][0]
        block = plan["blocks"][0]
        with self.assertRaises(store.StoreError) as ctx:
            store.delete_plan_block(
                confirmed["week_start"], other["session_id"], task["task_id"], block["block_id"]
            )
        self.assertEqual(ctx.exception.code, "TASK_NOT_FOUND")

    def test_block_must_belong_to_task(self):
        confirmed = self.confirmed()
        sid = confirmed["session_id"]
        week = confirmed["week_start"]
        plan = store.get_plan(week, sid)["plan"]
        with self.assertRaises(store.StoreError) as ctx:
            store.delete_plan_block(week, sid, "T_missing", plan["blocks"][0]["block_id"])
        self.assertEqual(ctx.exception.code, "TASK_NOT_FOUND")

    def test_plan_version_conflict(self):
        confirmed = self.confirmed()
        sid = confirmed["session_id"]
        week = confirmed["week_start"]
        plan = store.get_plan(week, sid)["plan"]
        task = store.get_calendar(week, sid)["tasks"][0]
        with self.assertRaises(store.StoreError) as ctx:
            store.delete_plan_block(
                week, sid, task["task_id"], plan["blocks"][0]["block_id"], expected_version=999
            )
        self.assertEqual(ctx.exception.code, "PLAN_VERSION_CONFLICT")

    def test_delete_last_block_without_shrink_keeps_task(self):
        confirmed = self.confirmed()
        sid = confirmed["session_id"]
        week = confirmed["week_start"]
        task = store.get_calendar(week, sid)["tasks"][0]
        plan = store.get_plan(week, sid)["plan"]
        blocks = [b for b in plan["blocks"] if b["task_id"] == task["task_id"]]
        for block in blocks:
            store.delete_plan_block(week, sid, task["task_id"], block["block_id"])
        self.assertEqual(len(store.get_plan(week, sid)["plan"]["blocks"]), 0)
        self.assertEqual(len(store.get_calendar(week, sid)["tasks"]), 1)
        result = store.delete_plan_block(
            week, sid, task["task_id"], "missing", expected_version=store.get_plan(week, sid)["plan"]["version"]
        ) if False else None

    def test_shrink_to_zero_deletes_task(self):
        confirmed = self.confirmed()
        sid = confirmed["session_id"]
        week = confirmed["week_start"]
        task = store.get_calendar(week, sid)["tasks"][0]
        plan = store.get_plan(week, sid)["plan"]
        blocks = [b for b in plan["blocks"] if b["task_id"] == task["task_id"]]
        last = None
        for block in blocks:
            last = store.delete_plan_block(
                week, sid, task["task_id"], block["block_id"], shrink_task=True
            )
        self.assertTrue(last["task_deleted"])
        self.assertEqual(last["remaining_minutes"], 0)
        self.assertEqual(len(store.get_calendar(week, sid)["tasks"]), 0)

    def test_whole_task_delete_requires_confirmation(self):
        confirmed = self.confirmed()
        sid, week = confirmed["session_id"], confirmed["week_start"]
        task = store.get_calendar(week, sid)["tasks"][0]
        with self.assertRaises(store.StoreError) as ctx:
            store.delete_task_scoped(week, sid, task["task_id"])
        self.assertEqual(ctx.exception.code, "TASK_CONFIRMED_REQUIRES_CONFIRM")
        result = store.delete_task_scoped(week, sid, task["task_id"], confirmed=True)
        self.assertTrue(result["deleted"])
        self.assertEqual(len(store.get_calendar(week, sid)["tasks"]), 0)

    def test_completed_task_can_be_deleted_after_choice(self):
        confirmed = self.confirmed()
        sid, week = confirmed["session_id"], confirmed["week_start"]
        task = store.get_calendar(week, sid)["tasks"][0]
        store.update_task(week, task["task_id"], {"status": "done"})
        result = store.delete_task_scoped(week, sid, task["task_id"], confirmed=True)
        self.assertTrue(result["deleted"])
        self.assertEqual(len(store.get_calendar(week, sid)["tasks"]), 0)

    def test_task_source_message_id_is_saved(self):
        proposal = chat_turn("周五前交实验报告，4小时", now=NOW)
        session = sessions.get(proposal["session_id"])
        self.assertTrue(session["tasks"][0].get("source_message_id"))
        self.assertEqual(session["tasks"][0]["source_message_id"], session["messages"][0]["message_id"])


class TestSessionsMessages(Base):
    def test_messages_are_persisted(self):
        result = chat_turn("你好", now=NOW)
        session = sessions.get(result["session_id"])
        self.assertGreaterEqual(len(session["messages"]), 2)
        self.assertEqual(session["messages"][0]["role"], "user")
        self.assertTrue(session["messages"][0]["message_id"].startswith("m_"))
        self.assertTrue(session["messages"][0]["turn_id"].startswith("t_"))
        self.assertIsInstance(session["session_version"], int)

    def test_pin_list_and_delete_session(self):
        result = chat_turn("你好", now=NOW)
        sid = result["session_id"]
        listed = sessions.list_sessions()
        self.assertTrue(any(item["session_id"] == sid for item in listed))
        sessions.set_pinned(sid, True)
        self.assertTrue(next(item for item in sessions.list_sessions() if item["session_id"] == sid)["pinned"])
        sessions.delete_session(sid)
        self.assertIsNone(sessions.get(sid))

    def test_edit_last_message_invalidates_old_proposal(self):
        result = chat_turn("周五前交实验报告，4小时", now=NOW)
        sid = result["session_id"]
        edited = sessions.edit_last_user_message(sid, "周六开会，2小时")
        self.assertTrue(edited["edited"])
        session = sessions.get(sid)
        self.assertIsNone(session["proposal"])
        new_result = chat_turn("周六开会，2小时", session_id=sid, now=NOW)
        self.assertEqual(new_result["type"], "proposal")
        self.assertNotEqual(new_result["proposal_id"], result["proposal_id"])

    def test_delete_unconfirmed_message_rolls_back_task(self):
        proposal = chat_turn("周五前交实验报告，4小时", now=NOW)
        sid = proposal["session_id"]
        session = sessions.get(sid)
        user = next(m for m in session["messages"] if m["role"] == "user")
        result = sessions.delete_message(sid, user["message_id"])
        self.assertTrue(result["removed_task_ids"])
        self.assertEqual(sessions.get(sid)["tasks"], [])
        self.assertIsNone(sessions.get(sid)["proposal"])

    def test_delete_confirmed_message_requires_choice(self):
        confirmed = self.confirmed()
        sid = confirmed["session_id"]
        session = sessions.get(sid)
        user = next(m for m in session["messages"] if m["role"] == "user")
        with self.assertRaises(sessions.SessionError) as ctx:
            sessions.delete_message(sid, user["message_id"])
        self.assertEqual(ctx.exception.code, "CONFIRMED_TASK_DELETE_CONFLICT")
        deleted = sessions.delete_message(sid, user["message_id"], delete_tasks=True)
        self.assertTrue(deleted["removed_task_ids"])
        self.assertEqual(len(store.get_calendar(confirmed["week_start"], sid)["tasks"]), 0)

    def test_session_version_conflict(self):
        result = chat_turn("你好", now=NOW)
        sid = result["session_id"]
        with self.assertRaises(sessions.SessionError) as ctx:
            sessions.delete_session(sid, expected_version=999)
        self.assertEqual(ctx.exception.code, "SESSION_VERSION_CONFLICT")


if __name__ == "__main__":
    unittest.main()
