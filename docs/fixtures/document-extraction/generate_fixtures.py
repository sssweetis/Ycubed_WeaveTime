from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / "sources"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
FONT = Path(r"C:\Windows\Fonts\msyh.ttc")


def html_document(title: str, body: str, image: str | None = None) -> str:
    image_tag = f'<img src="{image}" alt="scan" />' if image else ""
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<style>
@page {{ size: A4; margin: 18mm; }}
body {{ font-family: "Microsoft YaHei", sans-serif; color: #202124; font-size: 18px; line-height: 1.75; }}
h1 {{ font-size: 28px; margin-bottom: 8px; }}
h2 {{ font-size: 22px; margin-top: 22px; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 18px; }}
th, td {{ border: 1px solid #555; padding: 9px; text-align: left; }}
.meta {{ color: #555; margin-bottom: 20px; }}
.notice {{ margin-top: 24px; }}
img {{ width: 100%; max-height: 250mm; object-fit: contain; }}
</style>
</head>
<body>
{image_tag}
<h1>{title}</h1>
{body}
</body>
</html>'''


def write_html(name: str, title: str, body: str, image: str | None = None) -> Path:
    path = SOURCES / name
    path.write_text(html_document(title, body, image=image), encoding="utf-8")
    return path


def html_to_pdf(html_path: Path, pdf_path: Path) -> None:
    pdf_path.unlink(missing_ok=True)
    url = "file:///" + str(html_path).replace("\\", "/")
    result = subprocess.run(
        [
            str(CHROME),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-extensions",
            "--print-to-pdf-no-header",
            f"--print-to-pdf={pdf_path}",
            url,
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0 or not pdf_path.exists():
        raise RuntimeError(f"PDF generation failed for {html_path.name}: {result.stderr}")


def make_docx(path: Path) -> None:
    document_xml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:t>软件工程课程大纲（2026秋）</w:t></w:r></w:p>
    <w:p><w:r><w:t>发布日期：2026年11月18日</w:t></w:r></w:p>
    <w:p><w:r><w:t>以下考核安排来自课程组，请按截止时间完成。</w:t></w:r></w:p>
    <w:tbl>
      <w:tr>
        <w:tc><w:p><w:r><w:t>考核项</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>截止时间</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>说明</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>实验报告</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>2026-12-08 23:59</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>两人一组提交，预计需要4小时。</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>小组答辩</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>2026-12-15 14:00</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>每组15分钟，请提前准备演示PPT。</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>课程项目最终展示</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>2027-01-05 18:00</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>提交代码、演示视频和说明文档。</w:t></w:r></w:p></w:tc>
      </w:tr>
      <w:tr>
        <w:tc><w:p><w:r><w:t>每周阅读</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>每周一次</w:t></w:r></w:p></w:tc>
        <w:tc><w:p><w:r><w:t>完成指定论文阅读并记录笔记。</w:t></w:r></w:p></w:tc>
      </w:tr>
    </w:tbl>
  </w:body>
</w:document>'''
    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>'''
    relationships = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>'''
    path.unlink(missing_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", document_xml)


def make_scan_png(path: Path) -> None:
    image = Image.new("RGB", (1400, 1100), "white")
    draw = ImageDraw.Draw(image)
    font_title = ImageFont.truetype(str(FONT), 44)
    font_body = ImageFont.truetype(str(FONT), 30)
    lines = [
        ("“创新杯”比赛通知", font_title),
        ("发布日期：2026年11月25日", font_body),
        ("", font_body),
        ("1. 作品说明PDF：请在12月3日18:00前提交。", font_body),
        ("2. 演示视频：12月5日前上传，建议时长3—5分钟。", font_body),
        ("3. 线下答辩：12月12日下午2点开始。", font_body),
        ("", font_body),
        ("请各参赛队伍按要求准备材料。", font_body),
    ]
    y = 80
    for text, font in lines:
        draw.text((90, y), text, fill=(30, 30, 30), font=font)
        y += 76 if font is font_title else 62
    image.save(path, format="PNG")


def main() -> None:
    if not CHROME.exists():
        raise RuntimeError("Chrome not found; cannot generate PDF fixtures")
    if not FONT.exists():
        raise RuntimeError("Microsoft YaHei font not found; cannot generate scan fixture")

    case1 = write_html(
        "case-01-course-notice.html",
        "课程作业通知",
        '''<p class="meta">发布日期：2026年11月23日</p>
        <p>课程：高等数学</p>
        <div class="notice">
          <p>1. 第三章习题：请在11月28日23:59前提交，预计需要2小时。</p>
          <p>2. 英语听力训练：请在12月1日前完成，预计1小时。</p>
        </div>
        <p>请同学们按时完成。</p>''',
    )
    html_to_pdf(case1, ROOT / "case-01-course-notice.pdf")

    make_docx(ROOT / "case-02-course-syllabus.docx")

    scan_png = ROOT / "case-03-scanned-competition-notice.png"
    make_scan_png(scan_png)
    write_html(
        "case-03-scanned-competition-notice.html",
        "扫描件测试",
        "",
        image=scan_png.name,
    )
    Image.open(scan_png).convert("RGB").save(
        ROOT / "case-03-scanned-competition-notice.pdf",
        "PDF",
        resolution=150,
    )

    case4 = write_html(
        "case-04-social-practice-no-duration.html",
        "社会实践总结通知",
        '''<p class="meta">发布日期：2026年11月24日</p>
        <p>请于2026年12月5日23:59前提交社会实践总结。</p>
        <p>提交方式：课程平台。</p>''',
    )
    html_to_pdf(case4, ROOT / "case-04-social-practice-no-duration.pdf")

    case5 = write_html(
        "case-05-ambiguous-project-deadline.html",
        "创新项目中期检查通知",
        '''<p class="meta">发布日期：2026年11月20日</p>
        <p>请在下周五前提交创新项目中期报告，预计需要3小时。</p>
        <p>报告模板见课程群公告。</p>''',
    )
    html_to_pdf(case5, ROOT / "case-05-ambiguous-project-deadline.pdf")

    expected = {
        "version": 1,
        "principle": "附件解析只生成候选任务，用户确认前不得调用排程器或写入日历。",
        "cases": [
            {
                "id": "case-01",
                "file": "case-01-course-notice.pdf",
                "kind": "text_pdf",
                "expected_status": "parsed",
                "expected_tasks": [
                    {"title": "第三章习题", "deadline": "2026-11-28T23:59:00+08:00", "estimated_minutes": 120},
                    {"title": "英语听力训练", "deadline": "2026-12-01T23:59:00+08:00", "estimated_minutes": 60},
                ],
                "must_not_create": "不得把课程名称或发布日期识别成任务",
            },
            {
                "id": "case-02",
                "file": "case-02-course-syllabus.docx",
                "kind": "docx_table",
                "expected_status": "parsed",
                "expected_tasks": [
                    {"title": "实验报告", "deadline": "2026-12-08T23:59:00+08:00", "estimated_minutes": 240},
                    {"title": "小组答辩", "deadline": "2026-12-15T14:00:00+08:00", "estimated_minutes": None},
                    {"title": "课程项目最终展示", "deadline": "2027-01-05T18:00:00+08:00", "estimated_minutes": None},
                    {"title": "每周阅读", "deadline": None, "estimated_minutes": None, "recurrence": "weekly"},
                ],
                "must_not_create": "不得把表头、课程名或提交材料清单拆成额外任务",
            },
            {
                "id": "case-03",
                "file": "case-03-scanned-competition-notice.png",
                "alternate_file": "case-03-scanned-competition-notice.pdf",
                "kind": "scanned_image_pdf",
                "expected_status": "ocr_required",
                "expected_tasks": [
                    {"title": "提交作品说明PDF", "deadline": "2026-12-03T18:00:00+08:00"},
                    {"title": "上传演示视频", "deadline": "2026-12-05T23:59:00+08:00"},
                    {"title": "参加线下答辩", "deadline": "2026-12-12T14:00:00+08:00"},
                ],
                "must_not_create": "OCR 失败时必须明确提示，不能返回空结果并声称成功",
            },
            {
                "id": "case-04",
                "file": "case-04-social-practice-no-duration.pdf",
                "kind": "text_pdf_missing_duration",
                "expected_status": "parsed",
                "expected_tasks": [
                    {"title": "提交社会实践总结", "deadline": "2026-12-05T23:59:00+08:00", "estimated_minutes": None, "missing": ["duration"]},
                ],
                "must_not_create": "不得自动假设1小时并直接排程",
            },
            {
                "id": "case-05",
                "file": "case-05-ambiguous-project-deadline.pdf",
                "kind": "ambiguous_relative_date",
                "expected_status": "parsed_with_confirmation",
                "expected_tasks": [
                    {"title": "提交创新项目中期报告", "deadline_text": "下周五前", "resolved_deadline": "2026-11-27T23:59:00+08:00", "estimated_minutes": 180, "requires_confirmation": True},
                ],
                "must_not_create": "不得在未确认日期基准时静默写入日历",
            },
        ],
    }
    (ROOT / "expected-results.json").write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()