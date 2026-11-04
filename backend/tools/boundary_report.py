"""运行 20 条边界场景并输出 Markdown 表格。

用法：
    cd backend
    python tools/boundary_report.py
    python tools/boundary_report.py --out ../docs/22-boundary-scenarios.md
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weavetime.scenarios import evaluate, load_cases, run_case


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="", help="输出 Markdown 路径；留空则打印")
    args = parser.parse_args()

    cases = load_cases()
    rows: list[tuple[dict, list[str], str]] = []
    failed = 0
    for case in cases:
        try:
            result = run_case(case)
            failures = evaluate(case, result)
        except Exception as exc:  # noqa: BLE001
            failures = [f"执行异常：{type(exc).__name__}: {exc}"]
            result = {}
        if failures:
            failed += 1
        detail = _detail(case, result) if not failures else "；".join(failures)
        rows.append((case, failures, detail))

    lines = [
        "# 边界场景验证（20 条）",
        "",
        f"> 生成日期：{date.today().isoformat()}　工具：`backend/tools/boundary_report.py`",
        f"> 结果：**{len(cases) - failed}/{len(cases)} 通过**",
        "",
        "| # | 分类 | 场景 | 结果 | 关键结果 |",
        "|---|---|---|---|---|",
    ]
    for index, (case, failures, detail) in enumerate(rows, start=1):
        status = "FAIL" if failures else "PASS"
        lines.append(f"| {index} | {case['category']} | {case['desc']} | {status} | {detail} |")
    lines.append("")
    lines.append("说明：本表由脚本生成，数据源为 `backend/data/boundary_cases.json`；")
    lines.append("同一份数据也由 `backend/tests/test_boundary_scenarios.py` 在单元测试中执行，防止回归。")
    lines.append("")

    text = "\n".join(lines)
    if args.out:
        target = Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"已写入 {target}（{len(cases) - failed}/{len(cases)} 通过）")
    else:
        print(text)
    return 0 if failed == 0 else 1


def _detail(case: dict, result: dict) -> str:
    kind = case.get("kind")
    if kind == "schema":
        return f"{result.get('error_code')}（{result.get('path')}）"
    if kind == "validate":
        codes = [issue.get("code") for issue in result.get("errors", [])]
        return f"valid={result.get('valid')}，errors={codes}"
    if kind == "commit":
        return (
            f"非法提交={result.get('invalid_status')}，"
            f"幂等={result.get('idempotent')}，指纹={result.get('fingerprint')}"
        )
    status = result.get("validation_result", {}).get("status")
    blocks = len(result.get("schedule_draft", []))
    unscheduled = len(result.get("unscheduled", []))
    reasons = ", ".join(f"{u['task_id']}:{u.get('reason_code')}" for u in result.get("unscheduled", []))
    return f"status={status}，blocks={blocks}，未排={unscheduled}" + (f"（{reasons}）" if reasons else "")


if __name__ == "__main__":
    raise SystemExit(main())
