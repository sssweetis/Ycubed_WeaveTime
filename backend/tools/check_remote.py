"""公网地址自检脚本：在把服务注册进 AgentArts 之前先跑一遍。

用法：
    python backend/tools/check_remote.py --base https://your-domain
    python backend/tools/check_remote.py --base https://your-domain --token <工具令牌>
    python backend/tools/check_remote.py --base http://127.0.0.1:8000

令牌也可用环境变量 WEAVETIME_TOOL_TOKEN 提供；服务端未启用鉴权时可省略。

检查项：
1. GET  /healthz      服务在线、返回编排模式
2. POST /v1/schedule  排程工具可调用（带 X-WeaveTime-Token）、返回结构正确
3. POST /api/plan     统一入口可调用、契约 v1 结构正确

只用标准库，失败会打印排查建议并返回非零退出码。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

SAMPLE = {
    "constraints": {"horizonStart": "2026-11-02T00:00:00+08:00", "horizonDays": 7, "dailyTaskLimitMinutes": 360},
    "events": [
        {
            "id": "e01",
            "title": "机器学习课",
            "start": "2026-11-03T08:00:00+08:00",
            "end": "2026-11-03T09:40:00+08:00",
            "recurrence": "none",
        }
    ],
    "tasks": [
        {
            "id": "T01",
            "title": "人工智能实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "estimateMinutes": 240,
            "priority": "high",
            "constraintLevel": "hard",
            "minChunkMinutes": 45,
        }
    ],
}

CONTRACT_SAMPLE = {
    "week_start": "2026-11-02",
    "daily_load_limit_minutes": 360,
    "tasks": [
        {
            "task_id": "T01",
            "title": "人工智能实验报告",
            "deadline": "2026-11-06T18:00:00+08:00",
            "priority": "high",
            "estimated_minutes": 240,
            "constraint_type": "hard",
            "dependencies": [],
        }
    ],
}


def request(url: str, method: str = "GET", body: dict | None = None, timeout: int = 15, token: str = "") -> tuple[int, dict]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-WeaveTime-Token"] = token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def check(base: str, token: str = "") -> int:
    failures = 0
    print(f"工具令牌：{'已配置（不回显）' if token else '未配置（服务端若启用鉴权将返回 401）'}\n")

    try:
        status, payload = request(f"{base}/healthz")
        mode = payload.get("planApi", {}).get("mode", "?")
        print(f"[PASS] /healthz           status={payload.get('status')} mode={mode}")
        if mode == "proxy" and not payload.get("planApi", {}).get("upstreamConfigured"):
            print("       ⚠ proxy 模式但未配置上游地址")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print(f"[FAIL] /healthz           {exc}")
        print("       排查：服务是否启动、端口/路径是否写对、安全组是否放行")
        return failures

    try:
        status, payload = request(f"{base}/v1/schedule", "POST", SAMPLE, token=token)
        plan = payload.get("plan", {})
        blocks = plan.get("blocks", [])
        errors = plan.get("summary", {}).get("errorCount")
        if status != 200 or not blocks:
            raise RuntimeError(f"返回 200 但无 blocks：{json.dumps(payload, ensure_ascii=False)[:200]}")
        print(f"[PASS] /v1/schedule       {len(blocks)} blocks, errors={errors}")
    except urllib.error.HTTPError as exc:
        failures += 1
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        print(f"[FAIL] /v1/schedule       HTTP {exc.code}: {detail}")
        if exc.code == 401:
            print("       排查：--token 是否与服务器 WEAVETIME_TOOL_TOKEN 一致（或该环境变量未设置）")
        else:
            print("       排查：字段名是否与 backend/schemas/request.schema.json 一致（看 details[].path）")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print(f"[FAIL] /v1/schedule       {exc}")

    try:
        status, payload = request(f"{base}/api/plan", "POST", CONTRACT_SAMPLE)
        status_text = payload.get("validation_result", {}).get("status")
        blocks = payload.get("schedule_draft", [])
        if status != 200 or status_text not in ("pass", "fail", "not_run"):
            raise RuntimeError(f"契约结构不符：{json.dumps(payload, ensure_ascii=False)[:200]}")
        print(f"[PASS] /api/plan          status={status_text}, blocks={len(blocks)}")
    except urllib.error.HTTPError as exc:
        failures += 1
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        print(f"[FAIL] /api/plan          HTTP {exc.code}: {detail}")
        if exc.code == 503:
            print("       排查：proxy 模式未配置 PLAN_UPSTREAM_URL，或上游不可达")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print(f"[FAIL] /api/plan          {exc}")

    if failures:
        print(f"\n结论：{failures} 项未通过，先别注册 AgentArts")
        return 1
    print("\n结论：服务可供 AgentArts 调用（注册后用 docs/11 第 5 节步骤）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="WeaveTime 公网服务自检")
    parser.add_argument("--base", required=True, help="服务根地址，如 https://example.com（不要带结尾斜杠）")
    parser.add_argument(
        "--token",
        default=os.environ.get("WEAVETIME_TOOL_TOKEN", ""),
        help="工具令牌，默认读环境变量 WEAVETIME_TOOL_TOKEN；服务端未启用鉴权时可省略",
    )
    args = parser.parse_args()
    base = args.base.rstrip("/")
    print(f"检查目标：{base}\n")
    return check(base, args.token.strip())


if __name__ == "__main__":
    sys.exit(main())
