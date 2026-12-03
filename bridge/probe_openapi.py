# -*- coding: utf-8 -*-
"""一次性诊断：用 AK/SK 调 AgentArts OpenAPI 查询运行时详情。

目的：区分「IAM 签名/密钥无效」与「运行时入站不是 IAM」，并尝试取回运行时 ID/网关。
不打印 AK/SK/Authorization，只打印状态码和响应体摘要。

用法：
    cd bridge
    python probe_openapi.py --env-file D:\\huawei-ict\\agentarts.local.env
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
    # 标准云服务 OpenAPI 使用 SDK-HMAC-SHA256（Access=AK）；V11 只用于 APIG 实例网关
    algorithm = _env("AGENTARTS_SIGN_ALGORITHM", "SDK-HMAC-SHA256")
    signer = Signer(algorithm, region)
    signer.Key = ak
    signer.Secret = sk
    req = HttpRequest(method, url, h=headers, b=body.decode("utf-8"))
    signer.Sign(req)
    return req.headers


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", default="")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)

    endpoint = _env("AGENTARTS_OPENAPI_ENDPOINT", "https://agentarts.cn-southwest-2.myhuaweicloud.com")
    name = _env("AGENTARTS_RUNTIME_NAME", "managed-weavetime-planner-v0")
    url = f"{endpoint}/v1/core/runtimes?name={name}&match_type=EXACT&limit=10"
    headers = {"Accept": "application/json", "User-Agent": "weavetime-diag/1.0"}
    if _env("AGENTARTS_SECURITY_TOKEN"):
        headers["X-Security-Token"] = _env("AGENTARTS_SECURITY_TOKEN")

    signed = _sign("GET", url, b"", headers)
    req = urllib.request.Request(url, headers=signed, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        status = exc.code
    except Exception as exc:  # noqa: BLE001
        print("OpenAPI 不可达：", type(exc).__name__, str(exc)[:300])
        return 1

    print("OpenAPI status =", status)
    print("OpenAPI body =", raw[:1500])
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return 0
    items = obj.get("items") or []
    if items:
        first = items[0]
        safe = {k: first.get(k) for k in ("id", "name", "latest_version", "status", "agent_gateway_id")}
        print("runtime =", json.dumps(safe, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
