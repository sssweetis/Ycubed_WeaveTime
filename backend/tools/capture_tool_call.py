"""一次短调用取证：调用 /v1/schedule，保存请求、响应、耗时。

用法（在仓库根目录）：
    $env:WEAVETIME_TOOL_TOKEN="<令牌>"
    python backend/tools/capture_tool_call.py --base http://1.95.90.149:8000

输出默认写到 docs/evidence/agentarts/YYYYMMDD-tool-call-<label>.json，
**不写入令牌**。这个文件用于证明“工具真实可调 + 返回结构正确”，
AgentArts 控制台里的 Trace 截图仍需人工保存。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# 与 docs/36 第 5 节的短输入一致：本周五交报告 4 小时、周三社团、每天 6 小时。
SHORT_REQUEST = {
    "constraints": {
        "horizonStart": "2026-11-16T00:00:00+08:00",
        "horizonDays": 7,
        "dailyTaskLimitMinutes": 360,
    },
    "events": [
        {
            "id": "e01",
            "title": "社团活动",
            "start": "2026-11-18T19:00:00+08:00",
            "end": "2026-11-18T21:00:00+08:00",
            "recurrence": "none",
        }
    ],
    "tasks": [
        {
            "id": "T01",
            "title": "实验报告",
            "deadline": "2026-11-20T18:00:00+08:00",
            "estimateMinutes": 240,
            "priority": "high",
            "constraintLevel": "hard",
            "minChunkMinutes": 45,
        }
    ],
}


def main() -> int:
    parser = argparse.ArgumentParser(description="WeaveTime 工具短调用取证")
    parser.add_argument("--base", required=True, help="服务根地址，如 http://1.95.90.149:8000")
    parser.add_argument("--token", default=os.environ.get("WEAVETIME_TOOL_TOKEN", ""), help="默认读环境变量")
    parser.add_argument("--label", default="schedule", help="文件名标签")
    parser.add_argument("--out", default="", help="输出文件；默认 docs/evidence/agentarts/")
    args = parser.parse_args()

    base = args.base.rstrip("/")
    token = args.token.strip()
    if not token:
        print("缺少令牌：请设置 WEAVETIME_TOOL_TOKEN 或传 --token", file=sys.stderr)
        return 2

    body = json.dumps(SHORT_REQUEST, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{base}/v1/schedule",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8", "X-WeaveTime-Token": token},
    )

    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status = response.status
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw = exc.read().decode("utf-8", errors="replace")
    latency_ms = round((time.perf_counter() - started) * 1000, 1)

    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {"raw": raw[:1000]}

    now = datetime.now().astimezone()
    record = {
        "captured_at": now.isoformat(timespec="seconds"),
        "base": base,
        "tool": "schedule_week",
        "endpoint": "/v1/schedule",
        "http_status": status,
        "latency_ms": latency_ms,
        "request": SHORT_REQUEST,
        "response": payload,
        "note": "由 backend/tools/capture_tool_call.py 生成；令牌未写入。AgentArts Trace 截图需人工保存。",
    }

    if args.out:
        out_path = Path(args.out)
    else:
        out_dir = ROOT / "docs" / "evidence" / "agentarts"
        out_path = out_dir / f"{now:%Y%m%d}-tool-call-{args.label}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if status != 200:
        print(f"调用失败：HTTP {status}", file=sys.stderr)
        print(json.dumps(payload, ensure_ascii=False)[:500], file=sys.stderr)
        print(f"已保存失败记录：{out_path}", file=sys.stderr)
        return 1

    plan = payload.get("plan", {})
    summary = plan.get("summary", {})
    print(f"HTTP {status}，耗时 {latency_ms} ms")
    print(f"blocks={summary.get('blockCount')} errors={summary.get('errorCount')} fingerprint={payload.get('planFingerprint')}")
    print(f"证据已保存：{out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
