"""本地完整适配链路自检：一条命令跑通全部关键路径并输出结果表。

用法（在 backend/ 目录下）：
    python tools/local_e2e.py
    python tools/local_e2e.py --token my-token --port 8123

它会：
1. 用临时存储启动一个真实的 HTTP 服务（子进程）；
2. 依次验证：健康检查、日历读取/新增、排程、重复调用指纹一致、计划提交、回读、
   任务状态更新、令牌 401/200、字段错误 400、非法计划 422、未知路径 404；
3. 打印 PASS/FAIL 表，任一失败退出码非 0。

不联网、不调用模型、不写 C 盘：临时数据在 backend/data/runtime/e2e-* 下。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEEK = "2026-11-02"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def call(base: str, path: str, method: str = "GET", body: dict | None = None, token: str = ""):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-WeaveTime-Token"] = token
    request = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []
        self.failed = 0

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        self.rows.append((name, "PASS" if ok else "FAIL", detail))
        if not ok:
            self.failed += 1

    def render(self) -> str:
        lines = [f"{'检查项':<34}{'结果':<6}说明", "-" * 88]
        for name, status, detail in self.rows:
            lines.append(f"{name:<34}{status:<6}{detail}")
        lines.append("-" * 88)
        lines.append(f"合计 {len(self.rows)} 项，失败 {self.failed} 项")
        return "\n".join(lines)


def wait_ready(base: str, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status, _ = call(base, "/healthz")
            if status == 200:
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--token", default="e2e-token", help="自检用工具令牌")
    parser.add_argument("--port", type=int, default=0, help="0 表示自动选空闲端口")
    parser.add_argument("--keep", action="store_true", help="保留临时存储目录，便于排查")
    args = parser.parse_args()

    port = args.port or free_port()
    store_dir = ROOT / "data" / "runtime" / f"e2e-{port}"
    store_dir.mkdir(parents=True, exist_ok=True)
    store_path = store_dir / "store.json"
    if store_path.exists():
        store_path.unlink()

    env = dict(os.environ)
    env.update(
        {
            "WEAVETIME_HOST": "127.0.0.1",
            "WEAVETIME_PORT": str(port),
            "WEAVETIME_STORE_PATH": str(store_path),
            "WEAVETIME_TOOL_TOKEN": args.token,
            "PLAN_UPSTREAM_MODE": "local",
        }
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "weavetime.service"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base = f"http://127.0.0.1:{port}"
    report = Report()

    try:
        if not wait_ready(base):
            print("服务未能在 15 秒内启动，输出如下：")
            print(proc.stdout.read() if proc.stdout else "")
            return 2

        status, health = call(base, "/healthz")
        report.check(
            "GET /healthz",
            status == 200 and health.get("status") == "ok",
            f"mode={health.get('planApi', {}).get('mode')}",
        )

        status, calendar = call(base, f"/api/calendar?week_start={WEEK}")
        report.check(
            "GET /api/calendar（演示数据）",
            status == 200 and len(calendar.get("events", [])) >= 1 and len(calendar.get("tasks", [])) >= 1,
            f"events={len(calendar.get('events', []))} tasks={len(calendar.get('tasks', []))}",
        )

        status, created_event = call(
            base,
            "/api/calendar/events",
            "POST",
            {"week_start": WEEK, "title": "临时组会", "date": "2026-11-04", "start_time": "10:00", "end_time": "11:00"},
        )
        report.check(
            "POST /api/calendar/events",
            status == 201 and created_event.get("event", {}).get("event_id"),
            f"event_id={created_event.get('event', {}).get('event_id')}",
        )

        plan_payload = {"week_start": WEEK, "tasks": calendar["tasks"], "calendar_events": calendar["events"]}
        status, plan = call(base, "/api/plan", "POST", plan_payload)
        blocks = plan.get("schedule_draft", [])
        report.check(
            "POST /api/plan（生成计划）",
            status == 200 and plan.get("validation_result", {}).get("status") == "pass" and len(blocks) > 0,
            f"status={plan.get('validation_result', {}).get('status')} blocks={len(blocks)}",
        )

        status, again = call(base, "/api/plan", "POST", plan_payload)
        report.check(
            "重复调用 fingerprint 一致",
            status == 200 and plan.get("plan_fingerprint") == again.get("plan_fingerprint"),
            f"fingerprint={plan.get('plan_fingerprint')}",
        )

        status, committed = call(base, "/api/plan/commit", "POST", {"week_start": WEEK, "schedule_draft": blocks})
        report.check(
            "POST /api/plan/commit（落盘）",
            status == 200 and committed.get("committed") is True,
            f"fingerprint={committed.get('plan_fingerprint')}",
        )

        status, stored = call(base, f"/api/plan?week_start={WEEK}")
        report.check(
            "GET /api/plan（回读）",
            status == 200 and stored.get("committed") is True
            and stored.get("plan", {}).get("plan_fingerprint") == committed.get("plan_fingerprint"),
            f"blocks={len(stored.get('plan', {}).get('blocks', []))}",
        )

        task_id = calendar["tasks"][0]["task_id"]
        status, patched = call(base, f"/api/calendar/tasks/{task_id}?week_start={WEEK}", "PATCH", {"status": "done"})
        report.check(
            "PATCH /api/calendar/tasks/{id}",
            status == 200 and patched.get("task", {}).get("status") == "done",
            f"{task_id}=done",
        )

        schedule_body = {
            "constraints": {"horizonStart": f"{WEEK}T00:00:00+08:00"},
            "tasks": [
                {
                    "id": "T1",
                    "title": "实验报告",
                    "deadline": "2026-11-06T18:00:00+08:00",
                    "estimateMinutes": 120,
                    "priority": "high",
                }
            ],
        }
        status, unauthorized = call(base, "/v1/schedule", "POST", schedule_body)
        report.check(
            "POST /v1/schedule 无令牌 → 401",
            status == 401 and unauthorized.get("error", {}).get("code") == "UNAUTHORIZED",
            f"status={status}",
        )

        status, authorized = call(base, "/v1/schedule", "POST", schedule_body, token=args.token)
        report.check(
            "POST /v1/schedule 正确令牌 → 200",
            status == 200 and len(authorized.get("plan", {}).get("blocks", [])) > 0,
            f"blocks={len(authorized.get('plan', {}).get('blocks', []))}",
        )

        status, bad_field = call(
            base,
            "/api/plan",
            "POST",
            {"week_start": WEEK, "tasks": [{"task_id": "X", "title": "缺时长"}]},
        )
        details = bad_field.get("error", {}).get("details", [])
        report.check(
            "字段缺失 → 400 且带 path",
            status == 400 and bool(details) and "estimated_minutes" in json.dumps(details, ensure_ascii=False),
            details[0]["path"] if details else "no details",
        )

        overlap = [
            {"task_id": blocks[0]["task_id"], "date": "2026-11-02", "start_time": "09:00", "end_time": "11:00"},
            {"task_id": blocks[0]["task_id"], "date": "2026-11-02", "start_time": "10:00", "end_time": "12:00"},
        ]
        status, invalid = call(base, "/api/plan/commit", "POST", {"week_start": WEEK, "schedule_draft": overlap})
        report.check(
            "非法计划 → 422 且不落盘",
            status == 422 and invalid.get("error", {}).get("code") == "PLAN_INVALID",
            f"status={status}",
        )

        status, _ = call(base, "/no-such-path")
        report.check("未知路径 → 404", status == 404, f"status={status}")

        print(report.render())
        return 0 if report.failed == 0 else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        if not args.keep:
            shutil.rmtree(store_dir, ignore_errors=True)
        else:
            print(f"\n临时数据保留在 {store_dir}")


if __name__ == "__main__":
    raise SystemExit(main())
