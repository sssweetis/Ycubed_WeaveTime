# -*- coding: utf-8 -*-
"""诊断：用 AK/SK 换 IAM token，再尝试 X-Auth-Token / Bearer 调用 Managed Agent。"""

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

from probe_openapi import _sign  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

GATEWAY = "https://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com"
RUNTIME = "managed-weavetime-planner-v0"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _post(url: str, payload: dict, headers: dict) -> tuple[int, dict, str]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8", errors="replace")


def _get_signed(url: str) -> tuple[int, str]:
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


def _domain_id(region: str) -> str:
    base = f"https://iam.{region}.myhuaweicloud.com"
    status, raw = _get_signed(base + "/v3.0/OS-CREDENTIAL/credentials")
    if status != 200:
        return ""
    user_id = (json.loads(raw).get("credentials") or [{}])[0].get("user_id")
    if not user_id:
        return ""
    status, raw = _get_signed(base + f"/v3.0/OS-USER/users/{user_id}")
    if status != 200:
        return ""
    return str((json.loads(raw).get("user") or {}).get("domain_id") or "")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default="")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)

    region = _env("AGENTARTS_REGION", "cn-southwest-2")
    ak = _env("AGENTARTS_AK")
    sk = _env("AGENTARTS_SK")
    domain_id = _env("AGENTARTS_DOMAIN_ID") or _domain_id(region)
    print("domain_id present =", bool(domain_id))
    if not ak or not sk or not domain_id:
        return 1

    body = {
        "auth": {
            "identity": {
                "methods": ["hw_ak_sk"],
                "hw_ak_sk": {
                    "access": {"key": ak},
                    "secret": {"key": sk},
                },
            },
            "scope": {"domain": {"id": domain_id}},
        }
    }
    status, headers, raw = _post(
        f"https://iam.{region}.myhuaweicloud.com/v3/auth/tokens",
        body,
        {"Content-Type": "application/json"},
    )
    token = headers.get("X-Subject-Token") or headers.get("x-subject-token") or ""
    print("token status =", status, "token present =", bool(token), "length =", len(token))
    if status not in (200, 201):
        print("token body =", raw[:800])
        return 1

    url = f"{GATEWAY}/runtimes/{RUNTIME}/invocations/v1/chat/completions"
    payload = {"query": "只回复 OK"}
    for name, extra in (
        ("X-Auth-Token", {"X-Auth-Token": token}),
        ("Bearer", {"Authorization": f"Bearer {token}"}),
    ):
        headers2 = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "x-hw-agentarts-session-id": "diag-iam-token",
            **extra,
        }
        try:
            status2, headers3, raw2 = _post(url, payload, headers2)
            print(f"--- {name} -> {status2} ---")
            print("headers =", {k: v for k, v in headers3.items() if k.lower().startswith("x-") or k.lower() == "content-type"})
            print("body =", (raw2[:1500].replace(token, "***") if token else raw2[:1500]))
        except Exception as exc:  # noqa: BLE001
            print(f"--- {name} failed: {type(exc).__name__}: {exc} ---")
    return 0


if __name__ == "__main__":
    sys.exit(main())
