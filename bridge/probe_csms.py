# -*- coding: utf-8 -*-
"""诊断：从 CSMS 读取 maas-key 的当前值，并测试 MaaS 是否可用。"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apig_sdk.signer import HttpRequest, Signer  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

IDENTITY = "https://agent-identity.cn-southwest-2.myhuaweicloud.com"
CSMS = "https://kms.cn-southwest-2.myhuaweicloud.com"
PROJECT_ID = "01a18301b4c17d6680218a018c044ee2"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _get(url: str) -> tuple[int, str]:
    signer = Signer("SDK-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    req = HttpRequest("GET", url, headers, "")
    signer.Sign(req)
    http_req = urllib.request.Request(url, headers=req.headers, method="GET")
    try:
        with urllib.request.urlopen(http_req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    status, raw = _get(IDENTITY + "/v1/api-key-credential-providers/maas-key")
    print("provider status =", status)
    if status != 200:
        print(raw[:500])
        return 1
    provider = json.loads(raw).get("credential_provider") or {}
    secret = provider.get("api_key_secret") or {}
    name = secret.get("secret_name") or ""
    print("secret_name present =", bool(name))
    if not name:
        return 1
    status, raw = _get(f"{CSMS}/v1/{PROJECT_ID}/secrets/{name}")
    print("secret meta status =", status)
    if status == 200:
        meta = json.loads(raw).get("secret") or {}
        print("secret state =", meta.get("state"), "description =", meta.get("description"))
    else:
        print(raw[:500])
    status, raw = _get(f"{CSMS}/v1/{PROJECT_ID}/secrets/{name}/versions/latest")
    print("csms status =", status)
    if status != 200:
        print(raw[:800])
        return 1
    version = json.loads(raw).get("version") or {}
    key = version.get("secret_string") or ""
    print("key present =", bool(key), "length =", len(key), "prefix =", key[:4] if key else "")
    if not key:
        return 1
    body = json.dumps({"model": "GLM-5.3", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 10}).encode()
    req = urllib.request.Request(
        "https://api.modelarts-maas.com/openai/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            print("maas status =", resp.status)
            print(resp.read().decode("utf-8", errors="replace")[:500])
    except urllib.error.HTTPError as exc:
        print("maas status =", exc.code)
        print(exc.read().decode("utf-8", errors="replace")[:800])
    return 0


if __name__ == "__main__":
    sys.exit(main())
