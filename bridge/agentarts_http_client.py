"""AgentArts Runtime Invocation HTTP 客户端（替换旧 WebSocket 桥）。

对外仍然是 ``call(payload, headers) -> contract-v1``，供 bridge/server.py 的 /plan 使用。

支持两种真实数据面：
- ``AGENTARTS_API_STYLE=runtime``（高代码运行时）：
  POST /runtimes/{runtime_name}/invocations，body ``{"input": "..."}``，响应 JSON/SSE。
- ``AGENTARTS_API_STYLE=managed_chat``（Managed Agents）：
  POST /runtimes/{runtime_name}/invocations/v1/chat/completions，
  body ``{"query": "..."}``，响应为 SSE（chat.delta / chat.final / chat.error）。

鉴权：
- API Key：``Authorization: Bearer <key>``（Managed Agents 默认入站方式）
- IAM：``V11-HMAC-SHA256`` + ``X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD``
- none：仅本地测试

不会只凭 HTTP 200 判定成功；没有契约 JSON 时返回 ``not_run``，不伪造计划。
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

# Managed Agent SSE 事件中与最终回复无关的事件
_IGNORED_CHAT_EVENTS = {
    "web.response",
    "keepalive",
    "chat.processing_status",
    "chat.reasoning",
    "chat.tool_call",
    "chat.tool_update",
    "chat.tool_result",
    "chat.usage_metadata",
    "chat.usage_summary",
    "context.usage",
    "chat.interrupt_result",
    "chat.invocation_paused",
}


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _redact(text: str) -> str:
    for name in ("AGENTARTS_API_KEY", "AGENTARTS_AK", "AGENTARTS_SK", "HW_AK", "HW_SK"):
        value = _env(name)
        if value:
            text = text.replace(value, "***")
    return text


def _style() -> str:
    return _env("AGENTARTS_API_STYLE", "runtime").lower()


def _endpoint() -> str:
    explicit = _env("AGENTARTS_HTTP_URL")
    if explicit:
        url = explicit.rstrip("/")
    else:
        host = _env("AGENTARTS_RUNTIME_HOST")
        name = _env("AGENTARTS_RUNTIME_NAME", "managed-weavetime-planner-v0")
        if not host:
            raise RuntimeError("缺少 AGENTARTS_HTTP_URL（或 AGENTARTS_RUNTIME_HOST + AGENTARTS_RUNTIME_NAME）")
        if "://" not in host:
            host = "https://" + host
        url = f"{host.rstrip('/')}/runtimes/{name}/invocations"

    if _style() == "managed_chat" and not url.endswith("/v1/chat/completions"):
        if url.endswith("/invocations"):
            url = url + "/v1/chat/completions"
        else:
            url = url + "/invocations/v1/chat/completions"
    return url


def _body_mode() -> str:
    explicit = _env("AGENTARTS_BODY_MODE")
    if explicit:
        return explicit.lower()
    return "query" if _style() == "managed_chat" else "input"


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
    mode = _body_mode()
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
        "User-Agent": "weavetime-bridge-http/1.1",
    }
    invoke_mode = _env("AGENTARTS_INVOKE_MODE")
    if invoke_mode:
        headers["X-Invoke-Mode"] = invoke_mode
    user_id = _env("AGENTARTS_USER_ID")
    if user_id:
        headers["X-HW-AgentGateway-User-Id"] = user_id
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
        if _env("AGENTARTS_UNSIGNED_PAYLOAD", "1") == "0":
            headers.pop("X-Sdk-Content-Sha256", None)
        security_token = _env("AGENTARTS_SECURITY_TOKEN")
        if security_token:
            headers["X-Security-Token"] = security_token
        try:
            from apig_sdk.signer import HttpRequest, Signer  # type: ignore
        except ImportError as exc:
            raise RuntimeError("IAM 模式需要 apig_sdk（仓库 private/ 或 pip 安装）") from exc
        signer = Signer(_env("AGENTARTS_SIGN_ALGORITHM", "V11-HMAC-SHA256"), region)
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


def _events(raw: str) -> list[tuple[str | None, str]]:
    """解析 SSE 为 (event, data) 列表；没有 event: 行时 event 为 None。"""
    events: list[tuple[str | None, str]] = []
    event_name: str | None = None
    data_lines: list[str] = []

    def flush() -> None:
        nonlocal event_name, data_lines
        if data_lines:
            events.append((event_name, "\n".join(data_lines)))
        event_name = None
        data_lines = []

    for line in raw.splitlines():
        if not line:
            flush()
            continue
        if line.startswith("event:"):
            event_name = line[len("event:"):].strip()
            continue
        if line.startswith("data:"):
            data_lines.append(line[len("data:"):].lstrip())
            continue
        if line.startswith("id:") or line.startswith(":"):
            continue
    flush()
    return events


def _questions_from_event(obj: dict) -> list[dict]:
    questions = []
    for item in obj.get("questions") or []:
        if not isinstance(item, dict):
            continue
        options = []
        for option in item.get("options") or []:
            if isinstance(option, dict):
                options.append({"label": option.get("label") or "", "description": option.get("description") or ""})
        questions.append(
            {
                "question": item.get("question") or "请补充信息",
                "header": item.get("header") or "",
                "multi_select": bool(item.get("multi_select")),
                "options": options,
            }
        )
    return questions


def _parse_sse(raw: str) -> tuple[str, list[dict]]:
    """返回 (最终文本, 反问问题列表)。兼容 Managed Agent 事件和普通 data: 帧。"""
    events = _events(raw)
    has_named_events = any(name for name, _ in events)
    if not has_named_events:
        texts: list[str] = []
        for _, data in events:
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
        return "\n".join(filter(None, texts)), []

    deltas: list[str] = []
    final_text = ""
    questions: list[dict] = []
    for name, data in events:
        if not data or data == "[DONE]":
            continue
        try:
            obj = json.loads(data)
        except json.JSONDecodeError:
            if name in (None, "message") and data.strip():
                deltas.append(data)
            continue
        if not isinstance(obj, dict):
            continue
        if name == "chat.error":
            raise RuntimeError(f"AgentArts 流式错误：{_redact(str(obj.get('error') or obj)[:800])}")
        if name == "chat.delta":
            if isinstance(obj.get("content"), str):
                deltas.append(obj["content"])
            continue
        if name == "chat.final":
            if isinstance(obj.get("content"), str) and obj["content"].strip():
                final_text = obj["content"]
            continue
        if name == "chat.ask_user_question":
            questions.extend(_questions_from_event(obj))
            continue
        if name in _IGNORED_CHAT_EVENTS:
            continue
        # 普通 SSE 帧（工作流/智能体）或未知事件：尽量取文本
        text = _text(obj)
        if text:
            deltas.append(text)
    return (final_text or "".join(deltas)), questions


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
    timeout = int(_env("AGENTARTS_HTTP_TIMEOUT", _env("AGENTARTS_TIMEOUT", "180")))
    style = _style()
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

    questions: list[dict] = []
    if "text/event-stream" in content_type.lower() or raw.lstrip().startswith("data:") or raw.lstrip().startswith("event:"):
        reply, questions = _parse_sse(raw)
        contract = extract_contract(reply)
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
        contract["upstream_style"] = style
        return contract

    # Managed Agent 反问：没有计划，返回澄清而不是伪造 proposal
    if questions:
        return {
            "assistant_message": "AgentArts Agent 需要你补充信息后才能继续排程。",
            "clarifying_questions": questions,
            "tasks": payload.get("tasks", []),
            "schedule_draft": [],
            "validation_result": {
                "status": "not_run",
                "reason": "AgentArts 通过 chat.ask_user_question 请求补充信息",
                "errors": [],
                "warnings": [],
            },
            "need_confirmation": False,
            "bridge": "agentarts-http",
            "upstream_status": status,
            "upstream_content_type": content_type,
            "upstream_style": style,
            "raw_excerpt": _redact(raw[:800]),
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
        "bridge": "agentarts-http",
        "upstream_status": status,
        "upstream_content_type": content_type,
        "upstream_style": style,
        "raw_excerpt": _redact(raw[:800]),
    }


def health() -> dict:
    return {
        "client": "agentarts_http_client:call",
        "endpointConfigured": bool(_env("AGENTARTS_HTTP_URL") or _env("AGENTARTS_RUNTIME_HOST")),
        "authMode": _env("AGENTARTS_AUTH_MODE", "api_key"),
        "apiStyle": _style(),
        "bodyMode": _body_mode(),
        "apiKeyConfigured": bool(_env("AGENTARTS_API_KEY")),
        "iamConfigured": bool((_env("AGENTARTS_AK") or _env("HW_AK")) and (_env("AGENTARTS_SK") or _env("HW_SK"))),
    }
