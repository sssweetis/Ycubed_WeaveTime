"""本地 HTTP 服务：把排程器封装成 AgentArts 可调用的工具服务。

为什么用标准库 http.server 而不是 FastAPI：
- 比赛现场、评委电脑、队友电脑都不一定能装依赖；
- 零依赖意味着 `python -m weavetime.service` 就能跑，演示不会因为环境挂掉；
- 接口形状与 FastAPI 版一致，之后要迁移只改这一层。

接口：
  GET  /healthz        健康检查
  GET  /v1/schema      请求/响应结构说明（给 AgentArts 工具配置用）
  POST /v1/schedule    排程：{tasks, events, constraints} -> plan
  POST /v1/validate    只校验给定 blocks，不排程
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .models import SCHEMA_VERSION, TOOL_VERSION, ScheduleRequest, SchemaError
from .adapter import ContractError, validate_contract
from .orchestrator import current_mode, plan_from_contract
from .scheduler import schedule
from .timeutil import canonical_json, dumps_pretty, fingerprint
from .validator import validate

MAX_BODY_BYTES = 512 * 1024  # 512KB，足够 20 个任务的请求


def _envelope(payload: dict, request_body: dict) -> dict:
    """统一响应包装。fingerprint 用于现场证明"相同输入 -> 相同输出"。"""
    return {
        "toolVersion": TOOL_VERSION,
        "schemaVersion": SCHEMA_VERSION,
        "requestFingerprint": fingerprint(request_body),
        "planFingerprint": fingerprint(payload.get("plan", payload)),
        **payload,
    }


def handle_schedule(body: dict) -> tuple[int, dict]:
    request = ScheduleRequest.parse(body)
    plan = schedule(request)
    return 200, _envelope({"plan": plan.to_dict()}, body)


def handle_validate(body: dict) -> tuple[int, dict]:
    raw = dict(body)
    blocks_raw = raw.pop("blocks", [])
    if not isinstance(blocks_raw, list):
        raise SchemaError("blocks 必须是数组", "$.blocks")
    request = ScheduleRequest.parse(raw)
    blocks = [_block_from_dict(item) for item in blocks_raw]
    issues = validate(request, blocks)
    return 200, _envelope(
        {
            "issues": [i.to_dict() for i in issues],
            "summary": {
                "errorCount": sum(1 for i in issues if i.severity == "error"),
                "warningCount": sum(1 for i in issues if i.severity == "warning"),
                "hardConstraintSatisfied": not any(i.severity == "error" for i in issues),
            },
        },
        body,
    )


def handle_plan(body: dict) -> tuple[int, dict]:
    """统一编排入口：契约 v1 进、契约 v1 出。"""
    return 200, plan_from_contract(body)


def handle_contract_validate(body: dict) -> tuple[int, dict]:
    return 200, validate_contract(body)


def _block_from_dict(raw: dict):
    from .models import PlanBlock
    from .timeutil import parse_dt

    return PlanBlock(
        task_id=raw["taskId"],
        task_title=raw.get("taskTitle", raw["taskId"]),
        start=parse_dt(raw["start"]),
        end=parse_dt(raw["end"]),
        chunk_index=int(raw.get("chunkIndex", 1)),
        chunk_minutes=int(raw.get("chunkMinutes", 0)),
        reason=raw.get("reason", ""),
        evidence=raw.get("evidence", ""),
        confidence=raw.get("confidence", "medium"),
    )


SCHEMA_DOC = {
    "toolVersion": TOOL_VERSION,
    "schemaVersion": SCHEMA_VERSION,
    "endpoints": {
        "POST /v1/schedule": {
            "input": {
                "schemaVersion": "1.0.0（可选）",
                "constraints": {
                    "horizonStart": "2026-10-26T00:00:00+08:00（必填，建议周一零点）",
                    "horizonDays": 7,
                    "sleepStart": "23:30",
                    "sleepEnd": "07:30",
                    "workWindowStart": "08:00",
                    "workWindowEnd": "23:00",
                    "dailyTaskLimitMinutes": 360,
                    "focusBlockMinutes": 90,
                    "bufferMinutes": 15,
                    "preferredFocusWindows": [["09:00", "11:30"]],
                    "noWorkDays": [],
                    "granularityMinutes": 15,
                },
                "events": [
                    {"id": "e_ml_class", "title": "机器学习课", "start": "2026-10-26T08:00:00+08:00",
                     "end": "2026-10-26T09:40:00+08:00", "recurrence": "weekly", "locked": True}
                ],
                "tasks": [
                    {"id": "t_report", "title": "人工智能实验报告", "deadline": "2026-10-30T18:00:00+08:00",
                     "estimateMinutes": 360, "priority": "high", "splittable": True,
                     "minChunkMinutes": 45, "dependsOn": [], "constraintLevel": "hard",
                     "estimateSource": "user", "sourceText": "周五前交实验报告"}
                ],
            },
            "output": {
                "blocks": "[{taskId, taskTitle, start, end, chunkIndex, chunkMinutes, reason, evidence, confidence}]",
                "unscheduled": "[{taskId, reasonCode, reason, placedMinutes, remainingMinutes, options}]",
                "issues": "[{code, severity, message, taskIds}]",
                "summary": "{blockCount, scheduledMinutes, unscheduledCount, errorCount, hardConstraintSatisfied, ...}",
            },
            "determinism": "相同输入返回相同 plan；requestFingerprint 与 planFingerprint 可用于比对。",
        },
        "POST /v1/validate": {"input": "tasks + events + constraints + blocks", "output": "{issues, summary}"},
        "POST /api/plan": {
            "purpose": "统一编排入口（前端只调这个），契约 v1 进、契约 v1 出",
            "input": "{tasks, calendar_events, schedule_draft?, daily_load_limit_minutes?, week_start?}",
            "output": "{assistant_message, clarifying_questions, tasks, schedule_draft, validation_result, need_confirmation, metrics}",
            "modes": {
                "local": "默认；契约 -> 适配层 -> 本地排程 -> 契约，不消耗 token",
                "proxy": "转发到 PLAN_UPSTREAM_URL（AgentArts 网关），需配置该环境变量",
            },
        },
        "POST /api/validate": {"input": "tasks + calendar_events + schedule_draft", "output": "{valid, errors, warnings, metrics}"},
    },
    "errorFormat": {"error": {"code": "SCHEMA_ERROR", "message": "字段级错误说明", "details": [{"path", "message"}]}},
}


class Handler(BaseHTTPRequestHandler):
    server_version = "WeaveTimeScheduler/1.0"
    protocol_version = "HTTP/1.1"

    # 静默默认访问日志，避免演示时刷屏；需要排查时设 WEAVETIME_ACCESS_LOG=1
    def log_message(self, fmt, *args):  # noqa: A003
        if os.environ.get("WEAVETIME_ACCESS_LOG") == "1":
            super().log_message(fmt, *args)

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):  # noqa: N802
        self._send(204, {})

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0].rstrip("/")
        if path in ("", "/healthz", "/v1/healthz"):
            self._send(
                200,
                {
                    "status": "ok",
                    "toolVersion": TOOL_VERSION,
                    "schemaVersion": SCHEMA_VERSION,
                    "planApi": current_mode(),
                },
            )
            return
        if path == "/v1/schema":
            self._send(200, SCHEMA_DOC)
            return
        self._send(404, {"error": {"code": "NOT_FOUND", "message": f"未知路径 {self.path}"}})

    def do_POST(self):  # noqa: N802
        path = self.path.split("?")[0].rstrip("/")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send(400, {"error": {"code": "BAD_BODY", "message": "请求体为空或超过 512KB"}})
            return
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send(400, {"error": {"code": "BAD_JSON", "message": f"不是合法 JSON：{exc}"}})
            return
        if not isinstance(body, dict):
            self._send(400, {"error": {"code": "BAD_JSON", "message": "顶层必须是 JSON 对象"}})
            return

        try:
            if path == "/v1/schedule":
                status, payload = handle_schedule(body)
            elif path == "/v1/validate":
                status, payload = handle_validate(body)
            elif path == "/api/plan":
                status, payload = handle_plan(body)
            elif path == "/api/validate":
                status, payload = handle_contract_validate(body)
            else:
                self._send(404, {"error": {"code": "NOT_FOUND", "message": f"未知路径 {self.path}"}})
                return
        except SchemaError as exc:
            self._send(400, {"error": {"code": "SCHEMA_ERROR", "message": exc.message, "details": exc.details}})
            return
        except ContractError as exc:
            code = 503 if exc.path.startswith("$.env") or exc.path.startswith("$.upstream") else 400
            self._send(
                code,
                {"error": {"code": "CONTRACT_ERROR" if code == 400 else "UPSTREAM_UNAVAILABLE",
                           "message": exc.message, "details": exc.details}},
            )
            return
        except Exception as exc:  # noqa: BLE001  —— 现场演示不能白屏，必须返回结构化错误
            self._send(500, {"error": {"code": "INTERNAL_ERROR", "message": str(exc)}})
            return

        self._send(status, payload)


def run(host: str | None = None, port: int | None = None) -> None:
    host = host or os.environ.get("WEAVETIME_HOST") or "127.0.0.1"
    port = port or int(os.environ.get("WEAVETIME_PORT") or os.environ.get("APP_PORT") or 8000)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"织时排程服务已启动：http://{host}:{port}")
    print(f"  健康检查  GET  http://{host}:{port}/healthz")
    print(f"  接口文档  GET  http://{host}:{port}/v1/schema")
    print(f"  统一入口  POST http://{host}:{port}/api/plan")
    print(f"  排程工具  POST http://{host}:{port}/v1/schedule")
    print(f"  编排模式  {current_mode()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
