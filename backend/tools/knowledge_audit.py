"""知识库语料审计：检查来源、更新时间与核验状态。

用法：
    cd backend
    python tools/knowledge_audit.py

退出码：0 = 全部已核验；1 = 存在示例/未核验语料（冻结前必须清零）。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weavetime.knowledge import stats


def main() -> int:
    info = stats()
    print(f"语料文件：{info['source_count']} 个，片段：{info['chunk_count']} 条\n")
    print(f"{'文件':<20}{'状态':<12}{'更新时间':<14}{'核验':<6}来源")
    print("-" * 96)
    for item in info["sources"]:
        mark = "是" if item["verified"] else "否"
        print(f"{item['source']:<20}{item['status']:<12}{item['updated_at'] or '-':<14}{mark:<6}{item['origin']}")
    print("-" * 96)
    if info["all_verified"]:
        print("结论：全部语料已核验，可用于正式材料。")
        return 0
    print("结论：存在示例/未核验语料。")
    print("处理：替换为官方材料，并在文件头补齐")
    print("      > 来源：<学校/学院/官网>")
    print("      > 更新时间：YYYY-MM-DD")
    print("      > 状态：官方")
    print("      > 核验人：<姓名>")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
