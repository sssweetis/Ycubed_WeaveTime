# -*- coding: utf-8 -*-
"""验证 Runtime Invocation 的 ToolOutput 次数与排程返回。"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import websocket  # type: ignore  # noqa: E402
from apig_sdk.signer import HttpRequest, Signer  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

GATEWAY = "defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com"
RUNTIME = "managed-weavetime-planner-v0"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    import agentarts_ws_client as c

    model = c._model_config()
    query = "当前日期：2026-12-06（Asia/Shanghai）。\n用户请求：明天下午三点开会一小时。"
    https_url = f"https://{GATEWAY}/runtimes/{RUNTIME}/ws"
    wss_url = f"wss://{GATEWAY}/runtimes/{RUNTIME}/ws"
    session_id = str(uuid.uuid4())
    signer = Signer("V11-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest("GET", https_url, {"x-hw-agentarts-session-id": session_id}, "")
    signer.Sign(req)
    ws = websocket.create_connection(
        wss_url,
        header=[f"{k}: {v}" for k, v in req.headers.items() if k.lower() != "host"],
        timeout=60,
    )
    ws.settimeout(10)
    for _ in range(2):
        try:
            ws.recv()
        except Exception:
            break

    ws.send(
        json.dumps(
            {
                "request_id": str(uuid.uuid4()),
                "channel_id": "web",
                "session_id": session_id,
                "method": "chat.send",
                "is_stream": True,
                "params": {
                    "query": query,
                    "model_client_config": {
                        "client_provider": "OpenAI",
                        "api_base": model["api_base"],
                        "api_key": model["api_key"],
                        "model_name": model["model_name"],
                    },
                    "model_config": {"reasoning": {"mode": "disabled"}},
                },
            },
            ensure_ascii=False,
        )
    )

    counts = {"chat.tool_call": 0, "chat.tool_result": 0, "chat.tool_update": 0}
    tool_samples = []
    text_parts = []
    final_text = ""
    deadline = time.time() + 240
    while time.time() < deadline:
        try:
            ws.settimeout(30)
            raw = ws.recv()
        except Exception as exc:  # noqa: BLE001
            print("stopped:", type(exc).__name__, str(exc)[:200])
            break
        if not raw:
            break
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        body = obj.get("body") or {}
        delta = body.get("delta") if isinstance(body, dict) else None
        event_type = body.get("event_type") if isinstance(body, dict) else None
        inner = delta.get("event_type") if isinstance(delta, dict) else None
        if event_type == "chat.delta" and isinstance(delta, str):
            text_parts.append(delta)
        elif isinstance(delta, dict):
            iet = inner
            if iet in counts:
                counts[iet] += 1
                tool_samples.append({k: delta.get(k) for k in ("name", "tool_name", "status", "result", "display_name") if k in delta})
            elif iet == "chat.delta" and isinstance(delta.get("content"), str):
                text_parts.append(delta["content"])
            elif iet == "chat.final" and isinstance(delta.get("content"), str) and delta["content"].strip():
                final_text = delta["content"]
            elif iet == "chat.error":
                print("chat.error:", str(delta.get("error"))[:500])
        if obj.get("is_final") or obj.get("status") in ("failed", "succeeded"):
            print("FINAL:", obj.get("status"), obj.get("response_kind"))
            break
    ws.close()
    text = "".join(text_parts) or final_text
    print("TOOL_COUNTS:", json.dumps(counts, ensure_ascii=False))
    print("TOOL_SAMPLES:", json.dumps(tool_samples[:5], ensure_ascii=False)[:1500])
    print("TEXT_LENGTH:", len(text))
    print("TEXT:", text[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
