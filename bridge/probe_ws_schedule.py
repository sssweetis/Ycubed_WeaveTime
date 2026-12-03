# -*- coding: utf-8 -*-
"""诊断：WS 发送真实排程请求，打印事件类型和文本增量。"""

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


def _model() -> dict:
    import agentarts_ws_client as c
    return c._model_config()


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    model = _model()
    https_url = f"https://{GATEWAY}/runtimes/{RUNTIME}/ws"
    wss_url = f"wss://{GATEWAY}/runtimes/{RUNTIME}/ws"
    session_id = str(uuid.uuid4())
    signer = Signer("V11-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest("GET", https_url, {"x-hw-agentarts-session-id": session_id}, "")
    signer.Sign(req)
    header_lines = [f"{k}: {v}" for k, v in req.headers.items() if k.lower() != "host"]
    ws = websocket.create_connection(wss_url, header=header_lines, timeout=60)
    ws.settimeout(10)
    for _ in range(2):
        try:
            ws.recv()
        except Exception:
            break

    envelope = {
        "request_id": str(uuid.uuid4()),
        "channel_id": "web",
        "session_id": session_id,
        "method": "chat.send",
        "is_stream": True,
        "params": {
            "query": "当前日期：2026-12-03（Asia/Shanghai）。\n用户请求：周五前交实验报告，预计4小时。",
            "model_client_config": {
                "client_provider": "OpenAI",
                "api_base": model["api_base"],
                "api_key": model["api_key"],
                "model_name": model["model_name"],
            },
            "model_config": {"reasoning": {"mode": "disabled"}},
        },
    }
    ws.send(json.dumps(envelope, ensure_ascii=False))
    deadline = time.time() + 180
    text_parts = []
    while time.time() < deadline:
        try:
            ws.settimeout(30)
            raw = ws.recv()
        except Exception as exc:  # noqa: BLE001
            print("recv stop:", type(exc).__name__, str(exc)[:200])
            break
        if not raw:
            break
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            print("non-json", str(raw)[:200])
            continue
        body = obj.get("body") or {}
        status = obj.get("status")
        is_final = obj.get("is_final")
        if isinstance(body, dict):
            et = body.get("event_type")
            dk = body.get("delta_kind")
            delta = body.get("delta")
            if dk == "text":
                s = str(delta)
                text_parts.append(s)
                print(f"[text] {s[:200]!r}")
            elif isinstance(delta, dict):
                iet = delta.get("event_type")
                if iet == "chat.delta":
                    s = str(delta.get("content") or "")
                    text_parts.append(s)
                    print(f"[chat.delta] {s[:200]!r}")
                elif iet == "chat.error":
                    print("[chat.error]", str(delta.get("error"))[:500])
                elif iet in ("chat.tool_call", "chat.tool_update", "chat.tool_result"):
                    print(f"[{iet}]", json.dumps(delta, ensure_ascii=False)[:300])
                elif iet == "chat.final":
                    print("[chat.final]", repr(delta.get("content"))[:300])
                elif iet in ("chat.reasoning",):
                    pass
                else:
                    print(f"[{iet}]", json.dumps(delta, ensure_ascii=False)[:200])
            else:
                print(f"[{et}/{dk}]", str(delta)[:200])
        print("  status=", status, "is_final=", is_final, "kind=", obj.get("response_kind"))
        if is_final or status in ("succeeded", "failed"):
            break
    print("TEXT:", "".join(text_parts)[:3000])
    ws.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
