# -*- coding: utf-8 -*-
"""把本目录的 DOCX 批量转为 PDF（Windows 专用）。

实现说明：
- 直接用 Word 的 PDF 导出在本机可能被默认虚拟打印机（WPS PDF）卡住；
- 改为先用 Word 导出 XPS（ExportAsFixedFormat 18），再用 PyMuPDF 把 XPS 转成 PDF；
- 每个 DOCX 使用独立的 Word 进程，避免一个文档卡住拖死整批；
- 只做格式转换，不修改 DOCX 内容。

用法：
    python docs/submission-20261206/convert_pdf.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

PS = r"""
$ErrorActionPreference = "Stop"
$docPath = "{docx}"
$xpsPath = "{xps}"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {{
    $doc = $word.Documents.Open($docPath, $false, $true)
    try {{
        $doc.ExportAsFixedFormat($xpsPath, 18)
    }} finally {{
        $doc.Close($false)
    }}
}} finally {{
    $word.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
}}
"""


def _word_to_xps(docx: Path, xps: Path) -> bool:
    script = PS.format(docx=str(docx), xps=str(xps))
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
    if completed.returncode != 0 or not xps.exists():
        sys.stderr.write(completed.stderr)
        print(f"failed: {docx.name}", file=sys.stderr)
        return False
    return True


def main() -> int:
    try:
        import pymupdf
    except ImportError:  # 旧版 PyMuPDF 只提供 fitz
        import fitz as pymupdf  # type: ignore

    failures = 0
    for docx in sorted(HERE.glob("*.docx")):
        if docx.name.startswith("~$"):
            continue
        xps = docx.with_suffix(".xps")
        pdf = docx.with_suffix(".pdf")
        if xps.exists():
            xps.unlink()
        if not _word_to_xps(docx, xps):
            failures += 1
            continue
        try:
            with pymupdf.open(str(xps)) as doc:
                doc.save(str(pdf), garbage=3, deflate=True)
            xps.unlink()
            print("pdf:", pdf.stem, pdf.stat().st_size)
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"pdf convert failed: {docx.name}: {exc}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
