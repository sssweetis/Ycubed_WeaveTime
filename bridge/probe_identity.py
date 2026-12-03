# -*- coding: utf-8 -*-
"""诊断：用 AK/SK 查询 AgentIdentity 的工作负载身份/API Key 提供者。

只读，不创建/修改任何资源；不打印 AK/SK 或完整 API Key。
"""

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

    ak = _env("AGENTARTS_AK")
    sk = _env("AGENTARTS_SK")
    region = _env("AGENTARTS_REGION", "cn-southwest-2")
    signer = Signer("SDK-HMAC-SHA256", region)
    signer.Key = ak
    signer.Secret = sk
    req = HttpRequest(method, url, h=headers, b=body.decode("utf-8"))
    signer.Sign(req)
    return req.headers


def _call(url: str) -> tuple[int, str]:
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
    except Exception as exc:  # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default="")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)

    endpoint = _env("AGENTARTS_IDENTITY_ENDPOINT", "https://agent-identity.cn-southwest-2.myhuaweicloud.com")
    for path in (
        "/v1/workload-identities?limit=100",
        "/v1/workload-identities/agent-managed-weavetime-planner-v0",
        "/v1/api-key-credential-providers?limit=100",
    ):
        url = endpoint.rstrip("/") + path
        status, raw = _call(url)
        print(f"--- {path} -> {status} ---")
        print(raw[:3000])
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
