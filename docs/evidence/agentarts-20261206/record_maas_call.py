# -*- coding: utf-8 -*-
"""Record a real direct MaaS call for evidence (no credentials written)."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "bridge"))
from probe_runtime import load_env_file  # noqa: E402

load_env_file(r"D:\huawei-ict\agentarts.local.env")

key = os.environ.get("AGENTARTS_MODEL_API_KEY", "").strip()
endpoint = "https://api.modelarts-maas.com/openai/v1/chat/completions"
payload = {
    "model": "GLM-5.3",
    "messages": [{"role": "user", "content": "只回复 OK"}],
    "max_tokens": 100,
}
body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
request = urllib.request.Request(
    endpoint,
    data=body,
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    method="POST",
)
started = time.time()
try:
    with urllib.request.urlopen(request, timeout=90) as resp:
        status = resp.status
        raw = resp.read().decode("utf-8", errors="replace")
except urllib.error.HTTPError as exc:
    status = exc.code
    raw = exc.read().decode("utf-8", errors="replace")
elapsed = time.time() - started

try:
    response = json.loads(raw)
except json.JSONDecodeError:
    response = {"raw_text": raw}

record = {
    "recorded_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
    "endpoint": endpoint,
    "method": "POST",
    "request": payload,
    "http_status": status,
    "elapsed_seconds": round(elapsed, 3),
    "auth": "Bearer ***hidden***",
    "response": response,
}
out = Path(__file__).resolve().parent / "current" / "03-maas-raw-response.json"
out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
print("status", status, "id", response.get("id"), "finish", (response.get("choices") or [{}])[0].get("finish_reason"))
print("saved", out)
