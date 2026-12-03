# -*- coding: utf-8 -*-
"""诊断：用最小签名 Header 连接 AgentArts 运行时 WebSocket /ws。"""

from __future__ import annotations

import json
import os
import sys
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
    https_url = f"https://{GATEWAY}/runtimes/{RUNTIME}/ws"
    wss_url = f"wss://{GATEWAY}/runtimes/{RUNTIME}/ws"
    headers = {
        "x-hw-agentarts-session-id": str(uuid.uuid4()),
    }
    signer = Signer("V11-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest("GET", https_url, headers, "")
    signer.Sign(req)
    header_lines = [f"{k}: {v}" for k, v in req.headers.items() if k.lower() != "host"]
    print("signed headers =", [k for k in req.headers])
    try:
        ws = websocket.create_connection(wss_url, header=header_lines, timeout=30)
    except Exception as exc:  # noqa: BLE001
        print("ws connect failed:", type(exc).__name__, str(exc)[:500])
        return 1
    print("ws connected")
    for payload in (
        {"message": "只回复 OK"},
        {"type": "message", "content": "只回复 OK"},
        {"query": "只回复 OK"},
    ):
        try:
            ws.send(json.dumps(payload, ensure_ascii=False))
            print("sent", list(payload))
            ws.settimeout(20)
            for _ in range(5):
                msg = ws.recv()
                print("recv", str(msg)[:800])
                if not msg:
                    break
        except Exception as exc:  # noqa: BLE001
            print("ws recv failed:", type(exc).__name__, str(exc)[:300])
            break
    ws.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
