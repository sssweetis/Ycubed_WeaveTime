"""30 条场景评测：生成指标表与汇总（供 11/15 报告直接引用）。

用法：
    cd backend
    python tools/eval_report.py
    python tools/eval_report.py --out ../docs/30-eval-report.md

评测集：5 条 golden（真实场景基线） + 20 条边界 + 5 条用户场景 = 30 条。
指标：断言通过率、可行场景成功率、不可行场景正确说明率、截止达成率、日过载率、平均耗时。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weavetime.scenarios import evaluate, load_cases, load_user_cases, run_case
from weavetime.timeutil import TZ

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]


def golden_to_contract(case: dict) -> dict:
    request = case["request"]
    week = request["constraints"]["horizonStart"][:10]
    tasks = []
    for task in request["tasks"]:
        item = {
            "task_id": task["id"],
            "title": task["title"],
            "deadline": task.get("deadline"),
            "priority": task.get("priority", "medium"),
            "estimated_minutes": task["estimateMinutes"],
            "constraint_type": task.get("constraintLevel", "hard"),
            "dependencies": task.get("dependsOn", []),
            "assumed": task.get("estimateSource", "user") != "user",
            "splittable": task.get("splittable", True),
        }
        if task.get("minChunkMinutes"):
            item["min_chunk_minutes"] = task["minChunkMinutes"]
        if task.get("maxChunkMinutes"):
            item["max_chunk_minutes"] = task["maxChunkMinutes"]
        tasks.append(item)
    events = [
        {
            "event_id": event["id"],
            "title": event["title"],
            "start": event["start"],
            "end": event["end"],
            "recurrence": event.get("recurrence", "none"),
        }
        for event in request.get("events", [])
    ]
    payload = {"week_start": week, "tasks": tasks, "calendar_events": events}
    if request["constraints"].get("dailyTaskLimitMinutes"):
        payload["daily_load_limit_minutes"] = request["constraints"]["dailyTaskLimitMinutes"]
    return payload


def eval_cases() -> list[dict]:
    expected = {"case_a": "pass", "case_b": "pass", "case_c": "fail", "case_d": "pass", "case_e": "fail"}
    cases = []
    for case in GOLDEN:
        cases.append(
            {
                "id": case["id"],
                "category": "基线场景",
                "desc": case["name"],
                "kind": "plan",
                "input": golden_to_contract(case),
                "expect": {"status": expected.get(case["id"], "pass")},
            }
        )
    cases.extend(load_cases())
    cases.extend(load_user_cases())
    return cases


def _deadline_ok(task: dict, blocks: list[dict]) -> bool | None:
    deadline = task.get("deadline")
    if not deadline:
        return None
    own = [b for b in blocks if b["task_id"] == task["task_id"]]
    if not own:
        return False
    end_text = f"{own[-1]['date']}T{own[-1]['end_time']}:00"
    end = datetime.fromisoformat(end_text).replace(tzinfo=TZ)
    due = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
    if due.tzinfo is None:
        due = due.replace(tzinfo=TZ)
    return end <= due


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    cases = eval_cases()
    rows: list[dict] = []
    for case in cases:
        started = time.perf_counter()
        result = run_case(case)
        elapsed = (time.perf_counter() - started) * 1000
        failures = evaluate(case, result)
        rows.append({"case": case, "result": result, "failures": failures, "ms": elapsed})

    plan_rows = [row for row in rows if row["case"].get("kind") == "plan"]
    checked = [row for row in rows if row["case"].get("expect")]
    assertions_passed = sum(1 for row in checked if not row["failures"])

    feasible = [row for row in plan_rows if row["case"].get("expect", {}).get("status", "pass") == "pass"]
    feasible_ok = sum(
        1 for row in feasible if row["result"].get("validation_result", {}).get("status") == "pass"
    )
    infeasible = [row for row in plan_rows if row["case"].get("expect", {}).get("status") == "fail"]
    infeasible_ok = sum(
        1 for row in infeasible if row["result"].get("validation_result", {}).get("status") == "fail"
    )

    deadline_total = 0
    deadline_hit = 0
    overload_days = 0
    load_days = 0
    unscheduled_total = 0
    # 截止达成率只在"可行场景"上统计；不可行场景本来就排不下，计入会误导
    feasible_ids = {row["case"]["id"] for row in feasible}
    for row in plan_rows:
        result = row["result"]
        blocks = result.get("schedule_draft", [])
        unscheduled_total += len(result.get("unscheduled", []))
        if row["case"]["id"] not in feasible_ids:
            continue
        for task in row["case"]["input"].get("tasks", []):
            ok = _deadline_ok(task, blocks)
            if ok is None:
                continue
            deadline_total += 1
            deadline_hit += 1 if ok else 0
        daily = result.get("metrics", {}).get("daily_load", {})
        limit = row["case"]["input"].get("daily_load_limit_minutes", 360)
        for minutes in daily.values():
            load_days += 1
            if minutes > limit:
                overload_days += 1

    avg_ms = sum(row["ms"] for row in plan_rows) / max(1, len(plan_rows))
    lines = [
        "# 30 条场景评测报告",
        "",
        f"> 生成日期：{datetime.now():%Y-%m-%d}　工具：`backend/tools/eval_report.py`",
        f"> 评测集：5 条基线 + 20 条边界 + 5 条用户场景 = **{len(rows)} 条**",
        "",
        "## 汇总指标",
        "",
        "| 指标 | 数值 | 说明 |",
        "|---|---|---|",
        f"| 断言通过率 | {assertions_passed}/{len(checked)}（{assertions_passed / max(1, len(checked)):.0%}） | 有明确期望的场景 |",
        f"| 可行场景成功率 | {feasible_ok}/{len(feasible)}（{feasible_ok / max(1, len(feasible)):.0%}） | 应排出计划的场景 |",
        f"| 不可行场景正确说明率 | {infeasible_ok}/{len(infeasible)}（{infeasible_ok / max(1, len(infeasible)):.0%}） | 应报告「排不下」的场景 |",
        f"| 截止达成率 | {deadline_hit}/{deadline_total}（{deadline_hit / max(1, deadline_total):.0%}） | 有截止时间的任务在截止前完成 |",
        f"| 日过载率 | {overload_days}/{load_days}（{overload_days / max(1, load_days):.0%}） | 当日任务时长超上限的天数 |",
        f"| 未排任务总数 | {unscheduled_total} | 全部场景累计 |",
        f"| 平均规划耗时 | {avg_ms:.1f} ms | 本地排程（不含模型） |",
        "",
        "## 逐条结果",
        "",
        "| # | 场景 | 分类 | 状态 | 块数 | 未排 | 耗时(ms) | 断言 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for index, row in enumerate(rows, start=1):
        result = row["result"]
        status = result.get("validation_result", {}).get("status", "-")
        blocks = len(result.get("schedule_draft", []))
        unscheduled = len(result.get("unscheduled", []))
        verdict = "PASS" if not row["failures"] else "FAIL"
        lines.append(
            f"| {index} | {row['case']['id']} | {row['case']['category']} | {status} | {blocks} | {unscheduled} "
            f"| {row['ms']:.1f} | {verdict} |"
        )
    lines += [
        "",
        "## 说明",
        "",
        "- 「可行场景成功率」只统计期望为 `pass` 的场景；不可行场景单独看「正确说明率」，避免用失败场景拉低指标。",
        "- 截止达成率以计划块结束时间与任务截止时间比较；未排入的硬任务视为未达成。",
        "- 耗时是本地排程耗时，不含 AgentArts / 模型延迟；真实链路延迟需在 ECS 上另测。",
        "",
    ]
    text = "\n".join(lines)
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"已写入 {target}（{len(rows)} 条，断言 {assertions_passed}/{len(checked)}）")
    else:
        print(text)
    return 0 if assertions_passed == len(checked) else 1


if __name__ == "__main__":
    raise SystemExit(main())
