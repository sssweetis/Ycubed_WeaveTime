# -*- coding: utf-8 -*-
"""诊断：按官方 IAM 示例的最小 Header 集签名调用 Managed Agent。"""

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


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _call(url: str, body_obj: dict, path_label: str) -> None:
    body = json.dumps(body_obj, ensure_ascii=False)
    headers = {
        "Content-Type": "application/json",
        "X-Sdk-Content-Sha256": "UNSIGNED-PAYLOAD",
        "x-hw-agentarts-session-id": str(uuid.uuid4()),
    }
    signer = Signer("V11-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    req = HttpRequest("POST", url, headers, body)
    signer.Sign(req)
    auth = req.headers.get("Authorization", "")
    print(f"--- {path_label} ---")
    print("signed =", auth.split("SignedHeaders=", 1)[1].split(",", 1)[0] if "SignedHeaders=" in auth else "?")
    http_req = urllib.request.Request(url, data=body.encode("utf-8"), headers=req.headers, method="POST")
    try:
        with urllib.request.urlopen(http_req, timeout=180) as resp:
            print("status =", resp.status)
            print("content-type =", resp.headers.get("Content-Type"))
            print("body =", resp.read().decode("utf-8", errors="replace")[:2000])
    except urllib.error.HTTPError as exc:
        print("status =", exc.code)
        print("headers =", dict(exc.headers))
        print("body =", exc.read().decode("utf-8", errors="replace")[:2000])


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    base = "https://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-weavetime-planner-v0"
    _call(base + "/invocations/v1/chat/completions", {"query": "只回复 OK"}, "managed_chat")
    _call(base + "/invocations", {"input": "只回复 OK"}, "runtime")
    return 0


if __name__ == "__main__":
    sys.exit(main())
