# -*- coding: utf-8 -*-
"""诊断：从运行时版本环境变量取 API_KEY，尝试作为 Bearer 调用 Managed Agent。

只打印状态/响应摘要；不打印 AK/SK/API Key。
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from probe_openapi import _env, _sign  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

RUNTIME_ID = "203f13e3-74b5-4dd2-a0a0-eb48df25551a"
GATEWAY = "https://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com"


def _get(url: str) -> tuple[int, str]:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    token = _env("AGENTARTS_SECURITY_TOKEN")
    if token:
        headers["X-Security-Token"] = token
    signed = _sign("GET", url, b"", headers)
    req = urllib.request.Request(url, headers=signed, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def _redact(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    endpoint = _env("AGENTARTS_OPENAPI_ENDPOINT", "https://agentarts.cn-southwest-2.myhuaweicloud.com")
    status, raw = _get(f"{endpoint.rstrip('/')}/v1/core/runtimes/{RUNTIME_ID}")
    print("runtime detail status =", status)
    if status != 200:
        print(raw[:1000])
        return 1
    detail = json.loads(raw)
    envs = (detail.get("version_detail") or {}).get("environment_variables") or []
    api_key = ""
    for item in envs:
        if isinstance(item, dict) and item.get("key") == "API_KEY":
            api_key = str(item.get("value") or "")
            break
    print("API_KEY present =", bool(api_key), "length =", len(api_key))
    if not api_key:
        return 1

    url = f"{GATEWAY}/runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions"
    payload = json.dumps({"query": "只回复 OK"}, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {api_key}",
        "x-hw-agentarts-session-id": "diag-envkey",
    }
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            print("runtime status =", resp.status)
            print("runtime content-type =", resp.headers.get("Content-Type"))
            print("runtime headers =", dict(resp.headers))
            print("runtime body =", _redact(resp.read().decode("utf-8", errors="replace")[:2500], api_key))
    except urllib.error.HTTPError as exc:
        print("runtime status =", exc.code)
        print("runtime headers =", dict(exc.headers))
        print("runtime body =", _redact(exc.read().decode("utf-8", errors="replace")[:2500], api_key))
    return 0


if __name__ == "__main__":
    sys.exit(main())
