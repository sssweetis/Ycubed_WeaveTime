"""AgentArts Runtime Invocation HTTP 客户端（替换旧 WebSocket 桥）。

对外仍然是 ``call(payload, headers) -> contract-v1``，供 bridge/server.py 的 /plan 使用。

关键点：
- 运行时接口：POST /runtimes/{runtime_name}/invocations
- 鉴权：API Key（Bearer）或 IAM（V11-HMAC-SHA256 / UNSIGNED-PAYLOAD）
- 请求体模式可配置：input / query / inputs_query / message（默认 input）
- 响应同时支持普通 JSON 和 SSE；不会只凭 HTTP 200 判定成功
- 未配置凭据时明确报错，不伪造调用结果
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

# 允许从仓库根目录的 apig_sdk 导入签名器（apig_sdk 不提交仓库）
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REQUIRED_KEYS = ("assistant_message", "tasks", "schedule_draft", "validation_result", "need_confirmation")
DEFAULT_INSTRUCTION = (
    "你是织时 WeaveTime 的规划助手。请严格只输出一个 JSON 对象（不要 markdown 代码块、不要解释）。"
    "字段：assistant_message / clarifying_questions / tasks / schedule_draft / "
    "validation_result / need_confirmation。\n"
)


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _redact(text: str) -> str:
    for name in ("AGENTARTS_API_KEY", "AGENTARTS_AK", "AGENTARTS_SK", "HW_AK", "HW_SK"):
        value = _env(name)
        if value:
            text = text.replace(value, "***")
    return text


def _endpoint() -> str:
    explicit = _env("AGENTARTS_HTTP_URL")
    if explicit:
        return explicit
    host = _env("AGENTARTS_RUNTIME_HOST")
    name = _env("AGENTARTS_RUNTIME_NAME", "managed-weavetime-planner-v0")
    if not host:
        raise RuntimeError("缺少 AGENTARTS_HTTP_URL（或 AGENTARTS_RUNTIME_HOST + AGENTARTS_RUNTIME_NAME）")
    if "://" not in host:
        host = "https://" + host
    return f"{host.rstrip('/')}/runtimes/{name}/invocations"


def _session_id(payload: dict) -> str:
    explicit = payload.get("session_id") or _env("AGENTARTS_SESSION_ID")
    raw = str(explicit or f"bridge-{_env('AGENTARTS_SESSION_PREFIX', 'weavetime')}-{_hash(payload)}")
    safe = re.sub(r"[^A-Za-z0-9_-]", "-", raw)[:64]
    return safe or "weavetime-session"


def _hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def _message(payload: dict) -> str:
    direct = payload.get("message")
    if isinstance(direct, str) and direct.strip():
        today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
        return f"当前日期：{today}（Asia/Shanghai）。\n用户请求：{direct.strip()}"
    return DEFAULT_INSTRUCTION + json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _body(text: str) -> dict:
    mode = _env("AGENTARTS_BODY_MODE", "input").lower()
    if mode == "input":
        return {"input": text}
    if mode == "query":
        return {"query": text}
    if mode == "inputs_query":
        return {"inputs": {"query": text}}
    if mode == "message":
        return {"message": text}
    if mode == "inputs_input":
        return {"inputs": {"input": text}}
    raise RuntimeError(f"未知 AGENTARTS_BODY_MODE：{mode}（input/query/inputs_query/message/inputs_input）")


def _headers(session_id: str, body: bytes) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "x-hw-agentarts-session-id": session_id,
        "X-Request-Id": _env("AGENTARTS_REQUEST_ID", f"req-{_hash({'s': session_id})}"),
        "User-Agent": "weavetime-bridge-http/1.0",
    }
    invoke_mode = _env("AGENTARTS_INVOKE_MODE")
    if invoke_mode:
        headers["X-Invoke-Mode"] = invoke_mode
    auth_mode = _env("AGENTARTS_AUTH_MODE", "api_key").lower()
    if auth_mode == "api_key":
        key = _env("AGENTARTS_API_KEY")
        if not key:
            raise RuntimeError("缺少 AGENTARTS_API_KEY（API Key 模式）")
        headers["Authorization"] = f"Bearer {key}"
        return headers
    if auth_mode == "iam":
        ak = _env("AGENTARTS_AK") or _env("HW_AK")
        sk = _env("AGENTARTS_SK") or _env("HW_SK")
        region = _env("AGENTARTS_REGION", "cn-southwest-2")
        if not ak or not sk:
            raise RuntimeError("缺少 AGENTARTS_AK / AGENTARTS_SK（IAM 模式）")
        headers["X-Sdk-Content-Sha256"] = "UNSIGNED-PAYLOAD"
        security_token = _env("AGENTARTS_SECURITY_TOKEN")
        if security_token:
            headers["X-Security-Token"] = security_token
        try:
            from apig_sdk.signer import HttpRequest, Signer  # type: ignore
        except ImportError as exc:
            raise RuntimeError("IAM 模式需要 apig_sdk（仓库 private/ 或 pip 安装）") from exc
        signer = Signer("V11-HMAC-SHA256", region)
        signer.Key = ak
        signer.Secret = sk
        req = HttpRequest("POST", _endpoint(), h=headers, b=body.decode("utf-8"))
        signer.Sign(req)
        return req.headers
    if auth_mode == "none":
        return headers
    raise RuntimeError(f"未知 AGENTARTS_AUTH_MODE：{auth_mode}（api_key/iam/none）")


def _request(body: bytes, headers: dict, timeout: int) -> tuple[int, str, str]:
    req = urllib.request.Request(_endpoint(), data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type", ""), exc.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"AgentArts HTTP 调用不可达：{_redact(str(exc))}") from exc


def _contract(value: Any) -> dict | None:
    if isinstance(value, dict):
        if all(key in value for key in REQUIRED_KEYS):
            return value
        for key in ("output", "result", "response", "data", "answer"):
            found = _contract(value.get(key))
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _contract(item)
            if found:
                return found
    elif isinstance(value, str):
        return extract_contract(value)
    return None


def _text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("output", "answer", "text", "content", "message", "result", "response"):
            if key in value:
                found = _text(value[key])
                if found:
                    return found
        return ""
    if isinstance(value, list):
        return "\n".join(filter(None, (_text(item) for item in value)))
    return ""


def _parse_sse(raw: str) -> list[str]:
    texts: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            obj = json.loads(data)
        except json.JSONDecodeError:
            texts.append(data)
            continue
        if isinstance(obj, dict) and obj.get("type") in ("error", "failed"):
            raise RuntimeError(f"AgentArts 流式错误：{_redact(json.dumps(obj, ensure_ascii=False)[:500])}")
        texts.append(_text(obj))
    return texts


def extract_contract(text: str) -> dict | None:
    cleaned = re.sub(r"```(?:json)?", "", text or "")
    decoder = json.JSONDecoder()
    best = None
    for match in re.finditer(r"\{", cleaned):
        try:
            obj, _ = decoder.raw_decode(cleaned[match.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and all(key in obj for key in REQUIRED_KEYS):
            best = obj
    return best


def call(payload: dict, headers: dict | None = None) -> dict:
    timeout = int(_env("AGENTARTS_HTTP_TIMEOUT", _env("AGENTARTS_TIMEOUT", "60")))
    text = _message(payload)
    body = json.dumps(_body(text), ensure_ascii=False).encode("utf-8")
    req_headers = _headers(_session_id(payload), body)
    status, content_type, raw = _request(body, req_headers, timeout)

    if status < 200 or status >= 300:
        raise RuntimeError(
            f"AgentArts HTTP {status}（{content_type or '无 Content-Type'}）：{_redact(raw[:800])}"
        )
    if not raw.strip():
        raise RuntimeError("AgentArts 返回空响应体（HTTP 2xx 不代表成功）")

    # SSE 可能有多帧，先拼接文本；普通 JSON 直接解析
    sse_texts = _parse_sse(raw) if "text/event-stream" in content_type.lower() or raw.lstrip().startswith("data:") else []
    if sse_texts:
        joined = "\n".join(filter(None, sse_texts))
        contract = extract_contract(joined)
        reply = joined
    else:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"AgentArts 响应不是合法 JSON：{_redact(raw[:500])}") from exc
        contract = _contract(obj)
        reply = _text(obj) or json.dumps(obj, ensure_ascii=False)

    if contract:
        contract["bridge"] = "agentarts-http"
        contract["upstream_status"] = status
        contract["upstream_content_type"] = content_type
        return contract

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
        "bridge": "agentarts-http",
        "upstream_status": status,
        "upstream_content_type": content_type,
        "raw_excerpt": _redact(raw[:800]),
    }


def health() -> dict:
    return {
        "client": "agentarts_http_client:call",
        "endpointConfigured": bool(_env("AGENTARTS_HTTP_URL") or _env("AGENTARTS_RUNTIME_HOST")),
        "authMode": _env("AGENTARTS_AUTH_MODE", "api_key"),
        "bodyMode": _env("AGENTARTS_BODY_MODE", "input"),
        "apiKeyConfigured": bool(_env("AGENTARTS_API_KEY")),
        "iamConfigured": bool((_env("AGENTARTS_AK") or _env("HW_AK")) and (_env("AGENTARTS_SK") or _env("HW_SK"))),
    }
