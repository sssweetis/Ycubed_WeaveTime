# -*- coding: utf-8 -*-
"""只读诊断：查询 AgentArts 运行时/环境/智能体详情。"""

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

from probe_openapi import _env, _sign  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402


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
    parser.add_argument("--runtime-id", default="203f13e3-74b5-4dd2-a0a0-eb48df25551a")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)

    endpoint = _env("AGENTARTS_OPENAPI_ENDPOINT", "https://agentarts.cn-southwest-2.myhuaweicloud.com")
    paths = [
        f"/v1/core/runtimes/{args.runtime_id}",
        f"/v1/core/runtimes/{args.runtime_id}/endpoints",
        "/v1/core/environments?limit=100",
        "/v1/core/agents?limit=100",
        "/v1/core/agents/5e709b64-9fb0-45c6-9bff-87d7dd4606b4",
        "/v1/core/environments/4396c8fa-45cb-436f-a897-5c7409ca756a",
        "/v1/core/agents/5e709b64-9fb0-45c6-9bff-87d7dd4606b4/versions/v13",
    ]
    for path in paths:
        status, raw = _get(endpoint.rstrip("/") + path)
        print(f"--- {path} -> {status} ---")
        print(raw[:4000])
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
