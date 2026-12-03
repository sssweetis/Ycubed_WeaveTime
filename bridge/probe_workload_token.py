# -*- coding: utf-8 -*-
"""诊断：尝试用工作负载访问令牌调用 Managed Agent（只读/短调用）。"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from probe_runtime import load_env_file  # noqa: E402


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _sign(method: str, url: str, body: bytes, headers: dict) -> dict:
    from apig_sdk.signer import HttpRequest, Signer

    signer = Signer("SDK-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest(method, url, h=headers, b=body.decode("utf-8"))
    signer.Sign(req)
    return req.headers


def _post(url: str, payload: dict, signed: bool) -> tuple[int, dict, str]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if signed:
        headers = _sign("POST", url, body, headers)
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default="")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)
    identity = _env("AGENTARTS_IDENTITY_ENDPOINT", "https://agent-identity.cn-southwest-2.myhuaweicloud.com")
    status, _, raw = _post(
        identity.rstrip("/") + "/v1/workload-access-token",
        {"workload_name": "agent-managed-weavetime-planner-v0"},
        signed=True,
    )
    print("token status =", status)
    print("token body =", raw[:1000])
    try:
        token = json.loads(raw).get("workload_access_token")
    except json.JSONDecodeError:
        token = None
    if not token:
        return 0
    print("token length =", len(token))

    url = (
        "https://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com"
        "/runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions"
    )
    body = json.dumps({"query": "只回复 OK"}, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {token}",
        "x-hw-agentarts-session-id": "diag-workload-token",
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            print("runtime status =", resp.status)
            print("runtime headers =", dict(resp.headers))
            print("runtime body =", resp.read().decode("utf-8", errors="replace")[:1500])
    except urllib.error.HTTPError as exc:
        print("runtime status =", exc.code)
        print("runtime headers =", dict(exc.headers))
        print("runtime body =", exc.read().decode("utf-8", errors="replace")[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
