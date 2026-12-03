# -*- coding: utf-8 -*-
"""一次 AgentArts Runtime Invocation 短调用（脱敏输出）。

用法：
    cd bridge
    python probe_runtime.py

只发送“只回复 OK”，不写日历、不打印 API Key/AK/SK。
需要先配置 AGENTARTS_HTTP_URL / AUTH_MODE / 凭据；见 HTTP.md。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agentarts_http_client


def main() -> int:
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
