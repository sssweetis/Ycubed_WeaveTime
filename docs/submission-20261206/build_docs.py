# -*- coding: utf-8 -*-
"""生成初赛技术材料 DOCX（随后用 Word COM 转 PDF）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
EVID = ROOT / "docs" / "evidence" / "agentarts-20261206"
ARCH = OUT / "assets" / "architecture.png"

BLUE = RGBColor(0x1D, 0x4E, 0xD8)
DARK = RGBColor(0x0F, 0x17, 0x2A)
GRAY = RGBColor(0x47, 0x55, 0x69)
RED = RGBColor(0xB9, 0x1C, 0x1C)
GREEN = RGBColor(0x04, 0x78, 0x57)


def setup(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.9)
    section.left_margin = Cm(2.1)
    section.right_margin = Cm(2.0)
    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = DARK
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.25
    # footer
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("织时 WeaveTime · 初赛技术材料 · 2026-12-06")
    run.font.name = "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)


def landscape(doc: Document) -> None:
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width


def add_title(doc: Document, title: str, subtitle: str = "", meta: str = "") -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(title)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(22)
    r.bold = True
    r.font.color.rgb = DARK
    if subtitle:
        p2 = doc.add_paragraph()
        p2.paragraph_format.space_after = Pt(2)
        r2 = p2.add_run(subtitle)
        r2.font.size = Pt(11)
        r2.font.color.rgb = GRAY
    if meta:
        p3 = doc.add_paragraph()
        p3.paragraph_format.space_after = Pt(8)
        r3 = p3.add_run(meta)
        r3.font.size = Pt(9)
        r3.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)


def h1(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(15)
    r.bold = True
    r.font.color.rgb = BLUE
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "BFDBFE")
    pBdr.append(bottom)
    pPr.append(pBdr)


def h2(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(12)
    r.bold = True
    r.font.color.rgb = RGBColor(0x0F, 0x3D, 0x7A)


def para(doc: Document, text: str, *, bold: bool = False, color: RGBColor | None = None, size: float = 10.5) -> None:
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(size)
    r.bold = bold
    if color is not None:
        r.font.color.rgb = color


def bullet(doc: Document, text: str, level: int = 0) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent = Cm(0.7 + level * 0.5)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(text)
    r.font.name = "Microsoft YaHei"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.size = Pt(10)


def shade(cell, color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None, font_size: float = 8.8) -> None:
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    hdr = t.rows[0].cells
    for i, text in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(font_size)
        r.font.name = "Microsoft YaHei"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        shade(hdr[i], "DBEAFE")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, text in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            r = p.add_run(str(text))
            r.font.size = Pt(font_size)
            r.font.name = "Microsoft YaHei"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            if ri % 2 == 1:
                shade(cells[i], "F8FAFC")
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def code(doc: Document, text: str) -> None:
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    cell = t.rows[0].cells[0]
    cell.text = ""
    shade(cell, "0F172A")
    p = cell.paragraphs[0]
    for i, line in enumerate(text.splitlines()):
        if i:
            p.add_run().add_break()
        r = p.add_run(line)
        r.font.name = "Consolas"
        r.font.size = Pt(8.2)
        r.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def note(doc: Document, text: str, color: RGBColor = GRAY) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.2)
    r = p.add_run(text)
    r.font.size = Pt(9)
    r.font.color.rgb = color
    r.italic = True


def image(doc: Document, path: Path, caption: str, width_in: float = 6.35) -> None:
    if not path.exists():
        note(doc, f"[缺图] {path.name}")
        return
    # 防止竖长截图按固定宽度插入后超过页面高度。
    try:
        from docx.image.image import Image as DocxImage

        info = DocxImage.from_file(str(path))
        max_height_in = 6.0
        height_in = width_in * info.px_height / info.px_width
        if height_in > max_height_in:
            width_in = max_height_in * info.px_width / info.px_height
    except Exception:
        pass
    doc.add_picture(str(path), width=Inches(width_in))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(caption)
    r.font.size = Pt(8.5)
    r.font.color.rgb = GRAY


def page_break(doc: Document) -> None:
    doc.add_page_break()


def evidence_image(doc: Document, name: str, caption: str, width_in: float = 9.2, new_page: bool = True) -> None:
    path = EVID / name
    if not path.exists():
        path = EVID / name.replace(".png", "-crop.png")
    if new_page:
        page_break(doc)
    image(doc, path, caption, width_in)


def build_intro() -> None:
    doc = Document()
    setup(doc)
    add_title(
        doc,
        "织时 WeaveTime",
        "面向大学生与课程项目小组的日程规划 Agent",
        "第十一届华为 ICT 大赛中国创新赛 · 赛题 2（AgentArts）· 作品介绍技术部分\n"
        "版本：2026-12-06　技术负责人：李丹阳　团队：Ycubed（最终队名/成员/指导老师以方可圆汇总版为准）",
    )
    note(doc, "最新实测（2026-12-06）：本地回归全部通过；MaaS Key 直连 200；Runtime Invocation 短调用返回 OK；但排程 Skill 未在当前运行时加载（Skill not found: weavetime-schedule-v2），控制台与 API 均显示 v13、没有 v14；Playground 平台已知 Bug（工单 TS202612036HEWY7E6OW3U / BUG2026112604923）未修复。线上仍 local。不能写成 AgentArts 端到端全部通过。", RED)

    h1(doc, "1. 一句话价值")
    para(doc, "把课程、DDL、会议、通知和个人目标编织成一份可执行的周计划；遇到变化时，不是推倒重来，而是在不破坏硬约束的前提下做最小调整。", bold=True, size=12)
    para(doc, "WeaveTime 不是普通日历，也不是只会聊天的助手。它把“理解用户意图”和“计算时间安排”拆开：大模型负责理解、追问和解释，确定性代码负责排程、校验和写入。这样既能自然交互，又能保证计划不冲突、可解释、可确认。")

    h1(doc, "2. 作品简介")
    para(doc, "WeaveTime（织时）面向大学生、课程项目小组和竞赛团队。用户把课程、实验报告、竞赛截止时间、社团活动和个人约束用自然语言说出来，Agent 会主动补齐缺失信息，把任务拆到具体日期和时间段，给出带理由和依据的一周计划；用户确认后才写入日历。")
    table(doc, ["能力", "具体表现"], [
        ["会协商", "缺少任务名、时长或日期时主动追问，不擅自假设；信息不全不排程。"],
        ["会守约束", "区分硬约束（上课、考试、截止时间）和软偏好（运动、休息、专注时段），由代码校验。"],
        ["会解释", "每个时间块带 reason、evidence、confidence；冲突和未排项如实返回。"],
        ["会调整", "中断、超时或新增任务时，尽量保留原计划，做最小改动重规划。"],
        ["会复盘", "记录任务完成情况，为下一次排程提供真实执行数据。"],
    ], widths=[3.0, 13.5])

    h1(doc, "3. 用户痛点与应用场景")
    h2(doc, "3.1 用户痛点")
    for text in [
        "任务散落在聊天记录、日历、备忘录和课程通知里，截止时间分散，容易漏项。",
        "只知道“要做什么”，不知道“每天具体做什么”；普通日历不处理预计耗时、任务依赖和每日负荷。",
        "临时开会、任务超时或身体状态变化后，原计划难以继续执行，往往只能推倒重来。",
        "大模型直接生成的时间表可能冲突、超负荷或编造时间块，且难以解释。",
        "课程通知、PDF、DOCX、扫描件里的任务需要手工抄写，耗时且容易错。",
    ]:
        bullet(doc, text)
    h2(doc, "3.2 典型场景")
    table(doc, ["场景", "用户输入", "Agent 输出"], [
        ["课程/实验报告", "“周五前交实验报告，预计 4 小时”", "补齐截止时间后给出分块计划；确认前不写日历。"],
        ["竞赛/项目小组", "“本周要完成初赛材料，周三晚上有组会”", "把组会作为固定事件，任务避开会议和硬约束。"],
        ["考试周", "“下周有三门考试，每天最多学 6 小时”", "按优先级和每日负荷拆分复习任务，标记未排项。"],
        ["文档转任务", "上传课程通知 PDF / DOCX / 扫描图片", "抽取候选任务；缺时长或截止模糊时先追问，不直接写库。"],
        ["中断与重规划", "“今晚临时开会，原计划往后挪”", "保留已完成/硬约束，最小改动调整其余时间块。"],
    ], widths=[3.0, 6.5, 7.0])

    h1(doc, "4. Agent 场景定义与编排思路")
    h2(doc, "4.1 Agent 边界")
    para(doc, "WeaveTime 的 Agent 不是“通用聊天机器人”，而是有明确工具边界和执行约束的日程规划 Agent：")
    for text in [
        "输入：自然语言、课程/竞赛通知、日历与任务；输出：澄清问题、计划草案、协商选项或确认结果。",
        "模型只做意图理解、槽位抽取、解释生成；时间计算、冲突检测、依赖校验和写入由确定性代码完成。",
        "任何写入都必须经过 proposal → 用户确认 → 再校验 → 原子写入，模型不能直接改日历。",
        "信息不足时只进入 clarification；排不下时进入 negotiation，不包装成 500/422。",
        "同一会话内任务隔离；排程只读当前会话任务，不读全局日历，避免串数据。",
    ]:
        bullet(doc, text)

    h2(doc, "4.2 编排流程")
    code(doc, """用户输入（自然语言 / 文档 / 日历）
  → 意图识别 + 槽位抽取（任务名、时长、截止、固定事件、偏好）
  → 信息不足？ → clarification（只保存草稿，不排程、不写库）
  → 信息完整？ → 任务分解 → 确定性排程 → 冲突/依赖/负荷校验
  → 能排下？ → proposal（schedule_draft + validation_result，不写库）
  → 排不下？ → negotiation（requested/scheduled/unscheduled + 可协商选项）
  → 用户确认 → /api/chat/confirm 再校验 → 原子写入任务与计划 → confirmed
  → 进度更新 / 中断 → 最小改动重规划 → 周末复盘""")

    h2(doc, "4.3 四种返回类型")
    table(doc, ["type", "触发", "是否写任务/计划"], [
        ["clarification", "缺任务名、时长、日期，或非任务输入", "否"],
        ["proposal", "信息齐全，已排好草案；带 proposal_id/version/expires_at", "否"],
        ["negotiation", "排不下（如明天前 20 小时），给可协商选项", "否"],
        ["confirmed", "确认接口且校验通过", "是（原子写）"],
    ], widths=[3.0, 11.5, 3.5])

    h1(doc, "5. 工作流架构")
    para(doc, "整体采用“前端工作台 + 后端 API + 确定性排程/校验 + AgentArts 运行时 + 桥接 + 知识库”的分层结构。")
    image(doc, ARCH, "图 1　WeaveTime Agent 工作流架构（2026-12-06）", 6.5)
    table(doc, ["层", "组件", "职责"], [
        ["交互层", "React 19 + TypeScript + Vite + Ant Design", "首页、对话、周计划、解释区、任务清单、日历。"],
        ["API 层", "Python 标准库 HTTP 服务", "/api/chat、/api/plan、/api/calendar、/api/attachments/parse 等。"],
        ["编排层", "Intent Router + SessionState + SlotFilling", "意图识别、槽位补齐、四种返回类型、proposal 生命周期。"],
        ["计算层", "Scheduler + Validator", "硬/软约束、依赖、每日负荷、冲突检测、最小改动重规划。"],
        ["存储层", "store.json / sessions.json", "任务、日历、计划、会话与草稿；确认时原子写。"],
        ["AgentArts", "Managed Agent 运行时 + GLM-5.3 + Skill", "自然语言理解、工具/Skill 调用、解释生成。"],
        ["桥接", "bridge /plan + WebSocket E2A", "后端 proxy 模式与 AgentArts 运行时之间的适配；保留 /plan 契约。"],
        ["知识库", "校历 / 课程规则 / 竞赛官方说明", "按需检索，返回 source + snippet_id；不把知识库当排程器。"],
    ], widths=[2.2, 6.5, 8.0])

    h2(doc, "5.1 local 与 proxy 两种模式")
    para(doc, "后端保留 local 兜底：没有 AgentArts 凭据或上游不可用时，仍可用本地确定性排程完成演示与回归。proxy 模式通过桥接调用 AgentArts；两种模式共用同一套 /plan 契约和校验器，前端不需要改接口。")
    h2(doc, "5.2 AgentArts 真实调用路径（当前实现）")
    para(doc, "当前运行时是 JiuwenClaw/OfficeClaw 镜像，不是高代码 HTTP Runtime。实测 HTTP /invocations 返回 No entrypoint defined，HTTP /invocations/v1/chat/completions 不存在；真正可用的是 WebSocket /runtimes/{name}/ws 的 E2A chat.send。桥接已按最小 Header 的 IAM V11 签名实现 WebSocket 客户端，并保留 /plan 对外契约。")
    note(doc, "这一点已在 docs/54-agentarts-http-bridge.md 与证据目录中记录；不能把 HTTP /invocations 写成已验证成功。")

    h1(doc, "6. 模型与资产选择")
    table(doc, ["资产", "选择", "理由"], [
        ["模型", "华为云 MaaS GLM-5.3", "中文理解与工具调用能力较好；通过 MaaS 统一接入，便于成本与配额管理。"],
        ["Agent 运行时", "AgentArts Managed Agent", "托管运行时、IAM 入站、Skill/工具编排、日志与指标。"],
        ["Skill", "weavetime-schedule-v2", "把排程服务封装为 Agent 可调用能力；设计目标已确认，但当前运行时未发现该 Skill，需队长确认绑定/版本"],
        ["确定性排程", "自研 Python Scheduler + Validator", "时间计算不让模型猜；硬约束、依赖、负荷、冲突可复现。"],
        ["前端", "React 19 + TypeScript + Vite + Ant Design", "快速构建对话、周计划、解释区与任务清单。"],
        ["知识库", "3 份校内/竞赛官方材料", "校历、课程规则、竞赛说明；按需检索并带来源。"],
    ], widths=[2.4, 5.8, 8.5])
    para(doc, "选择原则：让模型做它擅长的“理解和表达”，让代码做它擅长的“计算和校验”。模型输出必须落到契约 v1；没有契约 JSON 时标记 not_run，不伪造计划。")

    h1(doc, "7. AgentArts 配置、工具/Skill/知识库")
    h2(doc, "7.1 当前配置（2026-12-06 实测）")
    table(doc, ["项目", "当前值", "状态"], [
        ["运行时", "managed-weavetime-planner-v0（ID 203f13e3-…）", "配置完成"],
        ["区域 / 工作空间", "cn-southwest-2 / default", "配置完成"],
        ["控制面版本", "latest_version = v13；版本列表 v1–v13，没有 v14", "v14 未证实"],
        ["访问域名", "defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com", "配置完成"],
        ["入站认证", "IAM（agent identity，最小 Header 签名）", "已打通（短调用 200/OK）"],
        ["模型", "GLM-5.3，MaaS OpenAI 兼容接口", "直连 200"],
        ["Agent", "weavetime-planner-v0，系统提示词 3547 字符", "配置存在"],
        ["Skill", "weavetime-schedule-v2（skill_id d90a8ea0-…）", "运行时未发现"],
        ["允许工具", "allowed_tools = []", "当前仅 Skill 路径"],
        ["访问方式", "Latest -> v13（实测）", "v14 未证实"],
    ], widths=[3.0, 9.8, 3.2])
    h2(doc, "7.2 工具 / Skill / 知识库")
    table(doc, ["能力", "入口", "说明"], [
        ["排程工具", "POST /v1/schedule", "任务 + 事件 + 约束 → plan（blocks/unscheduled/issues/summary）。"],
        ["校验工具", "POST /v1/validate", "只校验 blocks，不排程；返回 valid/errors/warnings。"],
        ["知识库", "POST /v1/knowledge/search", "按需检索校历/课程规则/竞赛说明，返回 source + snippet_id。"],
        ["统一计划", "POST /api/plan", "契约 v1；local 或 proxy；前端与 Agent 共用。"],
        ["对话", "POST /api/chat", "clarification / proposal / negotiation / confirmed 四态。"],
        ["确认", "POST /api/chat/confirm", "再校验后原子写入；失败 409/410。"],
        ["日历", "GET /api/calendar", "按周读取事件、任务、计划提交状态。"],
        ["桥接", "POST /plan", "后端 proxy 模式调用 AgentArts；内部 WebSocket E2A。"],
    ], widths=[2.4, 5.6, 8.6])
    para(doc, "实测结果：Runtime Invocation 的 IAM 鉴权与模型调用已经打通，“只回复 OK”返回 assistant_message=OK；但排程请求的 skill_tool 返回 Skill not found: weavetime-schedule-v2，说明 Skill 尚未在当前实际运行的 v13 上生效。控制面仍为 v13、没有 v14，与队长同步的 Latest -> v14 不一致；需要队长确认运行时/工作空间，并补 v14 与 Latest 的截图。")

    h1(doc, "8. 当前 AgentArts 实测状态、阻塞项与工单证据")
    para(doc, "本节只写 2026-12-06 16:xx 的实际实测结果，并把队长同步单独标注为“待确认/待补截图”。历史 14:27 快照已统一移到证据目录 historical/，不作为当前结论。")
    table(doc, ["检查项", "实测结果", "证据"], [
        ["MaaS Key", "直连 HTTP 200，GLM-5.3 返回 OK；CSMS maas-key 状态 ENABLED。", "current/03"],
        ["Runtime Invocation（模型调用）", "WebSocket E2A chat.send 返回 200/OK，鉴权链路已打通。", "current/01"],
        ["排程 Skill", "skill_tool 返回 Skill not found: weavetime-schedule-v2；schedule_draft=[]，written=false。", "current/02"],
        ["v14 / Latest", "控制台与 API 均显示 v13，版本列表 v1–v13，没有 v14；队长同步的 v14 未证实。", "current/04、06、07"],
        ["ECS / 网站", "2026-12-06 本机已复测：首页可达，真实模式完成“输入→方案→确认→周计划”；线上后端为 local，不是 AgentArts proxy。", "current/12~15"],
        ["Playground", "仍卡住；新建最小智能体也能复现；平台已知 Bug，工单 TS202612036HEWY7E6OW3U / BUG2026112604923，未修复。", "current/10、11"],
        ["历史 ToolOutput / 用量", "2026-12-02 plan.blocks；2026-12-03 24,686/292、25,425/147；仅作历史成功证据。", "historical/a06、a07"],
        ["当前线上", "继续 local；不切 proxy；不改网站；不删 Agent/运行时/Skill；保留桥接代码和分支。", "队长要求"],
    ], widths=[3.4, 9.4, 3.2])
    note(doc, "统一口径：本地回归全部通过；MaaS 与 Runtime Invocation 模型调用已打通；排程 Skill 未在当前运行时加载，控制台与 API 均无 v14；Playground 平台 Bug 未修复；线上仍 local。不能写成“AgentArts 端到端全部通过”。", RED)
    para(doc, "诊断经验保留在 docs/54 与 historical/：401 来自签名 Header 多带字段、HTTP /invocations 无 entrypoint、WebSocket E2A 可用、Key 冻结时的 401 表现。")

    h1(doc, "9. 效果验证与量化指标")
    para(doc, "以下数字来自 2026-12-06 最终版本的真实回归（commit f78b65a），不是手工固定的旧数字。")
    table(doc, ["检查项", "结果", "说明"], [
        ["后端单元测试", "292 个用例通过", "backend/tests，2026-12-06"],
        ["桥接测试", "32 个用例通过", "HTTP + WebSocket + /plan 集成"],
        ["本地全链路 E2E", "13/13 通过", "健康、日历、排程、确认、错误码等"],
        ["边界场景", "20/20 通过", "冲突、依赖、负荷、非法输入等"],
        ["30 条场景评测", "30/30 断言通过", "自然语言、删除、消息、文档等"],
        ["Fingerprint 一致性", "三项一致", "同输入同计划"],
        ["附件解析", "28 个用例通过", "PDF/DOCX/TXT/图片/OCR/坏文件/超限"],
        ["proxy 端到端", "11 个用例通过", "转发、错误映射、超时、坏 JSON"],
    ], widths=[4.0, 4.5, 8.0])
    para(doc, "2026-12-06 实测：MaaS Key 直连 200；Runtime Invocation 短调用返回 OK；排程调用因 Skill not found 未产生端到端 plan，因此本轮没有新的排程时延/用量数字。历史调用数据只作参考：短调用 4.98s（25,425 input / 147 output），常规调用 9.19s（24,686 / 292），长推理调用 76.48s（81,007 / 4,086 / cache 54,848）。")
    para(doc, "网站侧历史 v3 证据：B-05（2 个 PDF 候选）与 B-06（3 个扫描 OCR 候选）在公网版本通过，截止时间正常、未确认前未写日历；截图见 docs/evidence/v3-20261129。2026-12-06 本机已复测当前线上：首页可达，真实模式完成“明天下午三点开会一小时 → 方案 → 确认 → 周计划”，12-07 15:00–16:00 已写入；当前线上后端 health 显示 planApi.mode=local，因此这是本地确定性排程，不是 AgentArts proxy。截图见 current/12~15。")

    h1(doc, "10. 安全、成本、局限与后续规划")
    h2(doc, "10.1 安全")
    for text in [
        "仓库不保存 AK/SK、API Key、工具令牌；真实凭据只在本机环境变量中，文档与截图脱敏。",
        "写入前必须用户确认；确认接口再校验一次，失败 409/410，不静默改历史。",
        "任务与会话按 session_id 隔离；排程只读当前会话任务，避免串数据。",
        "输入做字段、日期、时长、附件类型/大小校验；坏 JSON、超限、冲突都返回明确错误码。",
        "公开仓库只使用脱敏演示数据；知识库材料为校内/竞赛公开材料。",
    ]:
        bullet(doc, text)
    h2(doc, "10.2 成本")
    for text in [
        "模型调用是主要成本：短调用约 2.5 万 input tokens、百级 output；长推理会显著放大（历史 8.1 万 input / 4,086 output）。",
        "成本控制：确定性排程不消耗模型 token；短提示 + 关闭不必要推理；只调用一次工具；缓存与上下文压缩；local 兜底避免无效上游调用。",
        "AgentArts 运行时、DEW 凭据、MaaS、LTS/AOM 按实际使用计费；初赛演示只做必要短调用，不批量压测。",
    ]:
        bullet(doc, text)
    h2(doc, "10.3 局限")
    for text in [
        "当前 AgentArts 平台侧：MaaS 与 Runtime Invocation 模型调用已打通；排程 Skill 未在当前运行时加载；控制台与 API 均显示 v13、没有 v14；Playground 已知 Bug（工单 TS202612036HEWY7E6OW3U / BUG2026112604923，未修复）。网站已可访问并完成 local 模式主流程，但线上后端仍为 local，未走 AgentArts proxy。",
        "模型仍可能产生长推理或非契约输出；代码会标记 not_run，不伪造计划，但交互时延会受影响。",
        "知识库目前是 3 份材料的轻量 RAG，覆盖校历、课程规则和竞赛说明，不等同于完整校园知识库。",
        "当前以单用户/单会话为主，多用户协作、跨设备同步和真实日历 OAuth 还未纳入本轮范围。",
        "排程目标是“可执行、可校验”，不是“数学最优”；在极端约束下会返回未排项和协商选项。",
    ]:
        bullet(doc, text)
    h2(doc, "10.4 后续规划")
    for text in [
        "平台验证：先让队长确认 v14/工作空间与 Skill 绑定，使运行时能发现 weavetime-schedule-v2；再用 Runtime Invocation 测“明天下午三点开会一小时”、ToolOutput 只出现一次，随后验证 /plan 与 /api/chat 的真实排程结果；Playground Bug 修复前不切 proxy。",
        "端到端：local 模式的网站主流程已在本机复测通过；AgentArts 真实排程 → 桥 /plan → 后端 /api/chat → 任务清单/日历同步，仍需等 Skill 在当前运行时生效后再验证。",
        "成本与体验：关闭不必要推理、压缩系统提示词、优化工具返回、补充 latency/token 看板。",
        "能力：扩大知识库、支持更多文档类型与 OCR、增加多用户协作和真实日历同步。",
        "材料：按方可圆的 Word 模板替换本章节格式，补齐团队信息、合照和最终作品名称/应用领域。",
    ]:
        bullet(doc, text)

    h1(doc, "附录：证据与复现")
    para(doc, "最终回归：python backend/tools/final_regression.py；证据目录：docs/evidence/agentarts-20261206/；接口与状态说明：docs/54-agentarts-http-bridge.md。")
    note(doc, "本材料中的“通过”仅指对应检查项；本地回归与 MaaS/短调用通过，排程 Skill 未加载、v14 未证实；Playground Bug 未修复，线上仍 local。")
    doc.save(OUT / "01-作品介绍-技术部分.docx")


def build_regression() -> None:
    doc = Document()
    setup(doc)
    add_title(doc, "最终回归与效果指标", "织时 WeaveTime · 初赛技术材料",
              "版本：2026-12-06　代码 commit：f78b65a　分支：feat/agentarts-http-bridge\n"
              "原则：使用最终版本真实结果，不手工固定旧数字；本地通过 ≠ AgentArts 平台全部通过")
    h1(doc, "1. 结论摘要")
    table(doc, ["范围", "结论", "说明"], [
        ["后端单元测试", "PASS", "292 个用例，2026-12-06 最终回归"],
        ["桥接测试", "PASS", "32 个用例（HTTP/WS/集成）"],
        ["本地全链路 E2E", "PASS", "13/13 路径"],
        ["边界场景", "PASS", "20/20"],
        ["30 条场景评测", "PASS", "30/30 断言"],
        ["Fingerprint 一致性", "PASS", "三项一致"],
        ["附件解析", "PASS", "28 个用例"],
        ["proxy 端到端", "PASS", "11 个用例"],
        ["AgentArts 平台", "部分通过", "MaaS 直连 200；Runtime Invocation 短调用 200/OK；排程 Skill 未加载（v13 上 Skill not found）"],
        ["v14 / Latest", "未证实", "控制台与 API 均为 v13，版本 v1–v13，没有 v14"],
        ["网站主流程", "local 模式通过", "2026-12-06 本机复测：首页→真实模式方案→确认→周计划；线上后端 planApi.mode=local，未走 AgentArts proxy"],
    ], widths=[4.2, 3.4, 9.0])
    note(doc, "最终口径是：“本地回归全部通过；MaaS 与 Runtime Invocation 模型调用已打通；排程 Skill 未在当前运行时加载，v14 未证实；网站 local 主流程通过但未走 AgentArts proxy；Playground 已知 Bug 未修复；线上仍 local。”不能写成端到端全部通过。", RED)

    h1(doc, "2. 后端单元测试")
    para(doc, "命令：cd backend && python -m unittest discover -s tests -t .")
    para(doc, "结果：Ran 292 tests，OK。覆盖排程、校验、日历、对话、附件、会话、稳定性、边界、proxy 等。原始日志见 dist/regression-20261206-f78b65a/backend-tests.log。")
    h1(doc, "3. 桥接测试")
    para(doc, "命令：cd bridge && python -m unittest discover -s tests -t .")
    para(doc, "结果：Ran 32 tests，OK。覆盖 HTTP Runtime 客户端、Managed Agent SSE、WebSocket E2A 帧解析、/plan 集成、401 脱敏、坏 JSON 不假成功、失败回滚。")
    h1(doc, "4. 本地全链路 E2E")
    para(doc, "命令：cd backend && python tools/local_e2e.py")
    para(doc, "结果：13 项通过 / 0 失败。覆盖健康检查、日历读取/新增、排程、重复调用指纹一致、计划提交、回读、任务状态、令牌 401/200、字段错误 400、非法计划 422、未知路径 404。")
    h1(doc, "5. 边界场景")
    para(doc, "命令：cd backend && python tools/boundary_report.py")
    para(doc, "结果：20/20 通过。覆盖冲突、依赖、每日负荷、截止过期、非法输入、未排项、协商选项等。")
    h1(doc, "6. 30 条场景评测")
    para(doc, "命令：cd backend && python tools/eval_report.py")
    para(doc, "结果：30/30 断言通过。覆盖自然语言、删除、消息修改、文档转任务、确认前不写库等。")
    h1(doc, "7. Fingerprint 一致性")
    para(doc, "命令：cd backend && python tools/fingerprint_report.py")
    para(doc, "结果：三项一致。同输入同计划，输入顺序不影响结果，计划中不含时间/随机字段。")
    h1(doc, "8. 附件解析验证")
    para(doc, "命令：cd backend && python -m unittest tests.test_chat_attachment -v")
    table(doc, ["能力", "结果", "说明"], [
        ["TXT / Base64", "PASS", "纯文本与 base64 二进制。"],
        ["DOCX", "PASS", "段落、表格；表格不泄漏 XML。"],
        ["PDF", "PASS", "文本 PDF；扫描件标记 OCR 需求。"],
        ["图片", "PASS", "读取元数据；需要 OCR 时不伪造任务。"],
        ["缺时长", "PASS", "候选任务保留 estimated_minutes=null，等待确认。"],
        ["模糊截止", "PASS", "不猜测，返回澄清。"],
        ["坏文件 / 超限", "PASS", "422 / 413，不写库。"],
        ["确认前不写", "PASS", "候选只返回，不写任务/日历。"],
    ], widths=[3.3, 2.6, 10.7])
    h1(doc, "9. Proxy 端到端")
    para(doc, "命令：cd backend && python -m unittest tests.test_proxy_e2e -v")
    para(doc, "结果：11 个用例通过。覆盖转发与返回、Authorization 透传、health 模式、上游 500→502、401/429 不误导、token 不回显、坏 JSON/缺字段→502、不可达/缺 URL/超时→503。")
    h1(doc, "10. 网站主流程验证")
    para(doc, "2026-12-06 本机已复测当前线上 1.95.90.149：")
    for text in [
        "首页可达，默认 Mock 演示模式；截图 current/12。",
        "切换到“真实”模式，输入“明天下午三点开会一小时”，返回 12-07 15:00–16:00 的方案并等待确认；截图 current/13。",
        "点击“确认方案”后，提示“已确认并写入日历”；截图 current/14。",
        "本周计划显示 12-07 15:00–16:00「开会」已写入；截图 current/15。",
        "注意：线上后端 health 显示 planApi.mode=local，本次写入走本地确定性排程，不是 AgentArts proxy；不能据此写成 AgentArts 端到端通过。",
    ]:
        bullet(doc, text)
    para(doc, "历史 v3 公网版本证据：B-05（2 个 PDF 候选）与 B-06（3 个扫描 OCR 候选），截止时间正常、未确认前未写日历；截图见 docs/evidence/v3-20261129。")
    note(doc, "local 主流程已通过；AgentArts proxy 链路仍受 Skill 未加载阻塞，两者必须分开表述。", RED)
    h1(doc, "11. AgentArts 当前实测状态（2026-12-06）")
    table(doc, ["检查项", "当前结果", "说明"], [
        ["MaaS Key", "直连 MaaS HTTP 200", "CSMS maas-key 状态 ENABLED；GLM-5.3 返回 OK"],
        ["Runtime Invocation（模型）", "200 / OK", "WebSocket E2A chat.send；最小 IAM Header 签名"],
        ["Skill", "未通过", "skill_tool 返回 Skill not found: weavetime-schedule-v2"],
        ["运行时", "latest_version = v13", "控制台与 API 均为 v13（版本列表 v1–v13），没有 v14"],
        ["ECS / 网站", ":22 可连接；:80 200；:8000/healthz 200", "队长确认恢复；本诊断机网络路径超时，未复测"],
        ["Playground", "平台已知 Bug；工单 TS202612036HEWY7E6OW3U / BUG2026112604923", "新建最小智能体也复现；当前未修复"],
        ["Runtime Invocation（排程）", "未通过", "schedule_draft=[]；written=false；/plan 与 /api/chat 只验证了安全失败"],
        ["线上模式", "local", "不切 proxy；不改网站；不删 Agent/运行时/Skill"],
    ], widths=[3.4, 7.0, 5.8])
    h1(doc, "12. 复现命令")
    code(doc, """cd D:\\huawei-ict\\Ycubed_WeaveTime
