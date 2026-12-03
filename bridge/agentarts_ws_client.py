"""AgentArts Runtime WebSocket 客户端（当前运行时真实可用路径）。

背景（2026-12-03 实测）：
- `managed-weavetime-planner-v0` 是 JiuwenClaw/OfficeClaw 运行时；
- HTTP `/invocations` 没有注册 entrypoint，返回 404 `{"error":"No entrypoint defined"}`；
- HTTP `/invocations/v1/chat/completions` 不存在；
- `GET /invocations/ping` 返回 Healthy；
- 真正可用的是 WebSocket `/runtimes/{name}/ws`，协议为 E2A `chat.send`。

鉴权：
- IAM V11-HMAC-SHA256，握手 Header 必须**最小集**：
  `x-hw-agentarts-session-id` + SDK 自动生成的 `Host` / `X-Sdk-Date` / `Authorization`。
- 额外的 `Accept` / `User-Agent` / `X-Request-Id` 会导致网关 401（已实测）。

模型配置：
- 运行时未配置 `API_BASE` / `MODEL_NAME`，但可以在 `chat.send.params.model_client_config`
  中按请求传入；API Key 从运行时版本环境变量 `API_KEY` 读取，或由本地环境显式提供。
- 本客户端只把 Key 放在内存，不写日志、不写响应。

对外仍然是 ``call(payload, headers) -> contract-v1``，供 bridge/server.py 的 /plan 使用。
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agentarts_http_client import (  # noqa: E402
    _hash,
    _message,
    _redact,
    extract_contract,
)

REQUIRED_KEYS = ("assistant_message", "tasks", "schedule_draft", "validation_result", "need_confirmation")
_DEFAULT_MODEL_BASE = "https://api.modelarts-maas.com/openai/v1"
_DEFAULT_MODEL_NAME = "GLM-5.3"
_MODEL_CACHE: dict[str, str] | None = None


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _runtime_name() -> str:
    return _env("AGENTARTS_RUNTIME_NAME", "managed-weavetime-planner-v0")


def _ws_url() -> str:
    explicit = _env("AGENTARTS_WS_URL")
    if explicit:
        url = explicit
    else:
        base = _env("AGENTARTS_HTTP_URL")
        if not base:
            host = _env("AGENTARTS_RUNTIME_HOST")
            if not host:
                raise RuntimeError("缺少 AGENTARTS_WS_URL（或 AGENTARTS_HTTP_URL / AGENTARTS_RUNTIME_HOST）")
            if "://" not in host:
                host = "https://" + host
            base = f"{host.rstrip('/')}/runtimes/{_runtime_name()}/ws"
        if "/invocations" in base:
            base = base.split("/invocations", 1)[0] + "/ws"
        elif not base.rstrip("/").endswith("/ws"):
            base = base.rstrip("/") + "/runtimes/" + _runtime_name() + "/ws"
        url = base
    if url.startswith("ws://"):
        url = "wss://" + url[len("ws://"):]
    elif url.startswith("https://"):
        url = "wss://" + url[len("https://"):]
    elif url.startswith("http://"):
        url = "ws://" + url[len("http://"):]
    return url


def _https_url(ws_url: str) -> str:
    if ws_url.startswith("wss://"):
        return "https://" + ws_url[len("wss://"):]
    if ws_url.startswith("ws://"):
        return "http://" + ws_url[len("ws://"):]
    return ws_url


def _session_id(payload: dict) -> str:
    explicit = payload.get("session_id") or _env("AGENTARTS_SESSION_ID")
    raw = str(explicit or f"bridge-{_env('AGENTARTS_SESSION_PREFIX', 'weavetime')}-{_hash(payload)}")
    safe = re.sub(r"[^A-Za-z0-9_-]", "-", raw)[:64]
    return safe or "weavetime-session"


def _signed_handshake_headers(session_id: str, ws_url: str) -> list[str]:
    from apig_sdk.signer import HttpRequest, Signer

    region = _env("AGENTARTS_REGION", "cn-southwest-2")
    signer = Signer("V11-HMAC-SHA256", region)
    signer.Key = _env("AGENTARTS_AK") or _env("HW_AK")
    signer.Secret = _env("AGENTARTS_SK") or _env("HW_SK")
    if not signer.Key or not signer.Secret:
        raise RuntimeError("缺少 AGENTARTS_AK / AGENTARTS_SK")
    headers = {"x-hw-agentarts-session-id": session_id}
    req = HttpRequest("GET", _https_url(ws_url), headers, "")
    signer.Sign(req)
    # websocket-client 会自己发送 Host；重复发送会导致签名/握手异常
    return [f"{k}: {v}" for k, v in req.headers.items() if k.lower() != "host"]


def _http_get_json(url: str) -> dict:
    from apig_sdk.signer import HttpRequest, Signer

    signer = Signer("SDK-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK") or _env("HW_AK")
    signer.Secret = _env("AGENTARTS_SK") or _env("HW_SK")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    security_token = _env("AGENTARTS_SECURITY_TOKEN")
    if security_token:
        headers["X-Security-Token"] = security_token
    req = HttpRequest("GET", url, headers, "")
    signer.Sign(req)
    http_req = urllib.request.Request(url, headers=req.headers, method="GET")
    try:
        with urllib.request.urlopen(http_req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"AgentArts 控制面 HTTP {exc.code}：{_redact(raw[:500])}") from exc


def _runtime_detail() -> dict:
    endpoint = _env("AGENTARTS_OPENAPI_ENDPOINT", "https://agentarts.cn-southwest-2.myhuaweicloud.com").rstrip("/")
    runtime_id = _env("AGENTARTS_RUNTIME_ID")
    if not runtime_id:
        name = _runtime_name()
        listing = _http_get_json(f"{endpoint}/v1/core/runtimes?name={name}&match_type=EXACT&limit=10")
        items = listing.get("items") or []
        if not items:
            raise RuntimeError(f"控制面找不到运行时：{name}")
        runtime_id = items[0]["id"]
    return _http_get_json(f"{endpoint}/v1/core/runtimes/{runtime_id}")


def _model_config() -> dict:
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return dict(_MODEL_CACHE)

    key = _env("AGENTARTS_MODEL_API_KEY")
    base = _env("AGENTARTS_MODEL_BASE_URL", _DEFAULT_MODEL_BASE)
    name = _env("AGENTARTS_MODEL_NAME", _DEFAULT_MODEL_NAME)

    if not key:
        try:
            detail = _runtime_detail()
            envs = {
                item.get("key"): item.get("value")
                for item in (detail.get("version_detail") or {}).get("environment_variables") or []
                if isinstance(item, dict)
            }
            key = str(envs.get("API_KEY") or "")
            meta = envs.get("agent_metadata")
            if meta:
                parsed = json.loads(meta)
                model = parsed.get("model_config") or {}
                base = str(model.get("base_url") or base)
                name = str(model.get("name") or name)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"无法从运行时读取模型配置：{_redact(str(exc))}") from exc

    if not key:
        raise RuntimeError("缺少模型 API Key（AGENTARTS_MODEL_API_KEY 或运行时环境变量 API_KEY）")
    _MODEL_CACHE = {"api_key": key, "api_base": base, "model_name": name}
    return dict(_MODEL_CACHE)


def _questions(obj: dict) -> list[dict]:
    result = []
    for item in obj.get("questions") or []:
        if not isinstance(item, dict):
            continue
        options = []
        for option in item.get("options") or []:
            if isinstance(option, dict):
                options.append({"label": option.get("label") or "", "description": option.get("description") or ""})
        result.append(
            {
                "question": item.get("question") or "请补充信息",
                "header": item.get("header") or "",
                "multi_select": bool(item.get("multi_select")),
                "options": options,
            }
        )
    return result


def _handle_frame(raw: str, state: dict) -> bool:
    """处理一帧；返回 True 表示本轮结束。"""
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return False
    if not isinstance(obj, dict):
        return False

    status = str(obj.get("status") or "")
    if status == "failed" or obj.get("response_kind") == "e2a.error":
        body = obj.get("body") or {}
        message = body.get("message") if isinstance(body, dict) else body
        raise RuntimeError(f"AgentArts E2A 失败：{_redact(str(message or obj)[:800])}")

    body = obj.get("body") or {}
    if isinstance(body, dict):
        event_type = body.get("event_type")
        delta_kind = body.get("delta_kind")
        delta = body.get("delta")

        if delta_kind == "text" and event_type == "chat.delta" and isinstance(delta, str):
            state["text"].append(delta)
        elif delta_kind == "custom" and isinstance(delta, dict):
            inner_type = delta.get("event_type")
            if inner_type == "chat.delta":
                content = delta.get("content")
                if isinstance(content, str):
                    state["text"].append(content)
            elif inner_type == "chat.final":
                content = delta.get("content")
                if isinstance(content, str) and content.strip():
                    state["final"] = content
            elif inner_type == "chat.ask_user_question":
                state["questions"].extend(_questions(delta))
            elif inner_type == "chat.error":
                raise RuntimeError(f"AgentArts 流式错误：{_redact(str(delta.get('error') or delta)[:800])}")
            # chat.reasoning / tool_* / usage / evolution_status 不进入最终文本
        elif isinstance(delta, dict):
            inner_type = delta.get("event_type")
            if inner_type == "chat.delta" and isinstance(delta.get("content"), str):
                state["text"].append(delta["content"])
            elif inner_type == "chat.final" and isinstance(delta.get("content"), str) and delta["content"].strip():
                state["final"] = delta["content"]
            elif inner_type == "chat.ask_user_question":
                state["questions"].extend(_questions(delta))
            elif inner_type == "chat.error":
                raise RuntimeError(f"AgentArts 流式错误：{_redact(str(delta.get('error') or delta)[:800])}")

    return bool(obj.get("is_final")) or status in ("succeeded", "completed")


def call(payload: dict, headers: dict | None = None) -> dict:
    import websocket  # type: ignore

    timeout = int(_env("AGENTARTS_WS_TIMEOUT", _env("AGENTARTS_HTTP_TIMEOUT", "180")))
    session_id = _session_id(payload)
    ws_url = _ws_url()
    model = _model_config()
    request_id = str(uuid.uuid4())

    handshake = _signed_handshake_headers(session_id, ws_url)
    try:
        ws = websocket.create_connection(ws_url, header=handshake, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"AgentArts WebSocket 连接失败：{_redact(str(exc))}") from exc

    state: dict[str, Any] = {"text": [], "final": "", "questions": []}
    try:
        # 读取初始化帧（watchdog.initialized / connection.ack），最多等 2 帧
        ws.settimeout(10)
        for _ in range(2):
            try:
                ws.recv()
            except Exception:
                break

        envelope = {
            "request_id": request_id,
            "channel_id": "web",
            "session_id": session_id,
            "method": "chat.send",
            "is_stream": True,
            "params": {
                "query": _message(payload),
                "model_client_config": {
                    "client_provider": "OpenAI",
                    "api_base": model["api_base"],
                    "api_key": model["api_key"],
                    "model_name": model["model_name"],
                },
            },
        }
        model_config_json = _env("AGENTARTS_MODEL_CONFIG_JSON")
        if model_config_json:
            try:
                envelope["params"]["model_config"] = json.loads(model_config_json)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"AGENTARTS_MODEL_CONFIG_JSON 不是合法 JSON：{exc}") from exc
        elif _env("AGENTARTS_MODEL_REASONING").lower() == "disabled":
            envelope["params"]["model_config"] = {"reasoning": {"mode": "disabled"}}
        ws.send(json.dumps(envelope, ensure_ascii=False))

        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                ws.settimeout(min(30, max(1, int(deadline - time.time()))))
                raw = ws.recv()
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"AgentArts WebSocket 读取超时/失败：{_redact(str(exc))}") from exc
            if not raw:
                break
            if _handle_frame(str(raw), state):
                break
    finally:
        try:
            ws.close()
        except Exception:
            pass

    reply = "".join(state["text"]) or state["final"]
    contract = extract_contract(reply)
    if contract:
        contract["bridge"] = "agentarts-ws"
        contract["upstream_transport"] = "websocket"
        return contract

    if state["questions"]:
        return {
            "assistant_message": "AgentArts Agent 需要你补充信息后才能继续排程。",
            "clarifying_questions": state["questions"],
            "tasks": payload.get("tasks", []),
            "schedule_draft": [],
            "validation_result": {
                "status": "not_run",
                "reason": "AgentArts 通过 ask_user_question 请求补充信息",
                "errors": [],
                "warnings": [],
            },
            "need_confirmation": False,
            "bridge": "agentarts-ws",
            "upstream_transport": "websocket",
        }

    return {
        "assistant_message": reply or "模型未返回可解析内容",
        "clarifying_questions": [],
        "tasks": payload.get("tasks", []),
        "schedule_draft": [],
        "validation_result": {
            "status": "not_run",
            "reason": "AgentArts 返回的不是契约 v1 JSON，未写入计划",
            "errors": [],
            "warnings": [],
        },
        "need_confirmation": False,
        "bridge": "agentarts-ws",
        "upstream_transport": "websocket",
        "raw_excerpt": _redact(reply[:800]),
    }


def health() -> dict:
    return {
        "client": "agentarts_ws_client:call",
        "wsConfigured": bool(_env("AGENTARTS_WS_URL") or _env("AGENTARTS_HTTP_URL") or _env("AGENTARTS_RUNTIME_HOST")),
        "authMode": "iam",
        "modelKeyConfigured": bool(_env("AGENTARTS_MODEL_API_KEY")),
        "modelBase": _env("AGENTARTS_MODEL_BASE_URL", _DEFAULT_MODEL_BASE),
        "modelName": _env("AGENTARTS_MODEL_NAME", _DEFAULT_MODEL_NAME),
    }
