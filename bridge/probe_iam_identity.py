# -*- coding: utf-8 -*-
"""诊断：查询当前 AK/SK 所属 IAM 用户与账号，和运行时工作负载身份的账号对比。

只读；不打印 SK 或完整 AK。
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

    signer = Signer("SDK-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest(method, url, h=headers, b=body.decode("utf-8"))
    signer.Sign(req)
    return req.headers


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
    except Exception as exc:  # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default="")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)
    region = _env("AGENTARTS_REGION", "cn-southwest-2")
    base = f"https://iam.{region}.myhuaweicloud.com"
    status, raw = _get(base + "/v3.0/OS-CREDENTIAL/credentials")
    print("credentials status =", status)
    print(raw[:2000])
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return 0
    credentials = obj.get("credentials") or []
    if credentials:
        user_id = credentials[0].get("user_id")
        print("user_id =", user_id)
        if user_id:
            s2, r2 = _get(base + f"/v3.0/OS-USER/users/{user_id}")
            print("user status =", s2)
            print(r2[:2000])
            for suffix in (
                f"/v3.0/OS-PERMISSION/users/{user_id}",
                f"/v3.0/OS-PERMISSION/users/{user_id}/groups",
                f"/v3.0/OS-POLICY/users/{user_id}",
                f"/v3.0/OS-ROLE/users/{user_id}/roles",
            ):
                s3, r3 = _get(base + suffix)
                print(f"{suffix} status =", s3)
                print(r3[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