python backend\\tools\\final_regression.py
cd backend && python -m unittest tests.test_chat_attachment -v
cd backend && python -m unittest tests.test_proxy_e2e -v
cd bridge && python -m unittest discover -s tests -t .""")
    para(doc, "原始日志：dist/regression-20261206-f78b65a/（backend-tests.log、bridge-tests.log、local-e2e.log、boundary.log、eval.log、fingerprint.log）。")
    doc.save(OUT / "02-最终回归与效果指标.docx")


def build_api() -> None:
    doc = Document()
    setup(doc)
    add_title(doc, "接口说明", "织时 WeaveTime · 初赛技术材料",
              "版本：2026-12-06　状态：接口冻结，不再新增接口/功能\n"
              "范围：后端 HTTP API、/plan 契约、桥/AgentArts 调用边界")
    h1(doc, "1. 通用规则")
    for text in [
        "时区：Asia/Shanghai；服务端真实日期为准，不接受客户端伪造“今天”。",
        "week_start：未传时使用真实当天所在周的周一；显式传入归一到该周周一，并返回 week_start_source。",
        "认证：/v1/* 工具接口需要 X-WeaveTime-Token 或 Authorization: Bearer；/api/* 供前端使用。",
        "错误格式：{error: {code, message, details?}}；上游 401/403/429 一律映射 502，避免误导。",
        "写入：任何任务/计划写入都必须经 proposal → 用户确认 → 再校验 → 原子写。",
    ]:
        bullet(doc, text)
    h1(doc, "2. 接口清单")
    table(doc, ["方法", "路径", "用途", "鉴权"], [
        ["GET", "/healthz", "健康检查（week/store/knowledge/planApi）", "无"],
        ["GET", "/v1/schema", "请求/响应结构说明", "无"],
        ["GET", "/api/capabilities", "能力与错误码", "无"],
        ["POST", "/v1/schedule", "任务+事件+约束→plan", "工具令牌"],
        ["POST", "/v1/validate", "只校验 blocks，不排程", "工具令牌"],
        ["POST", "/v1/knowledge/search", "知识库检索", "工具令牌"],
        ["POST", "/api/plan", "契约 v1 统一编排（local/proxy）", "无"],
        ["POST", "/api/validate", "校验 tasks+events+draft", "无"],
        ["POST", "/api/chat", "对话四态", "无"],
        ["POST", "/api/chat/confirm", "确认写入", "无"],
        ["GET", "/api/calendar", "按周读取日历/任务/计划状态", "无"],
        ["GET/POST/PATCH/DELETE", "/api/calendar/*、/api/tasks/*", "任务生命周期", "无"],
        ["POST", "/api/attachments/parse", "附件解析为候选任务", "无"],
        ["POST", "/plan", "桥接入口（后端 proxy 使用）", "可选内部令牌"],
    ], widths=[2.3, 5.2, 7.5, 2.5])

    h1(doc, "3. /api/plan 契约 v1")
    h2(doc, "3.1 请求")
    code(doc, """POST /api/plan
{
  "week_start": "2026-11-30",          // 可省略
  "tasks": [
    { "task_id": "T1", "title": "实验报告", "deadline": "2026-12-05T18:00:00+08:00",
      "estimated_minutes": 240, "priority": "high", "constraint_type": "hard",
      "dependencies": [] }
  ],
  "calendar_events": [],
  "constraints": { "day_start": "08:00", "day_end": "23:00", "max_daily_minutes": 360 },
  "message": "周五前交实验报告，4小时"   // proxy/chat 场景可带
}""")
    h2(doc, "3.2 响应")
    code(doc, """{
  "week_start": "2026-11-30",
  "week_start_source": "explicit",
  "today": "2026-12-03",
  "tasks": [...],
  "schedule_draft": [
    { "task_id": "T1", "title": "实验报告", "date": "2026-12-04",
      "start_time": "08:00", "end_time": "10:00", "chunk_index": 1,
      "minutes": 120, "reason": "...", "evidence": ["..."], "confidence": 0.9 }
  ],
  "unscheduled": [],
  "validation_result": { "status": "pass", "reason": "", "errors": [], "warnings": [] },
  "need_confirmation": true,
  "fingerprint": "..."
}""")
    para(doc, "契约字段固定；没有契约 JSON 时返回 not_run，不伪造计划。")

    h1(doc, "4. /api/chat 四态")
    table(doc, ["type", "关键字段", "写入"], [
        ["clarification", "assistant_message、clarifying_questions、draft、written=false", "否"],
        ["proposal", "proposal_id、version、expires_at、tasks_preview、schedule_draft、validation_result", "否"],
        ["negotiation", "requested_minutes、scheduled_minutes、unscheduled、options", "否"],
        ["confirmed", "tasks、plan、written=true", "是"],
    ], widths=[3.0, 11.5, 2.8])
    h2(doc, "4.1 确认")
    code(doc, """POST /api/chat/confirm
{ "session_id": "s_xxx", "proposal_id": "p_abc123", "version": 1 }""")
    para(doc, "确认顺序：proposal 存在 → 未确认 → 版本一致 → 未过期 → 草稿未变 → 任务未过期 → 计划块无冲突 → 重新排程一致；全部通过才原子写。")
    table(doc, ["code", "HTTP", "含义"], [
        ["NEED_CLARIFICATION", "409", "没有可确认方案"],
        ["TASK_EXPIRED", "410", "任务截止已过"],
        ["SCHEDULE_CONFLICT", "409", "确认前出现新冲突"],
        ["PLAN_STALE", "409", "任务/时间变化，方案失效"],
        ["PROPOSAL_ALREADY_CONFIRMED", "409", "重复确认"],
        ["PROPOSAL_EXPIRED", "410", "proposal 过期"],
        ["PROPOSAL_VERSION_CONFLICT", "409", "版本号不一致"],
    ], widths=[6.0, 2.0, 8.0])

    h1(doc, "5. /v1/schedule 与 /v1/validate")
    code(doc, """POST /v1/schedule
{
  "constraints": { "horizonStart": "2026-11-30T00:00:00+08:00", "horizonDays": 7 },
  "events": [],
  "tasks": [{ "id": "T1", "title": "实验报告", "deadline": "2026-12-05T18:00:00+08:00",
              "estimateMinutes": 240, "priority": "high", "constraintLevel": "hard",
              "dependsOn": [], "splittable": true, "minChunkMinutes": 30 }]
}
→ { "plan": { "blocks": [...], "unscheduled": [...], "issues": [...], "summary": {...} } }""")
    para(doc, "/v1/validate 只接收 tasks/events/constraints/blocks，返回 {issues, summary}；不排程、不写库。")

    h1(doc, "6. 附件解析")
    code(doc, """POST /api/attachments/parse
{ "filename": "notice.pdf", "content_base64": "...", "mime": "application/pdf" }
→ { "candidates": [ { "title": "...", "deadline": "...", "estimated_minutes": null,
                     "source": "notice.pdf", "ocr_required": false } ],
     "questions": [...], "written": false }""")
    para(doc, "支持 txt/docx/pdf/图片；扫描件标记 OCR 需求；缺时长/模糊截止返回澄清；坏文件 422、超限 413，确认前不写库。")

    h1(doc, "7. 桥接 /plan 契约")
    para(doc, "桥接对外仍是 POST /plan，请求/响应与 /api/plan 契约 v1 一致；内部通过 AgentArts Runtime WebSocket E2A 调用，保留 local 兜底。当前平台侧 MaaS 已恢复，但排程 Skill 未在当前运行时加载，排程链路尚未通过；接口契约不变。")
    h1(doc, "8. 错误码")
    table(doc, ["HTTP", "code", "场景"], [
        ["400", "CONTRACT_ERROR / SCHEMA_ERROR", "字段缺失/类型错误/非法日期"],
        ["401", "UNAUTHORIZED", "工具令牌缺失/错误"],
        ["413", "ATTACHMENT_TOO_LARGE", "附件超限"],
        ["415", "ATTACHMENT_UNSUPPORTED", "附件类型不支持"],
        ["422", "PLAN_INVALID", "提交计划未过校验"],
        ["502", "UPSTREAM_BAD_RESPONSE", "上游 4xx/5xx/非 JSON/缺契约"],
        ["503", "UPSTREAM_UNAVAILABLE", "未配地址/不可达/超时"],
        ["500", "INTERNAL_ERROR", "兜底"],
    ], widths=[2.0, 6.5, 8.0])
    note(doc, "本轮不新增接口或功能；以上为冻结后的现有接口说明。", RED)
    doc.save(OUT / "03-接口说明.docx")


def build_evidence() -> None:
    doc = Document()
    setup(doc)
    landscape(doc)
    add_title(doc, "AgentArts 证据目录", "织时 WeaveTime · 初赛技术材料",
              "实测：2026-12-06 16:11–16:35（Asia/Shanghai）　运行时：managed-weavetime-planner-v0\n"
              "来源：Runtime Invocation 实测、AgentArts 控制面只读 API、AgentIdentity/CSMS、用户提供的控制台截图；不含 AK/SK/API Key")
    h1(doc, "0. 先看结论：哪些通过、哪些没通过")
    table(doc, ["检查项", "当前结论", "依据"], [
        ["本地回归", "通过", "commit f78b65a，工作区干净；后端 292、桥 32、E2E 13/13、边界 20/20、评测 30/30、Fingerprint 一致"],
        ["MaaS 连通性", "通过", "HTTP 200，GLM-5.3 返回 OK；CSMS maas-key 状态 ENABLED"],
        ["Runtime Invocation（模型调用）", "通过", "“只回复 OK”返回 assistant_message=OK"],
        ["Runtime Invocation（排程 Skill）", "未通过", "skill_tool 返回 Skill not found: weavetime-schedule-v2"],
        ["v14 / Latest -> v14", "未证实", "控制面 latest_version=v13，版本列表 v1–v13，没有 v14"],
        ["AgentArts Playground", "平台已知 Bug", "工单 TS202612036HEWY7E6OW3U / BUG2026112604923，未修复"],
        ["线上模式", "仍为 local", "未切 proxy；未改网站；未删 Agent/运行时/Skill"],
    ], widths=[5.0, 4.0, 10.0])
    note(doc, "不能写成“AgentArts 已全部通过”或“端到端全部通过”；也不能把接口实测页写成控制台截图。", RED)

    h1(doc, "1. 当前实测证据")
    for name, cap in [
        ("current/01-runtime-invocation-ok.png", "图 1　Runtime Invocation 短调用：WebSocket E2A chat.send，“只回复 OK”返回 200/OK"),
        ("current/02-schedule-blocked.png", "图 2　排程调用：ToolOutput 计数 1/1/1，但 skill_tool 返回 Skill not found；/plan 与 /api/chat 安全失败"),
        ("current/03-maas-direct-200.png", "图 3　MaaS 连通性测试记录（脱敏整理版）：HTTP 200，GLM-5.3 返回 OK；认证信息已隐藏，原始响应见 03-maas-raw-response.json"),
        ("current/04-control-plane-v13.png", "图 4　控制面实测：latest_version=v13，版本 v1–v13，无 v14；maas-key ENABLED"),
        ("current/05-local-regression.png", "图 5　本地最终回归：commit f78b65a、工作区干净；292/32/13/20/30 全通过"),
    ]:
        evidence_image(doc, name, cap)

    h2(doc, "1.1 控制台截图（2026-12-06 由队长/用户提供）")
    para(doc, "以下 6 张为华为云控制台原图；截图中的版本数据更新时间为 2026-12-03 01:03（GMT+8）。它们与第 1 节的 API 实测一致：最新版本 v13，Latest -> v13，没有 v14。")
    for idx, (name, cap) in enumerate([
        ("current/06-console-versions-v13.png", "图 6　控制台版本列表：共 13 个版本，最新 v13，没有 v14"),
        ("current/07-console-runtime-latest-v13.jpg", "图 7　运行时 managed-weavetime-planner-v0：Latest 指向 v13"),
        ("current/08-console-agent-model-glm53.jpg", "图 8　智能体基本信息：模型 GLM-5.3，provider-dxssq73s"),
        ("current/09-console-agent-skill-iam.png", "图 9　工具与 Skill：weavetime-schedule-v2；入站认证 IAM"),
        ("current/10-console-ticket-TS202612036HEWY7E6OW3U-1.jpg", "图 10　工单 TS202612036HEWY7E6OW3U：Playground 卡住的问题描述与已排查项"),
        ("current/11-console-ticket-TS202612036HEWY7E6OW3U-2.jpg", "图 11　工单回复：华为云工程师确认平台已知问题，已提交 BUG2026112604923"),
    ]):
        evidence_image(doc, name, cap, new_page=(idx > 0))

    h2(doc, "1.2 网站主流程截图（2026-12-06 本机浏览器实测）")
    para(doc, "线上地址 http://1.95.90.149/。真实模式实测时，在线后端 health 显示 planApi.mode=local，因此本次写入走的是本地确定性排程，不是 AgentArts proxy。截图按“输入 → 方案 → 确认 → 周计划”顺序排列。")
    for idx, (name, cap) in enumerate([
        ("current/12-website-homepage-mock.jpg", "图 12　网站首页：1.95.90.149 可达，默认 Mock 演示模式"),
        ("current/13-website-real-proposal.jpg", "图 13　真实模式：输入“明天下午三点开会一小时”，返回 12-07 15:00–16:00 方案，等待确认"),
        ("current/14-website-real-confirmed.jpg", "图 14　点击“确认方案”后：轨迹显示已确认，提示已确认并写入日历"),
        ("current/15-website-week-plan.jpg", "图 15　本周计划：12-07 15:00–16:00「开会」已写入周计划"),
    ]):
        evidence_image(doc, name, cap, new_page=(idx > 0))

    h1(doc, "2. 与队长 2026-12-06 同步的差异")
    for text in [
        "一致：MaaS 直连 200、CSMS maas-key ENABLED；Runtime Invocation 模型调用可返回 OK。",
        "不一致：队长同步称 Latest -> v14；但控制台截图与同一 AK/SK 的 API 查询都显示 v13，版本列表没有 v14。",
        "不一致：同一运行时的 skill_tool 明确返回 Skill not found: weavetime-schedule-v2；控制台虽显示 Skill 已绑定，但沙箱没有加载。",
        "网站已可访问并完成 local 模式主流程；线上后端仍是 local，不是 AgentArts proxy。",
        "需要队长确认：v14 是否发布在另一个账号/工作空间/区域，Skill 是否绑定在 v14 上，以及当前实际运行的是否为 v13。",
    ]:
        bullet(doc, text)
    note(doc, "排程请求已正确解析为 2026-12-07 15:00–16:00，但未生成 schedule_draft、未写日历；这不是模型理解错误，是 Skill 未加载。", RED)

    h1(doc, "3. 历史诊断快照（只说明过程，不作当前结论）")
    para(doc, "以下为 2026-12-06 14:27 的控制面采集快照，已统一移入 historical/。保留用于说明排查过程，不能作为 v14/Skill 生效/端到端通过的证据。")
    for name, cap in [
        ("historical/20261206-a01-runtime-config.png", "图 16　14:27 快照：运行时 v13、访问域名、调用配置、模型、Skill 绑定"),
        ("historical/20261206-a02-versions-latest.png", "图 17　14:27 快照：Latest -> v13；与本次 16:xx 实测一致"),
        ("historical/20261206-a04-maas-frozen.png", "图 18　14:27 快照：maas-key FROZEN / 401（16:xx 已恢复为 ENABLED / 200）"),
        ("historical/20261206-a05-skill-not-found.png", "图 19　14:27 快照：LTS Skill not found（16:xx 仍复现）"),
    ]:
        evidence_image(doc, name, cap)

    h1(doc, "4. 历史成功证据")
    for name, cap in [
        ("historical/20261206-a06-tooloutput-success.png", "图 20　历史 ToolOutput 成功：2026-12-02 返回 plan.blocks"),
        ("historical/20261206-a07-usage-success.png", "图 21　历史 GLM-5.3 用量：24,686/292；25,425/147；81,007/4,086"),
    ]:
        evidence_image(doc, name, cap)
    note(doc, "历史成功只证明“曾经可用”，不能替代 2026-12-06 当前排程链路验证。", RED)

    h1(doc, "5. 队长同步摘要（非控制台证据）")
    evidence_image(doc, "status/20261206-a12-captain-update.png", "图 22　队长 2026-12-06 文字同步：MaaS 200、Skill 确认、Latest -> v14、ECS 恢复、Playground 工单", width_in=8.8)
    para(doc, "a12 只是状态摘要，不是控制台证据；v14 与 Skill 的真实性以第 1 节控制台截图/实测为准。")

    h1(doc, "6. 仍需补交的截图/证据")
    table(doc, ["缺失项", "当前情况", "补交要求"], [
        ["v14 版本详情", "控制台与 API 均只有 v13", "如确实存在 v14，请提供所在工作空间/账号与截图；否则以 v13 为准"],
        ["Latest -> v14", "控制台 Latest -> v13", "同上；如无 v14，请确认以 v13 归档"],
        ["工作空间确认", "当前查询为 default", "若 v14 在别的空间，请给出空间名称/ID 与运行时名称"],
    ], widths=[4.0, 6.0, 6.7])

    h1(doc, "7. 已知 Bug 与工单")
    table(doc, ["编号", "现象", "当前状态"], [
        ["AA-01", "此前 MaaS 401 / 空输出", "已解决：直连 200；空输出主要因 max_tokens 被 reasoning 消耗 + PowerShell 中文显示"],
        ["AA-02", "此前 LTS Skill not found", "仍未解决：16:xx 实测仍返回 Skill not found: weavetime-schedule-v2"],
        ["AA-03", "v14 未创建", "仍未证实：控制台与 API 均显示 v13，版本列表无 v14"],
        ["AA-04", "AgentArts Playground 卡住；新建最小智能体也复现", "平台已知 Bug；工单 TS202612036HEWY7E6OW3U / BUG2026112604923；未修复"],
        ["AA-05", "网站从本诊断机不可达", "队长确认 :80/:8000 恢复；本机网络路径问题，未复测"],
    ], widths=[2.0, 10.5, 4.2])
    code(doc, """工单号：TS202612036HEWY7E6OW3U / BUG2026112604923
