# -*- coding: utf-8 -*-
"""只读诊断：查询运行时 LTS 日志中的 Skill/HTTP 错误。"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from apig_sdk.signer import HttpRequest, Signer  # noqa: E402
from probe_runtime import load_env_file  # noqa: E402

PROJECT_ID = "01a18301b4c17d6680218a018c044ee2"
GROUP_ID = "90ed7edc-2745-46e7-a6e4-7fbfeccbbd3c"
STREAM_ID = "3543f630-d314-4ca5-aa54-ee0211f586f1"
ENDPOINT = "https://lts.cn-southwest-2.myhuaweicloud.com"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keyword", default="")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--hours", type=int, default=3)
    args = parser.parse_args()
    load_env_file(r"D:\huawei-ict\agentarts.local.env")
    now = datetime.now(timezone.utc)
    start = str(int((now - timedelta(hours=args.hours)).timestamp() * 1000))
    end = str(int((now + timedelta(minutes=5)).timestamp() * 1000))
    url = f"{ENDPOINT}/v2/{PROJECT_ID}/groups/{GROUP_ID}/streams/{STREAM_ID}/content/query"
    body_obj = {
        "start_time": start,
        "end_time": end,
        "limit": args.limit,
        "is_desc": True,
    }
    if args.keyword:
        body_obj["keywords"] = args.keyword
    body = json.dumps(body_obj, ensure_ascii=False)
    signer = Signer("SDK-HMAC-SHA256", _env("AGENTARTS_REGION", "cn-southwest-2"))
    signer.Key = _env("AGENTARTS_AK")
    signer.Secret = _env("AGENTARTS_SK")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    req = HttpRequest("POST", url, headers, body)
    signer.Sign(req)
    http_req = urllib.request.Request(url, data=body.encode("utf-8"), headers=req.headers, method="POST")
    try:
        with urllib.request.urlopen(http_req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            print("status =", resp.status)
            data = json.loads(raw)
            logs = data.get("logs") or []
            print("logs =", len(logs))
            keys = ("error", "exception", "skill", "weavetime", "1.95", "failed", "失败", "tool", "http", "timeout")
            shown = 0
            for item in logs:
                content = str(item.get("content") or "")
                low = content.lower()
                if any(k in low for k in keys):
                    shown += 1
                    print("---", shown, "---")
                    print(content[:1500])
                    if shown >= 60:
                        break
            print("matched =", shown)
    except urllib.error.HTTPError as exc:
        print("status =", exc.code)
        print(exc.read().decode("utf-8", errors="replace")[:2000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
