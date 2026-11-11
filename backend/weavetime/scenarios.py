"""边界场景执行与断言。

场景数据在 `backend/data/boundary_cases.json`，本模块只负责：
- 按 `kind` 执行（plan / validate / schema / commit）；
- 按 `expect` 断言；
- 返回失败原因列表，供脚本与单元测试共用。
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from . import store
from .adapter import ContractError, to_schedule_request, validate_contract
from .models import ScheduleRequest
from .orchestrator import local_plan
from .service import handle_plan_commit
from .store import StoreError
from .timeutil import fingerprint

ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = ROOT / "data" / "boundary_cases.json"
USER_CASES_PATH = ROOT / "data" / "user_cases.json"


def load_cases() -> list[dict]:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]


def load_user_cases() -> list[dict]:
    return json.loads(USER_CASES_PATH.read_text(encoding="utf-8"))["cases"]


# ---------------------------------------------------------------- 执行


def run_case(case: dict) -> dict:
    kind = case.get("kind", "plan")
    if kind == "plan":
        return local_plan(case["input"])
    if kind == "validate":
        return validate_contract(case["input"])
    if kind == "schema":
        return _run_schema(case["input"])
    if kind == "commit":
        return _run_commit(case["input"])
    raise ValueError(f"未知场景类型：{kind}")


def _run_schema(payload: dict) -> dict:
    try:
        to_schedule_request(payload)
        ScheduleRequest.parse(to_schedule_request(payload))
    except ContractError as exc:
        return {"error_code": "CONTRACT_ERROR", "message": exc.message, "path": exc.path}
    except Exception as exc:  # SchemaError
        message = getattr(exc, "message", str(exc))
        path = getattr(exc, "path", "$")
        return {"error_code": "SCHEMA_ERROR", "message": message, "path": path}
    return {"error_code": None, "message": "未报错"}


def _run_commit(payload: dict) -> dict:
    tmp = tempfile.mkdtemp(prefix="wt-boundary-")
    previous = os.environ.get("WEAVETIME_STORE_PATH")
    os.environ["WEAVETIME_STORE_PATH"] = str(Path(tmp) / "store.json")
    try:
        store.reset()
        week = payload["week_start"]
        for task in payload.get("tasks", []):
            store.add_task(week, dict(task))

        task_id = payload["tasks"][0]["task_id"]
        invalid_draft = [
            {"task_id": task_id, "date": "2026-11-02", "start_time": "09:00", "end_time": "11:00"},
            {"task_id": task_id, "date": "2026-11-02", "start_time": "10:30", "end_time": "12:30"},
        ]
        try:
            status, _ = handle_plan_commit({"week_start": week, "schedule_draft": invalid_draft})
        except StoreError as exc:
            status = exc.status
        committed_after_invalid = store.get_plan(week)["committed"]

        valid = local_plan(payload)
        first = handle_plan_commit({"week_start": week, "schedule_draft": valid["schedule_draft"]})[1]
        second = handle_plan_commit({"week_start": week, "schedule_draft": valid["schedule_draft"]})[1]
        stored = store.get_plan(week)
        return {
            "invalid_status": status,
            "committed_after_invalid": committed_after_invalid,
            "idempotent": first["plan_fingerprint"] == second["plan_fingerprint"],
            "committed": stored["committed"],
            "fingerprint": stored["plan"]["plan_fingerprint"] if stored["plan"] else None,
        }
    finally:
        if previous is None:
            os.environ.pop("WEAVETIME_STORE_PATH", None)
        else:
            os.environ["WEAVETIME_STORE_PATH"] = previous
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- 断言


def evaluate(case: dict, result: dict) -> list[str]:
    expect = case.get("expect", {})
    failures: list[str] = []

    if "status" in expect:
        actual = result.get("validation_result", {}).get("status")
        if actual != expect["status"]:
            failures.append(f"status 期望 {expect['status']}，实际 {actual}")

    if "need_confirmation" in expect:
        actual = result.get("need_confirmation")
        if actual != expect["need_confirmation"]:
            failures.append(f"need_confirmation 期望 {expect['need_confirmation']}，实际 {actual}")

    if "unscheduled_reason" in expect:
        actual = {item["task_id"]: item.get("reason_code") for item in result.get("unscheduled", [])}
        for task_id, code in expect["unscheduled_reason"].items():
            if actual.get(task_id) != code:
                failures.append(f"{task_id} 的 reason 期望 {code}，实际 {actual.get(task_id)}")

    if "unscheduled_min" in expect:
        actual = len(result.get("unscheduled", []))
        if actual < expect["unscheduled_min"]:
            failures.append(f"未排任务数期望 ≥{expect['unscheduled_min']}，实际 {actual}")

    blocks = result.get("schedule_draft", [])
    if "scheduled_task_ids" in expect:
        actual_ids = {block["task_id"] for block in blocks}
        for task_id in expect["scheduled_task_ids"]:
            if task_id not in actual_ids:
                failures.append(f"任务 {task_id} 期望被排入，实际没有")
    if "unscheduled_task_ids" in expect:
        actual_ids = {item["task_id"] for item in result.get("unscheduled", [])}
        for task_id in expect["unscheduled_task_ids"]:
            if task_id not in actual_ids:
                failures.append(f"任务 {task_id} 期望进未排列表，实际没有")
    if "min_blocks" in expect and len(blocks) < expect["min_blocks"]:
        failures.append(f"块数期望 ≥{expect['min_blocks']}，实际 {len(blocks)}")
    if "max_blocks" in expect and len(blocks) > expect["max_blocks"]:
        failures.append(f"块数期望 ≤{expect['max_blocks']}，实际 {len(blocks)}")

    if "single_block_minutes" in expect:
        if len(blocks) != 1 or blocks[0].get("minutes") != expect["single_block_minutes"]:
            failures.append(
                f"期望单块 {expect['single_block_minutes']} 分钟，实际 {len(blocks)} 块 / "
                f"{blocks[0].get('minutes') if blocks else '-'} 分钟"
            )

    if "max_daily_minutes" in expect:
        load = result.get("metrics", {}).get("daily_load", {})
        peak = max(load.values()) if load else 0
        if peak > expect["max_daily_minutes"]:
            failures.append(f"单日峰值 {peak} 超过 {expect['max_daily_minutes']}")

    if expect.get("no_overlap"):
        ordered = sorted(blocks, key=lambda b: (b["date"], b["start_time"]))
        for prev, nxt in zip(ordered, ordered[1:]):
            if prev["date"] == nxt["date"] and prev["end_time"] > nxt["start_time"]:
                failures.append(f"块重叠：{prev['block_id']} 与 {nxt['block_id']}")

    if "blocks_within" in expect:
        start_limit, end_limit = expect["blocks_within"]["start"], expect["blocks_within"]["end"]
        for block in blocks:
            if block["start_time"] < start_limit or block["end_time"] > end_limit:
                failures.append(f"{block['block_id']} 超出 {start_limit}–{end_limit}")

    if "error_code" in expect:
        actual = result.get("error_code")
        if actual != expect["error_code"]:
            failures.append(f"错误码期望 {expect['error_code']}，实际 {actual}")
    if "error_contains" in expect:
        text = json.dumps(result, ensure_ascii=False)
        if expect["error_contains"] not in text:
            failures.append(f"错误信息里找不到「{expect['error_contains']}」")

    if "valid" in expect:
        if result.get("valid") != expect["valid"]:
            failures.append(f"valid 期望 {expect['valid']}，实际 {result.get('valid')}")
    if "issue_codes" in expect:
        actual_codes = {issue.get("code") for issue in result.get("errors", [])}
        for code in expect["issue_codes"]:
            if code not in actual_codes:
                failures.append(f"errors 里缺少 {code}")

    if "commit" in expect:
        spec = expect["commit"]
        if "invalid_status" in spec and result.get("invalid_status") != spec["invalid_status"]:
            failures.append(f"非法提交期望 {spec['invalid_status']}，实际 {result.get('invalid_status')}")
        if result.get("committed_after_invalid"):
            failures.append("非法计划被写入了存储")
        if spec.get("idempotent") and not result.get("idempotent"):
            failures.append("重复提交指纹不一致")
        if not result.get("committed"):
            failures.append("合法计划没有落盘")

    return failures
