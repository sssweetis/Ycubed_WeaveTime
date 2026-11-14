"""把官方材料导入知识库：统一补齐“来源/更新时间/状态/核验人”。

用法（在仓库根目录）：
    python backend/tools/import_corpus.py ^
      --file D:\\材料\\2026-2027校历.md ^
      --name 校历 ^
      --origin "XX大学教务处 https://jwc.example.edu.cn/..." ^
      --updated 2026-11-13 ^
      --verifier 李丹阳

    # 课程规则同理：--name 课程规则 --origin "XX课程大纲 PDF 第 3 页"
    # 导入后重启服务（语料有进程内缓存），再跑 knowledge_audit.py 确认退出码 0。

支持 .md / .txt；UTF-8（含 BOM）或 GB18030 自动识别。
PDF/Word 请先另存为文本，避免把二进制写进语料。
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = ROOT / "backend" / "knowledge"
META_LINE = re.compile(r"^>\s*(来源|更新时间|状态|核验人)\s*[:：].*$", re.MULTILINE)
SAFE_NAME = re.compile(r"^[\w\u4e00-\u9fff-]{1,40}$")


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"无法识别编码（试过 UTF-8/GB18030）：{path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="导入官方语料并补齐来源字段")
    parser.add_argument("--file", required=True, help="源文件（.md/.txt）")
    parser.add_argument("--name", required=True, help="语料名，如 校历 / 课程规则 / 比赛规则")
    parser.add_argument("--origin", required=True, help="来源：学校/学院/官网 URL 或文件名+页码")
    parser.add_argument("--updated", required=True, help="更新时间 YYYY-MM-DD")
    parser.add_argument("--verifier", required=True, help="核验人姓名")
    parser.add_argument("--status", default="官方", choices=["官方", "已核验", "已核对"], help="默认 官方")
    parser.add_argument("--title", default="", help="文件内一级标题；默认用语料名")
    parser.add_argument("--force", action="store_true", help="允许覆盖已有同名文件")
    args = parser.parse_args()

    if not SAFE_NAME.match(args.name):
        print("语料名只能包含中文、字母、数字、下划线、短横线", file=sys.stderr)
        return 2

    try:
        updated = date.fromisoformat(args.updated)
    except ValueError:
        print("--updated 必须是 YYYY-MM-DD", file=sys.stderr)
        return 2

    origin = args.origin.strip()
    if any(word in origin for word in ("示例", "待替换", "未核验", "TODO")):
        print("来源里不能出现“示例/待替换/未核验/TODO”，请填真实来源", file=sys.stderr)
        return 2
    if not args.verifier.strip():
        print("核验人不能为空", file=sys.stderr)
        return 2

    source = Path(args.file)
    if not source.is_file():
        print(f"找不到源文件：{source}", file=sys.stderr)
        return 2
    if source.suffix.lower() not in (".md", ".txt"):
        print("只接受 .md / .txt；PDF/Word 请先转文本", file=sys.stderr)
        return 2

    target = KNOWLEDGE_DIR / f"{args.name}.md"
    if target.exists() and not args.force:
        print(f"已存在 {target}；确认要覆盖请加 --force", file=sys.stderr)
        return 2

    body = read_text(source)
    body = META_LINE.sub("", body).strip()
    body = re.sub(r"^#\s+.+\n+", "", body, count=1).strip()
    if not body:
        print("源文件正文为空", file=sys.stderr)
        return 2

    title = args.title.strip() or args.name
    header = "\n".join(
        [
            f"# {title}",
            "",
            f"> 来源：{origin}",
            f"> 更新时间：{updated.isoformat()}",
            f"> 状态：{args.status}",
            f"> 核验人：{args.verifier.strip()}",
            "",
        ]
    )
    target.write_text(header + "\n" + body + "\n", encoding="utf-8")

    print(f"已写入：{target}")
    print(f"  来源：{origin}")
    print(f"  更新时间：{updated.isoformat()}　状态：{args.status}　核验人：{args.verifier.strip()}")
    print("\n下一步：")
    print("  1) 重启服务（语料有进程内缓存）")
    print("  2) python backend/tools/knowledge_audit.py   # 期望退出码 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
