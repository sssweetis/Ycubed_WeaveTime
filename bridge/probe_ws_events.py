# -*- coding: utf-8 -*-
"""诊断：聚合 WS 事件类型，定位排程请求卡在哪一步。"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from collections import Counter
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
                    "query": "当前日期：2026-12-03（Asia/Shanghai）。\n用户请求：周五前交实验报告，预计4小时。",
                    "model_client_config": {
                        "client_provider": "OpenAI",
                        "api_base": model["api_base"],
                        "api_key": model["api_key"],
                        "model_name": model["model_name"],
                    },
                },
            },
            ensure_ascii=False,
        )
    )

    counts: Counter[str] = Counter()
    samples: dict[str, str] = {}
    text: list[str] = []
    deadline = time.time() + 300
    while time.time() < deadline:
        try:
            ws.settimeout(30)
            raw = ws.recv()
        except Exception as exc:  # noqa: BLE001
            print("stop:", type(exc).__name__, str(exc)[:200])
            break
        if not raw:
            break
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            counts["non_json"] += 1
            continue
        body = obj.get("body") or {}
        delta = body.get("delta") if isinstance(body, dict) else None
        inner = delta.get("event_type") if isinstance(delta, dict) else None
        key = f"{body.get('event_type') if isinstance(body, dict) else '?'}/{body.get('delta_kind') if isinstance(body, dict) else '?'}/{inner}"
        counts[key] += 1
        if key not in samples:
            samples[key] = json.dumps(body, ensure_ascii=False)[:500]
        if isinstance(delta, str) and body.get("event_type") == "chat.delta":
            text.append(delta)
        elif isinstance(delta, dict) and delta.get("event_type") == "chat.delta":
            text.append(str(delta.get("content") or ""))
        if obj.get("is_final") or obj.get("status") in ("failed", "succeeded"):
            print("FINAL status=", obj.get("status"), "kind=", obj.get("response_kind"))
            break
    print("COUNTS:")
    for key, count in counts.most_common(30):
        print(count, key)
    print("SAMPLES:")
    for key, sample in list(samples.items())[:15]:
        print(key, "=>", sample)
    print("TEXT LENGTH", len("".join(text)))
    print("TEXT", "".join(text)[:1500])
    ws.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
