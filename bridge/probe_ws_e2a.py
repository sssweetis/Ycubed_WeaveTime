# -*- coding: utf-8 -*-
"""诊断：通过 WS 发送带 model_client_config 的 E2A chat.send。"""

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
from probe_openapi import _env, _sign  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

GATEWAY = "defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com"
RUNTIME = "managed-weavetime-planner-v0"
RUNTIME_ID = "203f13e3-74b5-4dd2-a0a0-eb48df25551a"


def _get(url: str) -> tuple[int, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    signed = _sign("GET", url, b"", headers)
    req = __import__("urllib.request").request.Request(url, headers=signed, method="GET")
    try:
        with __import__("urllib.request").request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)


def _api_key() -> str:
    endpoint = _env("AGENTARTS_OPENAPI_ENDPOINT", "https://agentarts.cn-southwest-2.myhuaweicloud.com")
    status, raw = _get(f"{endpoint}/v1/core/runtimes/{RUNTIME_ID}")
    if status != 200:
        return ""
    detail = json.loads(raw)
    for item in (detail.get("version_detail") or {}).get("environment_variables") or []:
        if isinstance(item, dict) and item.get("key") == "API_KEY":
            return str(item.get("value") or "")
    return ""


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    key = _api_key()
    print("API_KEY present =", bool(key), "length =", len(key))
    if not key:
        return 1

    https_url = f"https://{GATEWAY}/runtimes/{RUNTIME}/ws"
    wss_url = f"wss://{GATEWAY}/runtimes/{RUNTIME}/ws"
    session_id = str(uuid.uuid4())
    headers = {"x-hw-agentarts-session-id": session_id}
    signer = Signer("V11-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest("GET", https_url, headers, "")
    signer.Sign(req)
    header_lines = [f"{k}: {v}" for k, v in req.headers.items() if k.lower() != "host"]
    ws = websocket.create_connection(wss_url, header=header_lines, timeout=60)
    print("ws connected")
    # 先读初始化事件
    ws.settimeout(15)
    for _ in range(2):
        try:
            print("init", str(ws.recv())[:400])
        except Exception:
            break

    request_id = str(uuid.uuid4())
    envelope = {
        "request_id": request_id,
        "channel_id": "web",
        "session_id": session_id,
        "method": "chat.send",
        "is_stream": True,
        "params": {
            "query": "只回复 OK",
            "model_client_config": {
                "client_provider": "OpenAI",
                "api_base": "https://api.modelarts-maas.com/openai/v1",
                "api_key": key,
                "model_name": "GLM-5.3",
            },
        },
    }
    ws.send(json.dumps(envelope, ensure_ascii=False))
    print("sent chat.send")
    deadline = time.time() + 120
    final_text = []
    while time.time() < deadline:
        try:
            ws.settimeout(20)
            raw = ws.recv()
        except Exception as exc:  # noqa: BLE001
            print("recv stop:", type(exc).__name__, str(exc)[:200])
            break
        if not raw:
            print("empty frame")
            break
        text = str(raw).replace(key, "***")
        print("recv", text[:1200])
        try:
            obj = json.loads(raw)
            body = obj.get("body") or {}
            if isinstance(body, dict):
                content = body.get("content") or body.get("text")
                if isinstance(content, str):
                    final_text.append(content)
            if obj.get("is_final") or obj.get("status") in ("failed", "completed"):
                break
        except json.JSONDecodeError:
            pass
    print("collected length =", len("".join(final_text)))
    ws.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
