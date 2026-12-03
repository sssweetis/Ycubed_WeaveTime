# -*- coding: utf-8 -*-
"""诊断：探测 claw-agent 运行时的 HTTP 入口（最小 Header + V11 签名）。"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apig_sdk.signer import HttpRequest, Signer  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

BASE = "https://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-weavetime-planner-v0"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _request(path: str, body_obj: dict | None, method: str = "POST") -> None:
    url = BASE + path
    body = json.dumps(body_obj, ensure_ascii=False) if body_obj is not None else ""
    headers = {
        "Content-Type": "application/json",
        "X-Sdk-Content-Sha256": "UNSIGNED-PAYLOAD",
        "x-hw-agentarts-session-id": str(uuid.uuid4()),
    }
    signer = Signer("V11-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest(method, url, headers, body)
    signer.Sign(req)
    http_req = urllib.request.Request(
        url,
        data=body.encode("utf-8") if method == "POST" else None,
        headers=req.headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(http_req, timeout=120) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            print(f"{method} {path} body={list(body_obj) if body_obj else '-'} -> {resp.status} {resp.headers.get('Content-Type')} {raw[:300]!r}")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        print(f"{method} {path} body={list(body_obj) if body_obj else '-'} -> {exc.code} {exc.headers.get('Content-Type')} {raw[:300]!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"{method} {path} -> failed {type(exc).__name__}: {exc}")


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    _request("/invocations", {"input": "只回复 OK"})
    _request("/invocations", {"query": "只回复 OK"})
    _request("/invocations", {"message": "只回复 OK"})
    _request("/invocations", {"prompt": "只回复 OK"})
    _request("/invocations", {"entrypoint": "chat", "input": "只回复 OK"})
    for path in (
        "/invocations/chat",
        "/invocations/agent",
        "/invocations/run",
        "/invocations/invoke",
        "/invocations/default",
        "/invocations/entrypoint",
        "/invocations/chat/completions",
        "/invocations/api/v1/chat/completions",
    ):
        _request(path, {"input": "只回复 OK"})
    _request("/invocations/ping", None, "GET")
    _request("/invocations/health", None, "GET")
    return 0


if __name__ == "__main__":
    sys.exit(main())
