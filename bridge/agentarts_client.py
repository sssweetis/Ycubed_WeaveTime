"""真实 AgentArts 客户端适配器：用子进程调用队长的 managed_agents_client.py。

背景：AgentArts 运行时是 WebSocket + IAM（AK/SK + V11 签名），客户端脚本已由队长实现，
调用方式固定为：

    python managed_agents_client.py --url <ws://...> --auth-type iam \
        --ak <AK> --sk <SK> --session-id <sid> --message <text>

本模块不复制签名逻辑，只做三件事：
1. 把契约 v1 的 payload 变成一条给模型的指令；
2. 调客户端、拿输出；
3. 把输出整理回契约 v1（解析失败时如实标记 not_run，不编造计划）。

AK/SK 只从环境变量读取，不写入日志、不拼进错误信息。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
REQUIRED_KEYS = ("assistant_message", "tasks", "schedule_draft", "validation_result", "need_confirmation")
DEFAULT_PROMPT_PREFIX = (
    "你是织时 WeaveTime 的规划助手。请严格只输出一个 JSON 对象（不要 markdown 代码块、不要解释），"
    "字段为 assistant_message / clarifying_questions / tasks / schedule_draft / "
    "validation_result / need_confirmation。下面是本次请求的结构化数据：\n"
)


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _client_path() -> Path:
    raw = _env("AGENTARTS_CLIENT_PATH")
    if not raw:
        raise RuntimeError("缺少 AGENTARTS_CLIENT_PATH（managed_agents_client.py 的绝对路径）")
    path = Path(raw).expanduser()
    if not path.exists():
        raise RuntimeError(f"找不到客户端脚本：{path}")
    return path


def _session_id(payload: dict) -> str:
    prefix = _env("AGENTARTS_SESSION_PREFIX", "bridge")
    week = str(payload.get("week_start", "week"))
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{week}-{digest}"


def _message(payload: dict) -> str:
    """Prefer direct natural language and include the real current date."""
    direct = payload.get("message")
    if isinstance(direct, str) and direct.strip():
        today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
        return (
            f"当前日期是 {today}（Asia/Shanghai）。请直接处理用户的自然语言请求，"
            "需要时调用已部署的排程工具，并严格按系统提示词返回契约 JSON。\n"
            f"用户请求：{direct.strip()}"
        )
    return DEFAULT_PROMPT_PREFIX + json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _redact(text: str) -> str:
    """错误信息里不能出现任何密钥；宁可多替换。"""
    for name in (
        "AGENTARTS_AK",
        "AGENTARTS_SK",
        "HW_AK",
        "HW_SK",
        "WEAVETIME_TOOL_TOKEN",
        "PLAN_UPSTREAM_AUTH",
    ):
        secret = _env(name)
        if secret:
            text = text.replace(secret, "***")
    return text


def call(payload: dict, headers: dict | None = None) -> dict:
    """bridge.server 调用的入口：payload 是契约 v1 请求，返回契约 v1 响应。"""
    client = _client_path()
    url = _env("AGENTARTS_WS_URL")
    if not url:
        raise RuntimeError("缺少 AGENTARTS_WS_URL（运行时 WebSocket 地址）")
    ak = _env("AGENTARTS_AK") or _env("HW_AK")
    sk = _env("AGENTARTS_SK") or _env("HW_SK")
    if not ak or not sk:
        raise RuntimeError("缺少 AGENTARTS_AK / AGENTARTS_SK（或 HW_AK / HW_SK）")

    timeout = int(_env("AGENTARTS_TIMEOUT", "60"))
    python = _env("AGENTARTS_PYTHON", sys.executable)
    command = [
        python,
        str(client),
        "--url",
        url,
        "--auth-type",
        "iam",
        "--ak",
        ak,
        "--sk",
        sk,
        "--session-id",
        _session_id(payload),
        "--message",
        _message(payload),
    ]

    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            cwd=str(client.parent),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"AgentArts 客户端超时（>{timeout}s）") from exc

    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    if completed.returncode != 0:
        tail = _redact(output.strip()[-800:])
        raise RuntimeError(f"AgentArts 客户端退出码 {completed.returncode}：{tail}")

    parsed = extract_contract(output)
    if parsed is not None:
        parsed["bridge"] = "agentarts-cli"
        return parsed

    reply = extract_reply(output)
    return {
        "assistant_message": reply or "模型未返回可解析内容",
        "clarifying_questions": [],
        "tasks": payload.get("tasks", []),
        "schedule_draft": [],
        "validation_result": {
            "status": "not_run",
            "reason": "模型输出不是契约 v1 JSON，未写入计划",
            "errors": [],
            "warnings": [],
        },
        "need_confirmation": False,
        "bridge": "agentarts-cli",
        "raw_excerpt": _redact(output.strip()[-800:]),
    }


# ---------------------------------------------------------------- 输出解析


def extract_contract(text: str) -> dict | None:
    """从客户端输出里找最后一个符合契约 v1 的 JSON 对象。"""
    cleaned = re.sub(r"```(?:json)?", "", text)
    decoder = json.JSONDecoder()
    best: dict | None = None
    for match in re.finditer(r"\{", cleaned):
        try:
            obj, _ = decoder.raw_decode(cleaned[match.start() :])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and all(key in obj for key in REQUIRED_KEYS):
            best = obj
    return best


def extract_reply(text: str) -> str:
    """取最后一行 `回复: ...` 的内容（客户端的固定输出格式）。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("回复:"):
            return line[len("回复:") :].strip()
    return ""


def health() -> dict:
    """给 bridge /healthz 用：只报告配置是否齐全，不暴露密钥。"""
    return {
        "client": "agentarts_client:call",
        "clientPathConfigured": bool(_env("AGENTARTS_CLIENT_PATH")),
        "wsUrlConfigured": bool(_env("AGENTARTS_WS_URL")),
        "credentialsConfigured": bool((_env("AGENTARTS_AK") or _env("HW_AK")) and (_env("AGENTARTS_SK") or _env("HW_SK"))),
    }
