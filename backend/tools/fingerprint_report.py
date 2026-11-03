"""生成 fingerprint 一致性报告（Markdown）。

用法：
    python backend/tools/fingerprint_report.py --out docs/17-fingerprint-report.md

检查三层：
1. 同一请求重复运行 -> 计划指纹一致；
2. 打乱 tasks / events 顺序 -> 计划指纹一致（排序由代码保证，不依赖调用方）；
3. 契约层 /api/plan 本地模式重复调用 -> plan_fingerprint 一致。

只读本地数据，不联网、不调用模型。
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date
from pathlib import Path

# 允许直接以 `python tools/fingerprint_report.py` 运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weavetime.models import ScheduleRequest
from weavetime.orchestrator import local_plan
from weavetime.scheduler import schedule
from weavetime.timeutil import fingerprint

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]
RUNS = 5


def plan_fingerprint(request_payload: dict, seed: int | None = None) -> str:
    payload = json.loads(json.dumps(request_payload))
    if seed is not None:
        rng = random.Random(seed)
        rng.shuffle(payload["tasks"])
        if payload.get("events"):
            rng.shuffle(payload["events"])
    return fingerprint(schedule(ScheduleRequest.parse(payload)).to_dict())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="", help="输出 Markdown 路径；留空则打印")
    args = parser.parse_args()

    lines: list[str] = []
    lines.append("# Fingerprint 一致性报告")
    lines.append("")
    lines.append(f"> 生成日期：{date.today().isoformat()}　工具：`backend/tools/fingerprint_report.py`")
    lines.append("> 目的：证明「相同输入 → 相同输出」，并给出可复现的命令与指纹。")
    lines.append("")
    lines.append("## 1. 同一请求重复运行")
    lines.append("")
    lines.append(f"每个样例连续运行 **{RUNS}** 次，比对完整计划的 canonical 指纹。")
    lines.append("")
    lines.append("| 样例 | 运行次数 | 不同指纹数 | 指纹 | 结论 |")
    lines.append("|---|---|---|---|---|")

    all_stable = True
    for case in CASES:
        prints = {plan_fingerprint(case["request"]) for _ in range(RUNS)}
        stable = len(prints) == 1
        all_stable = all_stable and stable
        lines.append(
            f"| {case['id']} | {RUNS} | {len(prints)} | `{sorted(prints)[0]}` | {'一致' if stable else '不一致'} |"
        )

    lines.append("")
    lines.append("## 2. 打乱输入顺序")
    lines.append("")
    lines.append("把 `tasks`、`events` 数组顺序随机打乱（固定种子 20261103），结果必须不变——排序由代码保证。")
    lines.append("")
    lines.append("| 样例 | 原始指纹 | 打乱后指纹 | 结论 |")
    lines.append("|---|---|---|---|")

    order_stable = True
    for case in CASES:
        base = plan_fingerprint(case["request"])
        shuffled = plan_fingerprint(case["request"], seed=20261103)
        same = base == shuffled
        order_stable = order_stable and same
        lines.append(f"| {case['id']} | `{base}` | `{shuffled}` | {'一致' if same else '不一致'} |")

    lines.append("")
    lines.append("## 3. 契约层 `/api/plan`（local 模式）")
    lines.append("")
    lines.append("同一契约请求连续调用两次，比较 `plan_fingerprint`（week_start 取该样例自身周期）。")
    lines.append("")
    lines.append("| 样例 | 第一次 | 第二次 | 块数 | 结论 |")
    lines.append("|---|---|---|---|---|")

    contract_stable = True
    for case in CASES:
        week = case["request"]["constraints"]["horizonStart"][:10]
        payload = {
            "week_start": week,
            "tasks": [
                {
                    "task_id": task["id"],
                    "title": task["title"],
                    "deadline": task.get("deadline"),
                    "priority": task.get("priority", "medium"),
                    "estimated_minutes": task["estimateMinutes"],
                    "constraint_type": task.get("constraintLevel", "hard"),
                    "dependencies": task.get("dependsOn", []),
                }
                for task in case["request"]["tasks"]
            ],
            "calendar_events": [
                {
                    "event_id": event["id"],
                    "title": event["title"],
                    "start": event["start"],
                    "end": event["end"],
                }
                for event in case["request"].get("events", [])
            ],
        }
        first = local_plan(payload)
        second = local_plan(payload)
        same = first["plan_fingerprint"] == second["plan_fingerprint"]
        contract_stable = contract_stable and same
        lines.append(
            f"| {case['id']} | `{first['plan_fingerprint']}` | `{second['plan_fingerprint']}` "
            f"| {len(first['schedule_draft'])} | {'一致' if same else '不一致'} |"
        )

    lines.append("")
    lines.append("## 4. 结论")
    lines.append("")
    lines.append(
        "- 三项全部一致：" if (all_stable and order_stable and contract_stable) else "- 存在不一致，需排查："
    )
    lines.append(f"  - 重复运行：{'通过' if all_stable else '失败'}")
    lines.append(f"  - 输入顺序无关：{'通过' if order_stable else '失败'}")
    lines.append(f"  - 契约层指纹：{'通过' if contract_stable else '失败'}")
    lines.append("")
    lines.append("## 5. 复现命令")
    lines.append("")
    lines.append("```bash")
    lines.append("cd backend")
    lines.append("python tools/fingerprint_report.py --out ../docs/17-fingerprint-report.md")
    lines.append("python -m unittest discover -s tests -t .")
    lines.append("```")
    lines.append("")
    lines.append("> 说明：proxy 模式下的指纹由上游决定，本地无法保证；本报告只承诺**工具层与本地编排层**的确定性，")
    lines.append("> 这也是答辩时应使用的口径。")
    lines.append("")

    text = "\n".join(lines)
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"已写入 {target}")
    else:
        print(text)
    return 0 if (all_stable and order_stable and contract_stable) else 1


if __name__ == "__main__":
    raise SystemExit(main())
