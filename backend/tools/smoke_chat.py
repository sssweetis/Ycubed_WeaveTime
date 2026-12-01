# -*- coding: utf-8 -*-
"""对话/排程 smoke test：覆盖队长 11/18 清单。

用法：
    cd backend
    python tools/smoke_chat.py

脚本使用临时 store/session 文件，不会污染运行数据。
"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weavetime import service, sessions, store
from weavetime.timeutil import TZ
from weavetime.week import current_week_start, today

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def post(base: str, path: str, body: dict) -> tuple[int, dict]:
    request = urllib.request.Request(
        base + path,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def get(base: str, path: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(base + path, timeout=15) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def main() -> int:
    tmp = tempfile.TemporaryDirectory()
    os.environ["WEAVETIME_STORE_PATH"] = str(Path(tmp.name) / "store.json")
    os.environ["WEAVETIME_SESSION_PATH"] = str(Path(tmp.name) / "sessions.json")
    store.reset()
    sessions.reset()

    server = ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    try:
        # 1) 非任务输入不进入 Scheduler
        for text in ("帮助", "1", "周五", "可以"):
            status, payload = post(base, "/api/chat", {"text": text})
            check(
                f"intent {text!r} -> clarification",
                status == 200 and payload.get("type") == "clarification" and not payload.get("tasks_preview"),
                payload.get("type", status),
            )

        # 2) 缺时长/时间 -> clarification，不建任务
        status, payload = post(base, "/api/chat", {"text": "安排周五报告"})
        check(
            "安排周五报告 -> clarification",
            status == 200 and payload.get("type") == "clarification" and not payload.get("written"),
            payload.get("type", status),
        )
        check("clarification 未写任务", len(store.get_calendar(None)["tasks"]) == 0)

        # 3) 完整任务 -> proposal；每周两小时合并草稿
        status, proposal = post(base, "/api/chat", {"text": "周五前交实验报告，4小时"})
        check(
            "完整任务 -> proposal",
            status == 200 and proposal.get("type") == "proposal" and proposal.get("version") == 1,
            proposal.get("type", status),
        )
        check("proposal 未写任务", len(store.get_calendar(None)["tasks"]) == 0)
        sid = proposal.get("session_id")
        status, merged = post(base, "/api/chat", {"session_id": sid, "text": "每周两小时"})
        tasks = merged.get("tasks_preview") or []
        check(
            "每周两小时合并当前草稿",
            status == 200
            and merged.get("type") == "proposal"
            and len(tasks) == 1
            and tasks[0].get("estimated_minutes") == 120,
            f"tasks={len(tasks)}",
        )
        proposal = merged

        # 3.1) 重新生成：复用会话，返回新版本，任务数不变
        status, regenerated = post(
            base,
            "/api/chat/regenerate",
            {"session_id": proposal.get("session_id"), "mode": "reschedule"},
        )
        regen_tasks = regenerated.get("tasks_preview") or []
        check(
            "重新生成返回新方案且不重复任务",
            status == 200
            and regenerated.get("type") == "proposal"
            and int(regenerated.get("version") or 0) > int(proposal.get("version") or 0)
            and len(regen_tasks) == 1
            and not regenerated.get("written"),
            f"v={regenerated.get('version')} tasks={len(regen_tasks)}",
        )
        message = str(regenerated.get("assistant_message") or "")
        check(
            "解释不含工程术语",
            "时间块" not in message and "硬约束" not in message,
            message[:50],
        )
        proposal = regenerated

        # 4) 20 小时 -> negotiation options，不直接生成
        status, negotiation = post(base, "/api/chat", {"text": "明天前完成课程设计，20小时"})
        check(
            "20 小时 -> negotiation",
            status == 200
            and negotiation.get("type") == "negotiation"
            and bool(negotiation.get("options"))
            and not negotiation.get("written"),
            negotiation.get("type", status),
        )

        # 5) Scheduler 不排过去时间（当前周、昨天截止）
        now = datetime.now(TZ)
        week = current_week_start().isoformat()
        yesterday = (today() - timedelta(days=1)).isoformat()
        status, scheduled = post(
            base,
            "/v1/schedule",
            {
                "constraints": {"horizonStart": f"{week}T00:00:00+08:00"},
                "tasks": [
                    {
                        "id": "past",
                        "title": "过期任务",
                        "deadline": f"{yesterday}T18:00:00+08:00",
                        "estimateMinutes": 60,
                        "priority": "high",
                    }
                ],
            },
        )
        check(
            "Scheduler 拒绝过去时间",
            status == 200
            and scheduled.get("plan", {}).get("summary", {}).get("blockCount") == 0
            and scheduled.get("plan", {}).get("summary", {}).get("unscheduledCount") == 1,
            str(scheduled.get("plan", {}).get("summary")),
        )

        # 6) Validator 拒绝重叠
        friday = (current_week_start() + timedelta(days=4)).isoformat()
        status, validated = post(
            base,
            "/api/validate",
            {
                "week_start": week,
                "tasks": [
                    {
                        "task_id": "T1",
                        "title": "报告",
                        "deadline": f"{friday}T18:00:00+08:00",
                        "estimated_minutes": 120,
                        "priority": "high",
                    }
                ],
                "schedule_draft": [
                    {"task_id": "T1", "date": friday, "start_time": "09:00", "end_time": "10:00"},
                    {"task_id": "T1", "date": friday, "start_time": "09:30", "end_time": "10:30"},
                ],
            },
        )
        codes = [item.get("code") for item in (validated.get("errors") or [])]
        check("Validator 拒绝重叠", status == 200 and not validated.get("valid") and "OVERLAP" in codes, str(codes))

        # 7) 确认写入 + 会话隔离
        status, confirmed = post(
            base,
            "/api/chat/confirm",
            {
                "session_id": proposal.get("session_id"),
                "proposal_id": proposal.get("proposal_id"),
                "version": proposal.get("version"),
            },
        )
        check("confirm -> confirmed", status == 200 and confirmed.get("type") == "confirmed" and confirmed.get("written"))
        check(
            "confirm 只写一条任务",
            len(store.get_calendar(confirmed.get("week_start"), proposal.get("session_id"))["tasks"]) == 1,
        )

        # 7.1) 任务清单读取 + 完成状态
        status, task_list = get(
            base,
            f"/api/tasks?week_start={confirmed.get('week_start')}&session_id={proposal.get('session_id')}",
        )
        task_id = (task_list.get("tasks") or [{}])[0].get("task_id")
        check(
            "任务清单读取",
            status == 200 and len(task_list.get("tasks") or []) == 1 and bool(task_id),
            f"tasks={len(task_list.get('tasks') or [])}",
        )
        status, completed = post(
            base,
            f"/api/tasks/{task_id}/complete?week_start={confirmed.get('week_start')}&session_id={proposal.get('session_id')}",
            {},
        )
        check(
            "任务完成状态写回",
            status == 200 and completed.get("completed") and completed.get("task", {}).get("status") == "done",
            str(completed.get("task", {}).get("status")),
        )

        # 7.2) Word / 图片 / 不支持类型
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "word/document.xml",
                "<w:document><w:body><w:p><w:r><w:t>周五前交实验报告</w:t></w:r></w:p></w:body></w:document>",
            )
        status, docx = post(
            base,
            "/api/attachments/parse",
            {"filename": "通知.docx", "content_base64": base64.b64encode(buffer.getvalue()).decode()},
        )
        check(
            "Word 附件解析",
            status == 200 and docx.get("type") == "docx" and "实验报告" in (docx.get("text") or ""),
            docx.get("parse_status", status),
        )
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (320).to_bytes(4, "big") + (200).to_bytes(4, "big")
        status, image = post(
            base,
            "/api/attachments/parse",
            {"filename": "课表.png", "content_base64": base64.b64encode(png).decode()},
        )
        check(
            "图片附件解析",
            status == 200 and image.get("parse_status") == "metadata_only" and image.get("meta", {}).get("width") == 320,
            image.get("parse_status", status),
        )
        status, unsupported = post(
            base,
            "/api/attachments/parse",
            {"filename": "a.exe", "content": "x"},
        )
        check(
            "不支持类型明确失败",
            status == 415 and unsupported.get("error", {}).get("code") == "ATTACHMENT_UNSUPPORTED",
            str(status),
        )

        status, other = post(base, "/api/chat", {"text": "周六开会，2小时"})
        other_sid = other.get("session_id")
        check("新会话独立", other_sid != proposal.get("session_id"))
        check(
            "新会话不读历史任务",
            (other.get("tasks_preview") or [{}])[0].get("title") != "实验报告",
            str([task.get("title") for task in other.get("tasks_preview") or []]),
        )

        status, caps = get(base, "/api/capabilities")
        check(
            "capabilities 固定结构",
            status == 200
            and caps.get("chat", {}).get("types") == ["clarification", "proposal", "negotiation", "confirmed"],
            str(caps.get("version")),
        )
    finally:
        server.shutdown()
        server.server_close()
        tmp.cleanup()

    failed = [name for name, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    if failed:
        print("FAILED: " + "; ".join(failed))
        return 1
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
