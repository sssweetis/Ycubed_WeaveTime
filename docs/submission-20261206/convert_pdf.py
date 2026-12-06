# -*- coding: utf-8 -*-
"""把本目录的 DOCX 批量转为 PDF（Windows + Microsoft Word）。

用法：
    python docs/submission-20261206/convert_pdf.py

说明：
- 每个 DOCX 使用独立的 Word 进程，避免单个文档异常拖死整批；
- 显式指定 Microsoft Print to PDF，避免默认 WPS PDF 虚拟打印机导致导出卡住；
- 只做格式转换，不修改 DOCX 内容。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

PS = r"""
$ErrorActionPreference = "Stop"
$docPath = "{docx}"
$pdfPath = "{pdf}"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {{
    try {{ $word.ActivePrinter = "Microsoft Print to PDF" }} catch {{ }}
    $doc = $word.Documents.Open($docPath, $false, $true)
    try {{
        $doc.ExportAsFixedFormat($pdfPath, 17)
    }} finally {{
        $doc.Close($false)
    }}
}} finally {{
    $word.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
}}
"""


def convert_one(docx: Path) -> bool:
    pdf = docx.with_suffix(".pdf")
    if pdf.exists():
        pdf.unlink()
    script = PS.format(docx=str(docx), pdf=str(pdf))
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "Get-Process WINWORD -ErrorAction SilentlyContinue | Stop-Process -Force"],
            capture_output=True,
        )
        print(f"timeout: {docx.name}", file=sys.stderr)
        return False
    if completed.returncode != 0 or not pdf.exists():
        sys.stderr.write(completed.stderr)
        print(f"failed: {docx.name}", file=sys.stderr)
        return False
    print("pdf:", pdf.stem, pdf.stat().st_size)
    return True


def main() -> int:
    failures = 0
    for docx in sorted(HERE.glob("*.docx")):
        if docx.name.startswith("~$"):
            continue
        if not convert_one(docx):
            failures += 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
