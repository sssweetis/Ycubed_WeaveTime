# -*- coding: utf-8 -*-
"""只读采集 AgentArts 当前证据快照（不修改任何资源、不输出密钥）。"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bridge"))

from apig_sdk.signer import HttpRequest, Signer  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

AGENTARTS = "https://agentarts.cn-southwest-2.myhuaweicloud.com"
IDENTITY = "https://agent-identity.cn-southwest-2.myhuaweicloud.com"
CSMS = "https://kms.cn-southwest-2.myhuaweicloud.com"
PROJECT_ID = "01a18301b4c17d6680218a018c044ee2"
RUNTIME_NAME = "managed-weavetime-planner-v0"
OUT = Path(__file__).resolve().parent / "snapshot.json"


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def get(url: str) -> tuple[int, dict]:
    signer = Signer("SDK-HMAC-SHA256", env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = env("AGENTARTS_AK")
    signer.Secret = env("AGENTARTS_SK")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    req = HttpRequest("GET", url, headers, "")
    signer.Sign(req)
    http_req = urllib.request.Request(url, headers=req.headers, method="GET")
    try:
        with urllib.request.urlopen(http_req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {"raw": raw[:500]}
        return exc.code, body


def redact_urn(urn: str) -> str:
    parts = str(urn or "").split(":")
    if len(parts) >= 3:
        parts[2] = "****"
    return ":".join(parts)


def main() -> int:
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    status, listing = get(f"{AGENTARTS}/v1/core/runtimes?name={RUNTIME_NAME}&match_type=EXACT&limit=10")
    items = listing.get("items") or []
    if status != 200 or not items:
        print("runtime listing failed", status, listing)
        return 1
    runtime_id = items[0]["id"]
    _, detail = get(f"{AGENTARTS}/v1/core/runtimes/{runtime_id}")
    _, versions = get(f"{AGENTARTS}/v1/core/runtimes/{runtime_id}/versions?limit=100")
    _, endpoints = get(f"{AGENTARTS}/v1/core/runtimes/{runtime_id}/endpoints")
    _, agent = get(f"{AGENTARTS}/v1/core/agents/5e709b64-9fb0-45c6-9bff-87d7dd4606b4")

    vd = detail.get("version_detail") or {}
    env_items = vd.get("environment_variables") or []
    env_map = {x.get("key"): x.get("value") for x in env_items if isinstance(x, dict)}
    metadata = {}
    try:
        metadata = json.loads(env_map.get("agent_metadata") or "{}")
    except json.JSONDecodeError:
        metadata = {}
    model = metadata.get("model_config") or {}

    provider_status, provider_body = get(IDENTITY + "/v1/api-key-credential-providers/maas-key")
    provider = provider_body.get("credential_provider") or {}
    secret_name = (provider.get("api_key_secret") or {}).get("secret_name") or ""
    secret_status, secret_body = (0, {})
    if secret_name:
        secret_status, secret_body = get(f"{CSMS}/v1/{PROJECT_ID}/secrets/{secret_name}")
    secret_state = (secret_body.get("secret") or {}).get("state")

    maas_status = 0
    maas_body = {}
    key = env_map.get("API_KEY") or ""
    if key:
        payload = json.dumps(
            {"model": model.get("name") or "GLM-5.3", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 10}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.modelarts-maas.com/openai/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                maas_status = resp.status
        except urllib.error.HTTPError as exc:
            maas_status = exc.code
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                maas_body = json.loads(raw)
            except json.JSONDecodeError:
                maas_body = {"raw": raw[:300]}

    snapshot = {
        "collected_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "runtime": {
            "id": runtime_id,
            "name": detail.get("name"),
            "status": detail.get("status"),
            "latest_version": detail.get("latest_version"),
            "updated_at": detail.get("updated_at"),
            "access_endpoint": detail.get("access_endpoint") or vd.get("invoke_config", {}).get("access_endpoint"),
            "version": vd.get("version"),
            "invoke_config": vd.get("invoke_config"),
            "execution_agency_name": vd.get("execution_agency_name"),
            "workload_identity_urn": redact_urn(detail.get("workload_identity_urn")),
            "environment_variable_keys": [x.get("key") for x in env_items if isinstance(x, dict)],
            "model_config": {
                "name": model.get("name"),
                "base_url": model.get("base_url"),
                "api_key": None,
                "credential_provider_name": model.get("credential_provider_name"),
            },
            "skills": metadata.get("skills"),
        },
        "agent": {
            "name": agent.get("name"),
            "environment_id": agent.get("environment_id"),
            "model": agent.get("model"),
            "skills": agent.get("skills"),
            "identity_configuration": agent.get("identity_configuration"),
            "allowed_tools": agent.get("allowed_tools"),
            "system_prompt_chars": len(agent.get("system_prompt") or ""),
        },
        "versions": [
            {
                "version": x.get("version"),
                "image": (x.get("artifact_source") or {}).get("url"),
                "commands": (x.get("artifact_source") or {}).get("commands"),
            }
            for x in (versions.get("items") or [])
        ],
        "endpoints": [
            {"name": x.get("name"), "target_version_name": x.get("target_version_name")}
            for x in (endpoints.get("items") or [])
        ],
        "secret": {"provider_status": provider_status, "state": secret_state},
        "maas": {"status": maas_status, "error_code": maas_body.get("error_code"), "error_msg": maas_body.get("error_msg")},
    }
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: snapshot[k] for k in ("collected_at", "runtime", "secret", "maas")}, ensure_ascii=False, indent=2)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