问题：AgentArts Playground 卡住；新建最小智能体也能复现。
华为云工程师确认是平台已知问题，当前未修复。
影响：不能依赖 Playground 做验收；改用 Runtime Invocation 接口测试。
说明：不是我们的网页、MaaS Key 或桥接代码导致。""")

    h1(doc, "8. 复现与文件")
    para(doc, "复现：python docs/evidence/agentarts-20261206/make_current_evidence.py；python backend/tools/final_regression.py。脚本只读或只调用运行时，不修改运行时/Agent/Skill/线上配置。")
    para(doc, "文件：current/01~15（当前实测 + 控制台截图 + 网站主流程）、historical/a01~a11 + historical-01~06（历史）、status/a12（文字同步）、snapshot.json、README.md。")
    doc.save(OUT / "04-AgentArts证据目录.docx")


def build_ask() -> None:
    doc = Document()
    setup(doc)
    add_title(doc, "给方可圆的需求清单", "初赛材料汇总 · 技术材料交付",
              "日期：2026-12-06　用途：请方可圆确认/补充后统一打包上传")
    h1(doc, "1. 需要你提供的内容")
    table(doc, ["项目", "用途", "状态"], [
        ["最终队名、成员名单、指导老师", "作品介绍封面/团队页", "待提供"],
        ["团队合照", "作品介绍/展示页", "待提供"],
        ["最终作品名称、应用领域", "封面与摘要", "待提供"],
        ["Word 模板中技术段落格式", "把本技术部分套进统一模板", "待提供"],
    ], widths=[6.0, 7.0, 3.5])
    h1(doc, "2. 需要队长/你补交的 AgentArts 证据")
    for text in [
        "v14 版本详情与 Latest -> v14 截图：目前控制台与 API 都只有 v13，请确认 v14 是否发布在另一个账号/工作空间/区域；若没有 v14，请确认以 v13 归档。",
        "当前控制台配置截图已收到（版本列表、运行时 Latest、Agent/模型/Skill、工单），已放入 current/06~11。",
        "网站主流程截图已收到并在本机复测：首页→真实模式方案→确认→周计划，已放入 current/12~15；线上后端为 local，不是 AgentArts proxy。",
        "MaaS 直连 200 已有本机实测页（current/03）；如评委要求控制台截图，请再补一张 MaaS 侧截图。",
        "AgentArts 工单号已收到：TS202612036HEWY7E6OW3U / BUG2026112604923（Playground 平台已知 Bug），已写入 04。",
    ]:
        bullet(doc, text)
    h1(doc, "3. 技术材料口径")
    para(doc, "请统一使用：“本地回归全部通过（后端 292、桥 32、E2E 13/13、边界 20/20、评测 30/30，commit f78b65a，工作区干净）；MaaS Key 直连 200；Runtime Invocation 短调用返回 OK；但排程 Skill 未在当前运行时加载（Skill not found: weavetime-schedule-v2），控制台与 API 均显示 v13、没有 v14；网站 local 模式主流程已复测通过（首页→真实模式方案→确认→周计划），但未走 AgentArts proxy；AgentArts Playground 平台已知 Bug（工单 TS202612036HEWY7E6OW3U / BUG2026112604923，未修复）；线上仍 local。”", bold=True)
    para(doc, "不要写成“AgentArts 已全部通过”或“端到端全部通过”。历史成功证据（2026-12-02 ToolOutput、2026-12-03 模型用量）只能标注为历史；a01–a11 已移入 historical/，只作诊断过程，不作当前结论；a12 只是队长文字同步，不是控制台证据。")
    h1(doc, "4. 我这边已交付")
    table(doc, ["文件", "内容"], [
        ["01-作品介绍-技术部分.pdf", "作品简介、痛点、场景、编排、架构、模型资产、AgentArts 实测状态、指标、安全成本局限规划"],
        ["02-最终回归与效果指标.pdf", "292 后端、32 桥、13/13 E2E、20/20 边界、30/30 评测、Fingerprint；AgentArts 实测状态与 Playground 工单"],
        ["03-接口说明.pdf", "现有接口冻结说明、/plan 契约、/api/chat 四态、错误码；不新增接口"],
        ["04-AgentArts证据目录.pdf", "current 当前实测、historical 历史诊断、status 队长同步、缺失项、已知 Bug、复现方式"],
        ["docs/evidence/agentarts-20261206/", "current/01~15（实测 + 控制台截图 + 网站主流程）、historical/a01~a11 + historical-01~06、status/a12、snapshot.json、README"],
    ], widths=[7.0, 9.0])
    note(doc, "所有材料只读生成，没有修改网站、线上配置、Agent、运行时或 Skill。最终只交付 PDF 与生成源文件，不重复提交大量 Word + PDF 附件。")
    doc.save(OUT / "05-给方可圆的需求清单.docx")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    build_intro()
    build_regression()
    build_api()
    build_evidence()
    build_ask()
    print("docx generated", datetime.now())


if __name__ == "__main__":
    main()
