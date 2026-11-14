"""公网地址自检脚本：在把服务注册进 AgentArts 之前先跑一遍。

用法：
    python backend/tools/check_remote.py --base https://your-domain
    python backend/tools/check_remote.py --base https://your-domain --token <工具令牌>
    python backend/tools/check_remote.py --base http://127.0.0.1:8000 --allow-no-auth

令牌也可用环境变量 WEAVETIME_TOOL_TOKEN 提供。

检查项（公网默认严格模式）：
1. GET  /healthz          服务在线、字段完整、工具令牌已启用
2. 无令牌 POST /v1/schedule  必须 401（鉴权真的生效）
3. POST /v1/schedule      带令牌可调用、返回结构正确
4. POST /v1/validate      带令牌可调用、返回校验结构
5. POST /api/plan         统一入口可调用、契约 v1 结构正确

本地开发可用 --allow-no-auth 跳过 1、2 两项的令牌要求。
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


def _http(url: str, method: str = "GET", body: dict | None = None, timeout: int = 15, token: str = "") -> tuple[int, dict]:
    """返回 (状态码, JSON)；4xx/5xx 也解析为 JSON，不抛异常。"""
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-WeaveTime-Token"] = token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"raw": raw[:300]}
        return exc.code, payload


def check(base: str, token: str = "", allow_no_auth: bool = False) -> int:
    failures = 0
    print(f"工具令牌：{'已配置（不回显）' if token else '未提供'}\n")

    # 1. 健康检查
    try:
        status, payload = _http(f"{base}/healthz")
        if status != 200:
            raise RuntimeError(f"HTTP {status}")
        mode = payload.get("planApi", {}).get("mode", "?")
        missing = [key for key in ("week", "knowledge", "toolTokenEnabled") if key not in payload]
        auth_on = bool(payload.get("toolTokenEnabled"))
        if missing:
            raise RuntimeError(f"缺少字段 {missing}，线上大概是旧构建，先重新部署")
        if not auth_on and not allow_no_auth:
            raise RuntimeError("toolTokenEnabled=false，服务端未配置 WEAVETIME_TOOL_TOKEN")
        print(f"[PASS] /healthz           status={payload.get('status')} mode={mode} token={'on' if auth_on else 'off'}")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print(f"[FAIL] /healthz           {exc}")
        print("       排查：服务是否启动、端口/路径是否写对、安全组是否放行")

    # 2. 无令牌必须 401（鉴权生效）
    if token and not failures:
        try:
            status, _ = _http(f"{base}/v1/schedule", "POST", {"tasks": []})
            if status == 401:
                print("[PASS] 鉴权              无令牌返回 401")
            elif allow_no_auth and status != 401:
                print(f"[SKIP] 鉴权              无令牌返回 {status}（--allow-no-auth）")
            else:
                raise RuntimeError(f"无令牌返回 {status}，期望 401")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] 鉴权               {exc}")
            print("       排查：WEAVETIME_TOOL_TOKEN 是否为空，服务是否重启")

    # 3. 排程工具（带令牌）
    blocks: list = []
    if not failures or token:
        try:
            status, payload = _http(f"{base}/v1/schedule", "POST", SAMPLE, token=token)
            if status == 401:
                raise RuntimeError("401：令牌不对，或服务端未配置同一令牌")
            if status != 200:
                detail = json.dumps(payload, ensure_ascii=False)[:300]
                raise RuntimeError(f"HTTP {status}: {detail}")
            plan = payload.get("plan", {})
            blocks = plan.get("blocks", [])
            errors = plan.get("summary", {}).get("errorCount")
            if not blocks:
                raise RuntimeError(f"返回 200 但无 blocks：{json.dumps(payload, ensure_ascii=False)[:200]}")
            print(f"[PASS] /v1/schedule       {len(blocks)} blocks, errors={errors}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] /v1/schedule       {exc}")
            print("       排查：--token 与服务端是否一致；字段名是否符合 backend/schemas/request.schema.json")

    # 4. 校验工具（带令牌）
    if blocks:
        try:
            body = {**SAMPLE, "blocks": blocks}
            status, payload = _http(f"{base}/v1/validate", "POST", body, token=token)
            if status != 200:
                raise RuntimeError(f"HTTP {status}: {json.dumps(payload, ensure_ascii=False)[:300]}")
            summary = payload.get("summary", {})
            if "errorCount" not in summary:
                raise RuntimeError(f"返回结构不符：{json.dumps(payload, ensure_ascii=False)[:200]}")
            print(f"[PASS] /v1/validate       errorCount={summary.get('errorCount')}, hard={summary.get('hardConstraintSatisfied')}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[FAIL] /v1/validate       {exc}")

    # 5. 契约入口
    try:
        status, payload = _http(f"{base}/api/plan", "POST", CONTRACT_SAMPLE)
        status_text = payload.get("validation_result", {}).get("status")
        plan_blocks = payload.get("schedule_draft", [])
        if status != 200 or status_text not in ("pass", "fail", "not_run"):
            raise RuntimeError(f"契约结构不符：{json.dumps(payload, ensure_ascii=False)[:200]}")
        print(f"[PASS] /api/plan          status={status_text}, blocks={len(plan_blocks)}")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print(f"[FAIL] /api/plan          {exc}")
        print("       排查：proxy 模式是否配置 PLAN_UPSTREAM_URL，或上游是否可达")

    if failures:
        print(f"\n结论：{failures} 项未通过，先别注册 AgentArts")
        return 1
    print("\n结论：服务可供 AgentArts 调用（注册步骤见 docs/36）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="WeaveTime 公网服务自检")
    parser.add_argument("--base", required=True, help="服务根地址，如 https://example.com（不要带结尾斜杠）")
    parser.add_argument(
        "--token",
        default=os.environ.get("WEAVETIME_TOOL_TOKEN", ""),
        help="工具令牌，默认读环境变量 WEAVETIME_TOOL_TOKEN",
    )
    parser.add_argument(
        "--allow-no-auth",
        action="store_true",
        help="本地开发用：允许服务端未启用令牌（公网注册前不要加）",
    )
    args = parser.parse_args()
    base = args.base.rstrip("/")
    print(f"检查目标：{base}\n")
    return check(base, args.token.strip(), args.allow_no_auth)


if __name__ == "__main__":
    sys.exit(main())
