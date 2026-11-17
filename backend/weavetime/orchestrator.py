"""统一编排入口 POST /api/plan 的实现。

两种模式（环境变量 PLAN_UPSTREAM_MODE）：

- local（默认）：契约 v1 -> 适配层 -> 本地排程/校验 -> 契约 v1。
  用于开发、联调、演示兜底；不消耗任何模型 token。
- proxy：把请求原样转发给 PLAN_UPSTREAM_URL（AgentArts 网关 / 后端上游），
  要求上游返回契约 v1 结构。用于验证"前端 → 后端 → AgentArts → 工具"完整链路。
  AK/SK 与签名不进本仓库，由上游地址与鉴权头通过环境变量注入。

契约 v1 见 docs/05-data-contract.md；结构见 schemas/plan.schema.json。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .adapter import ContractError, to_contract_response, to_schedule_request
from .models import ScheduleRequest
from .nlp import analyze_message, analysis_to_contract
from .scheduler import schedule
from .timeutil import fingerprint
from .week import resolve_week, today

DEFAULT_TIMEOUT = 30
REQUIRED_KEYS = ("assistant_message", "tasks", "schedule_draft", "validation_result", "need_confirmation")


def current_mode() -> dict:
    mode = os.environ.get("PLAN_UPSTREAM_MODE", "local").strip().lower()
    return {
        "mode": mode,
        "upstreamConfigured": bool(os.environ.get("PLAN_UPSTREAM_URL")),
        "upstreamHost": _host_of(os.environ.get("PLAN_UPSTREAM_URL", "")),
    }


def plan_from_contract(payload: dict) -> dict:
    """统一入口：返回契约 v1 响应。"""
    mode = current_mode()["mode"]
    if mode == "proxy":
        return _proxy_plan(payload)
    if mode != "local":
        raise ContractError(f"未知 PLAN_UPSTREAM_MODE：{mode}（只支持 local / proxy）", "$.mode")
    return local_plan(payload)


def _clarification_response(analysis, week_start: str | None) -> dict:
    """信息不完整时返回契约形状的空计划：不建任务、不排程、不写日历。"""
    week_day, source = resolve_week(week_start if isinstance(week_start, str) else None)
    questions = analysis.questions or [
        {
            "id": "q_intro",
            "question": "请补充任务名称、预计时长和最晚完成时间。",
            "options": [{"id": "q_intro_free", "label": "我来输入"}],
            "free_input": True,
        }
    ]
    return {
        "mode": "local",
        "type": "clarification",
        "session_id": None,
        "assistant_message": questions[0]["question"],
        "clarifying_questions": questions,
        "tasks": [],
        "schedule_draft": [],
        "unscheduled": [],
        "validation_result": {
            "status": "not_run",
            "reason": analysis.note or "信息不完整，未进入排程",
            "errors": [],
            "warnings": [],
        },
        "need_confirmation": False,
        "written": False,
        "week_start": week_day.isoformat(),
        "week_start_source": source,
        "today": today().isoformat(),
        "partial": analysis.to_dict(),
        "metrics": {
            "block_count": 0,
            "scheduled_minutes": 0,
            "unscheduled_count": 0,
            "daily_load": {},
            "hard_constraint_satisfied": False,
        },
        "plan_fingerprint": fingerprint([]),
    }


def local_plan(payload: dict) -> dict:
    """本地模式：完全确定性，可离线运行。

    浏览器发送 ``{"message": "..."}`` 时，先做一次确定性自然语言解析；
    已经符合契约 v1 的结构化请求保持不变。
    """
    if isinstance(payload.get("message"), str) and payload["message"].strip():
        analysis = analyze_message(payload["message"])
        if not analysis.complete:
            return _clarification_response(analysis, payload.get("week_start"))
        payload = analysis_to_contract(
            analysis,
            existing_tasks=payload.get("existing_tasks"),
            week_start=payload.get("week_start"),
        )
    request_dict = to_schedule_request(payload)
    meta = request_dict.get("meta", {})
    request = ScheduleRequest.parse(request_dict)
    plan = schedule(request)
    response = to_contract_response(plan, request, echo_tasks=payload.get("tasks"))
    response["mode"] = "local"
    response["week_start"] = meta.get("week_start")
    response["week_start_source"] = meta.get("week_start_source")
    response["today"] = meta.get("today")
    return response


def _proxy_plan(payload: dict) -> dict:
    url = os.environ.get("PLAN_UPSTREAM_URL", "").strip()
    if not url:
        raise ContractError(
            "proxy 模式缺少 PLAN_UPSTREAM_URL：请配置 AgentArts 网关地址后再切换模式",
            "$.env.PLAN_UPSTREAM_URL",
        )
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json; charset=utf-8"}
    auth = os.environ.get("PLAN_UPSTREAM_AUTH", "").strip()
    if auth:
        headers["Authorization"] = auth
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    timeout = int(os.environ.get("PLAN_UPSTREAM_TIMEOUT", DEFAULT_TIMEOUT))

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise ContractError(f"上游返回 {exc.code}：{detail}", "$.upstream.error") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ContractError(f"无法连接上游 {_host_of(url)}：{exc}", "$.upstream.unreachable") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError("上游返回的不是合法 JSON", "$.upstream.invalid") from exc
    if not isinstance(data, dict):
        raise ContractError("上游返回的顶层必须是 JSON 对象", "$.upstream.invalid")

    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ContractError(
            f"上游响应不符合契约 v1，缺少字段：{', '.join(missing)}", "$.upstream.invalid"
        )
    data["mode"] = "proxy"
    return data


def _host_of(url: str) -> str:
    if not url:
        return ""
    without_scheme = url.split("://", 1)[-1]
    return without_scheme.split("/", 1)[0]
