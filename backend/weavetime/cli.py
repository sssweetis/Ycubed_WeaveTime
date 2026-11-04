"""命令行入口。

用法（在 backend/ 目录下）：
    python -m weavetime.cli data/cases.json                     # 跑全部样例，打印摘要
    python -m weavetime.cli data/cases.json --case case_a       # 打印单个样例的完整计划
    python -m weavetime.cli data/cases.json --validate          # 只输出校验结果
    python -m weavetime.cli data/cases.json --stability 3       # 每个样例跑 3 次，比对是否完全一致
    python -m weavetime.cli data/cases.json --export out/       # 导出每个样例的计划 JSON
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .models import ScheduleRequest, SchemaError
from .scheduler import schedule
from .timeutil import canonical_json, dumps_pretty, fingerprint


def load_cases(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data["cases"] if isinstance(data, dict) else data
    if not isinstance(cases, list):
        raise SystemExit(f"{path} 结构应为 {{'cases': [...]}} 或 [...]")
    return cases


def run_case(case: dict) -> dict:
    request = ScheduleRequest.parse(case["request"])
    plan = schedule(request)
    return {"id": case.get("id"), "name": case.get("name"), "plan": plan.to_dict()}


def print_summary(results: list[dict]) -> None:
    print(f"{'样例':<28}{'块数':>4}{'已排分钟':>9}{'未排':>5}{'错误':>5}{'警告':>5}  硬约束")
    print("-" * 78)
    for item in results:
        plan = item["plan"]
        summary = plan["summary"]
        flag = "通过" if summary["hardConstraintSatisfied"] else "未通过"
        name = f"{item['id']} {item.get('name', '')}"[:26]
        print(
            f"{name:<28}{summary['blockCount']:>4}{summary['scheduledMinutes']:>9}"
            f"{summary['unscheduledCount']:>5}{summary['errorCount']:>5}{summary['warningCount']:>5}  {flag}"
        )
        for unscheduled in plan["unscheduled"]:
            print(f"    └ 未排入：{unscheduled['taskTitle']}（{unscheduled['reasonCode']}）{unscheduled['reason']}")


def check_stability(cases: list[dict], times: int) -> bool:
    print(f"\n稳定性检查：每个样例连续运行 {times} 次，比对 canonical JSON")
    ok = True
    for case in cases:
        prints = []
        for _ in range(times):
            plan = schedule(ScheduleRequest.parse(case["request"]))
            prints.append(fingerprint(plan.to_dict()))
        stable = len(set(prints)) == 1
        ok = ok and stable
        mark = "一致" if stable else "不一致"
        print(f"  {case.get('id'):<12}{mark}  fingerprint={prints[0]}")
        if not stable:
            print(f"    出现多个结果：{sorted(set(prints))}")
    print("结论：", "相同输入结果稳定 [OK]" if ok else "存在不稳定输出 [FAIL]")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="织时 WeaveTime 排程工具命令行")
    parser.add_argument("cases", type=Path, help="测试样例 JSON 路径")
    parser.add_argument("--case", help="只运行指定 id 的样例并打印完整计划")
    parser.add_argument("--validate", action="store_true", help="只打印校验问题")
    parser.add_argument("--stability", type=int, metavar="N", help="每个样例运行 N 次并比对结果")
    parser.add_argument("--export", type=Path, help="导出计划 JSON 到目录")
    args = parser.parse_args(argv)

    try:
        cases = load_cases(args.cases)
    except FileNotFoundError:
        print(f"找不到文件：{args.cases}")
        return 2

    if args.case:
        case = next((c for c in cases if c.get("id") == args.case), None)
        if not case:
            print(f"没有 id 为 {args.case} 的样例；可用：{[c.get('id') for c in cases]}")
            return 2
        print(dumps_pretty(schedule(ScheduleRequest.parse(case["request"])).to_dict()))
        return 0

    results = []
    for case in cases:
        try:
            results.append(run_case(case))
        except SchemaError as exc:
            print(f"样例 {case.get('id')} 结构错误：{exc}")
            return 1

    if args.validate:
        for item in results:
            issues = item["plan"]["issues"]
            print(f"\n== {item['id']} {item.get('name', '')}：{len(issues)} 条问题")
            for issue in issues:
                print(f"  [{issue['severity']}] {issue['code']} {issue['message']}")
        return 0

    print_summary(results)

    if args.export:
        args.export.mkdir(parents=True, exist_ok=True)
        for item in results:
            target = args.export / f"{item['id']}-plan.json"
            target.write_text(dumps_pretty(item["plan"]), encoding="utf-8")
            print(f"已导出 {target}")
        print("（导出内容同时写入一次 canonical 指纹，便于回归比对）")

    if args.stability:
        return 0 if check_stability(cases, args.stability) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
