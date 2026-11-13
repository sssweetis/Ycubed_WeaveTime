"""最终回归：跑全部测试与三份报告，生成冻结记录并打包备份。

用法（在仓库任意位置）：
    python backend/tools/final_regression.py

产物：
- docs/29-final-regression.md       最新一次回归报告（含 commit 与结果）
- dist/regression-<日期>-<短commit>/ 原始日志、fingerprint 报告、测试输出
- dist/regression-...tar.gz          备份包

退出码：0 全部通过；1 有失败。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND = ROOT / "backend"
BRIDGE = ROOT / "bridge"


def run(command: list[str], cwd: Path) -> tuple[int, str]:
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    completed = subprocess.run(
        command,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode, output


def git(*args: str) -> str:
    code, out = run(["git", *args], ROOT)
    return out.strip() if code == 0 else ""


def main() -> int:
    commit = git("rev-parse", "HEAD")
    short = commit[:7] if commit else "unknown"
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    dirty_raw = git("status", "--porcelain")
    # 报告文件本身不计入"工作区脏"，否则每次生成报告都会自我标记
    dirty = "\n".join(
        line for line in dirty_raw.splitlines() if "docs/29-final-regression.md" not in line
    )
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    backup = ROOT / "dist" / f"regression-{datetime.now():%Y%m%d}-{short}"
    backup.mkdir(parents=True, exist_ok=True)

    results: list[dict] = []

    def record(name: str, code: int, ok: bool, detail: str, log_name: str, output: str) -> None:
        (backup / log_name).write_text(output, encoding="utf-8")
        results.append({"name": name, "ok": ok, "detail": detail, "log": log_name, "code": code})

    code, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], BACKEND)
    match = re.search(r"Ran (\d+) tests", out)
    count = match.group(1) if match else "?"
    record("后端单元测试", code, code == 0 and "OK" in out, f"{count} 个用例", "backend-tests.log", out)

    code, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], BRIDGE)
    match = re.search(r"Ran (\d+) tests", out)
    count = match.group(1) if match else "?"
    record("桥单元测试", code, code == 0 and "OK" in out, f"{count} 个用例", "bridge-tests.log", out)

    code, out = run([sys.executable, "tools/local_e2e.py"], BACKEND)
    passed = len(re.findall(r"PASS", out))
    failed = len(re.findall(r"FAIL", out))
    record("本地全链路", code, code == 0 and failed == 0, f"{passed} 项通过 / {failed} 项失败", "local-e2e.log", out)

    code, out = run([sys.executable, "tools/boundary_report.py"], BACKEND)
    match = re.search(r"\*\*(\d+)/(\d+) 通过\*\*", out)
    detail = f"{match.group(1)}/{match.group(2)} 通过" if match else "解析失败"
    record("边界场景", code, code == 0, detail, "boundary.log", out)

    code, out = run([sys.executable, "tools/eval_report.py"], BACKEND)
    match = re.search(r"断言通过率 \| (\d+)/(\d+)", out)
    detail = f"断言 {match.group(1)}/{match.group(2)} 通过" if match else "解析失败"
    record("30 条场景评测", code, code == 0, detail, "eval.log", out)

    fp_path = backup / "fingerprint-report.md"
    code, out = run([sys.executable, "tools/fingerprint_report.py", "--out", str(fp_path)], BACKEND)
    record("Fingerprint 一致性", code, code == 0, "三项一致" if code == 0 else "存在不一致", "fingerprint.log", out)

    (backup / "commit.txt").write_text(
        f"commit={commit}\nbranch={branch}\ndirty={'yes' if dirty else 'no'}\n"
        f"time={datetime.now().isoformat(timespec='seconds')}\n",
        encoding="utf-8",
    )

    all_ok = all(item["ok"] for item in results)
    lines = [
        "# 最终回归报告",
        "",
        f"> 时间：{datetime.now():%Y-%m-%d %H:%M}　分支：`{branch}`　commit：`{commit}`",
        f"> 工作区：{'有未提交改动' if dirty else '干净'}",
        f"> 结论：**{'全部通过' if all_ok else '存在失败项'}**",
        "",
        "## 结果",
        "",
        "| 检查 | 结果 | 说明 | 原始日志 |",
        "|---|---|---|---|",
    ]
    for item in results:
        lines.append(
            f"| {item['name']} | {'PASS' if item['ok'] else 'FAIL'} | {item['detail']} | `{item['log']}` |"
        )
    lines += [
        "",
        "## 冻结记录（候选）",
        "",
        f"- 代码提交：`{commit}`",
        f"- 后端测试：{next((i['detail'] for i in results if i['name'] == '后端单元测试'), '-')}",
        f"- 桥测试：{next((i['detail'] for i in results if i['name'] == '桥单元测试'), '-')}",
        f"- 备份包：`dist/{backup.name}.tar.gz`",
        "",
        "> 11/15 功能冻结时只需重新运行本脚本，用新的 commit 覆盖此记录；不再新增功能。",
        "",
        "## 复现",
        "",
        "```bash",
        "python backend/tools/final_regression.py",
        "```",
        "",
    ]
    report = "\n".join(lines)
    (backup / "report.md").write_text(report, encoding="utf-8")
    (ROOT / "docs" / "29-final-regression.md").write_text(report, encoding="utf-8")

    archive = ROOT / "dist" / f"{backup.name}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(backup, arcname=backup.name)

    print(report)
    print(f"备份：{archive}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
