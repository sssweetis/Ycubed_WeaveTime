# -*- coding: utf-8 -*-
"""一次 AgentArts Runtime Invocation 短调用（脱敏输出）。

用法：
    cd bridge
    python probe_runtime.py

只发送“只回复 OK”，不写日历、不打印 API Key/AK/SK。
需要先配置 AGENTARTS_HTTP_URL / AUTH_MODE / 凭据；见 HTTP.md。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agentarts_http_client


def load_env_file(path: str) -> None:
    """从本地文件加载 KEY=VALUE；不打印值。只用于本机探针。"""
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> int:
    parser = argparse.ArgumentParser(description="AgentArts Runtime Invocation 短探针")
    parser.add_argument("--env-file", default="", help="本地环境变量文件（KEY=VALUE，不进仓库）")
    args = parser.parse_args()
    if args.env_file:
        load_env_file(args.env_file)
    print("配置：", json.dumps(agentarts_http_client.health(), ensure_ascii=False))
    try:
        result = agentarts_http_client.call({"message": "只回复 OK"})
    except Exception as exc:  # noqa: BLE001
        print("调用失败：", agentarts_http_client._redact(str(exc)))
        return 1
    safe = {
        "bridge": result.get("bridge"),
        "upstream_status": result.get("upstream_status"),
        "upstream_content_type": result.get("upstream_content_type"),
        "assistant_message": (result.get("assistant_message") or "")[:300],
        "tasks": len(result.get("tasks") or []),
        "schedule_blocks": len(result.get("schedule_draft") or []),
        "validation_status": (result.get("validation_result") or {}).get("status"),
    }
    print("响应摘要：", json.dumps(safe, ensure_ascii=False, indent=2))
    if result.get("raw_excerpt"):
        print("原始响应摘要：", agentarts_http_client._redact(result["raw_excerpt"])[:500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
