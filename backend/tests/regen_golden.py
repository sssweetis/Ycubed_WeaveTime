"""重新生成黄金快照（仅在“确认输出变化是有意为之”后运行）。

用法（在 backend/ 目录下）：
    python -m tests.regen_golden

生成物：tests/golden/<case_id>.json
规则：任何一次算法调整导致计划变化，测试会失败；确认变化符合预期后重新生成本快照，
      并在提交信息里写清“为什么输出变了”。
"""

from __future__ import annotations

import json
from pathlib import Path

from weavetime.models import ScheduleRequest
from weavetime.scheduler import schedule
from weavetime.timeutil import dumps_pretty

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


def main() -> None:
    cases = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]
    GOLDEN_DIR.mkdir(exist_ok=True)
    for case in cases:
        plan = schedule(ScheduleRequest.parse(case["request"])).to_dict()
        target = GOLDEN_DIR / f"{case['id']}.json"
        target.write_text(dumps_pretty(plan) + "\n", encoding="utf-8")
        print(f"已生成 {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
