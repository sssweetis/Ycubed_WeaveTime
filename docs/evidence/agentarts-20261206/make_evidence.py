# -*- coding: utf-8 -*-
"""生成 AgentArts 当前状态证据页与截图（只读快照，不含密钥）。"""

from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAP = json.loads((HERE / "snapshot.json").read_text(encoding="utf-8"))
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
STAMP = SNAP.get("collected_at", "")

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; padding: 28px 36px 34px; background: #f8fafc; color: #0f172a;
       font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif; }
.card { max-width: 1320px; margin: 0 auto; background: #fff; border: 1px solid #dbe4f0;
        border-radius: 14px; padding: 26px 30px 28px; box-shadow: 0 8px 26px rgba(15,23,42,.06); }
.top { display: flex; justify-content: space-between; align-items: flex-start; gap: 18px; }
h1 { margin: 0 0 6px; font-size: 25px; letter-spacing: .2px; }
.sub { color: #475569; font-size: 13px; line-height: 1.7; }
.badge { white-space: nowrap; border-radius: 999px; padding: 7px 13px; font-size: 12px; font-weight: 700; }
.badge.warn { background: #fff7ed; color: #9a3412; border: 1px solid #fed7aa; }
.badge.ok { background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
.badge.bad { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }
table { width: 100%; border-collapse: collapse; margin-top: 18px; font-size: 13px; }
th, td { border: 1px solid #e2e8f0; padding: 9px 12px; vertical-align: top; text-align: left; }
th { background: #f1f5f9; color: #334155; font-weight: 700; width: 210px; }
td code { background: #f1f5f9; border-radius: 4px; padding: 2px 5px; font-family: Consolas, monospace; }
pre { margin: 16px 0 0; padding: 16px 18px; background: #0f172a; color: #e2e8f0; border-radius: 10px;
      font-size: 12px; line-height: 1.65; white-space: pre-wrap; word-break: break-word;
      font-family: Consolas, "Microsoft YaHei", monospace; }
.callout { margin-top: 18px; border-radius: 10px; padding: 13px 16px; font-size: 13px; line-height: 1.7; }
.callout.bad { background: #fef2f2; border: 1px solid #fecaca; color: #7f1d1d; }
.callout.warn { background: #fffbeb; border: 1px solid #fde68a; color: #78350f; }
.callout.ok { background: #ecfdf5; border: 1px solid #a7f3d0; color: #065f46; }
.foot { margin-top: 20px; padding-top: 14px; border-top: 1px dashed #cbd5e1; color: #64748b; font-size: 11px; line-height: 1.7; }
ul { margin: 8px 0 0 18px; padding: 0; font-size: 13px; line-height: 1.8; }
"""


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def page(title: str, badge: str, badge_class: str, body: str, subtitle: str = "") -> str:
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{esc(title)}</title><style>{CSS}</style></head>
<body><div class="card">
  <div class="top"><div><h1>{esc(title)}</h1><div class="sub">{esc(subtitle)}<br>采集时间：{esc(STAMP)}　来源：AgentArts 控制面只读 API / LTS 日志</div></div>
  <div class="badge {badge_class}">{esc(badge)}</div></div>
  {body}
  <div class="foot">本页由只读快照生成，不包含 AK/SK、API Key、手机号或完整账号 ID；部分账号标识已打码。
  证据状态必须结合“配置完成”和“当前平台运行未完全通过”一起阅读，不能单独表述为全部通过。</div>
</div></body></html>"""


def render_all() -> dict[str, str]:
    rt = SNAP["runtime"]
    agent = SNAP["agent"]
    versions = SNAP["versions"]
    endpoints = SNAP["endpoints"]
    secret = SNAP["secret"]
    maas = SNAP["maas"]

    pages: dict[str, str] = {}

    body = f"""<table>
<tr><th>运行时名称</th><td><code>{esc(rt['name'])}</code></td></tr>
<tr><th>状态 / 最新版本</th><td>{esc(rt['status'])} / <b>{esc(rt['latest_version'])}</b></td></tr>
<tr><th>当前版本</th><td><b>{esc(rt['version'])}</b>（更新于 {esc(rt['updated_at'])}）</td></tr>
<tr><th>访问域名</th><td><code>{esc(rt['access_endpoint'])}</code></td></tr>
<tr><th>调用配置</th><td>port={esc((rt.get('invoke_config') or {}).get('port'))}，protocol={esc((rt.get('invoke_config') or {}).get('protocol'))}，url_match_type={esc((rt.get('invoke_config') or {}).get('url_match_type'))}</td></tr>
<tr><th>执行委托</th><td><code>{esc(rt['execution_agency_name'])}</code></td></tr>
<tr><th>工作负载身份</th><td><code>{esc(rt['workload_identity_urn'])}</code></td></tr>
<tr><th>环境变量</th><td>共 {len(rt.get('environment_variable_keys') or [])} 个；已配置 <code>API_KEY</code>、<code>MODEL_PROVIDER</code>、<code>SKILL_DOWNLOAD_ENABLED</code> 等；本页不展示值。</td></tr>
<tr><th>模型配置</th><td>model=<code>{esc((rt.get('model_config') or {}).get('name'))}</code>，base_url=<code>{esc((rt.get('model_config') or {}).get('base_url'))}</code>，credential_provider=<code>{esc((rt.get('model_config') or {}).get('credential_provider_name'))}</code></td></tr>
<tr><th>Skill 绑定</th><td><code>{esc(rt.get('skills'))}</code></td></tr>
</table>
<div class="callout warn"><b>状态说明：</b>运行时、模型、Skill 的“配置项”存在，但当前模型 Key 冻结、Skill 在沙箱中未找到；因此是“配置完成”，不是“平台运行全部通过”。</div>"""
    pages["20261206-a01-runtime-config.html"] = page(
        "AgentArts 运行时配置（当前 v13）", "配置存在 / 运行未完全通过", "warn", body,
        "运行时 managed-weavetime-planner-v0 的控制面只读快照",
    )

    version_rows = "".join(
        f"<tr><th>{esc(v['version'])}</th><td><code>{esc(v['image'])}</code><br>commands={esc(v['commands'])}</td></tr>"
        for v in versions
    )
    endpoint_rows = "".join(
        f"<tr><th>{esc(e['name'])}</th><td>target_version_name = <b>{esc(e['target_version_name'])}</b></td></tr>"
        for e in endpoints
    )
    body = f"""<table>
<tr><th>Latest 访问方式</th><td>{endpoint_rows}</td></tr>
</table>
<table>
<tr><th>版本</th><td>镜像与启动命令</td></tr>
{version_rows}
</table>
<div class="callout bad"><b>验收缺口：</b>当前最新版本为 <b>v13</b>，Latest 指向 <b>v13</b>；<b>未创建 v14</b>，也没有“Latest -> v14”的证据。按初赛材料要求，v14 截图必须由队长在控制台创建并补交，不能用 v13 冒充。</div>"""
    pages["20261206-a02-versions-latest.html"] = page(
        "运行时版本与 Latest 指向", "v14 未创建 / Latest -> v13", "bad", body,
        "版本列表与访问方式（Latest）只读快照",
    )

    skill = (agent.get("skills") or [{}])[0]
    body = f"""<table>
<tr><th>智能体名称</th><td><code>{esc(agent['name'])}</code></td></tr>
<tr><th>环境 ID</th><td><code>{esc(agent['environment_id'])}</code></td></tr>
<tr><th>模型</th><td>{esc((agent.get('model') or [{}])[0].get('model_name'))}（provider={esc((agent.get('model') or [{}])[0].get('provider_name'))}）</td></tr>
<tr><th>入站身份</th><td>authorizer_type=<code>{esc((agent.get('identity_configuration') or {}).get('authorizer_type'))}</code>，authorizer_configuration={esc((agent.get('identity_configuration') or {}).get('authorizer_configuration'))}</td></tr>
<tr><th>Skill 绑定</th><td><code>{esc(skill.get('skill_name'))}</code><br>skill_id=<code>{esc(skill.get('skill_id'))}</code></td></tr>
<tr><th>允许工具</th><td><code>{esc(agent.get('allowed_tools'))}</code>（空数组）</td></tr>
<tr><th>系统提示词</th><td>长度 {esc(agent.get('system_prompt_chars'))} 字符（正文不在证据页展示）</td></tr>
</table>
<div class="callout warn"><b>配置与运行的区别：</b>Agent 配置中能看到 <code>weavetime-schedule-v2</code>，但运行时 LTS 报 <code>Skill not found</code>；说明“绑定配置存在”，不等于“沙箱里已安装可用”。</div>"""
    pages["20261206-a03-agent-model-skill.html"] = page(
        "智能体 / 模型 / Skill 配置", "配置存在 / Skill 运行未通过", "warn", body,
        "Agent weavetime-planner-v0 的模型、身份和 Skill 绑定",
    )

    body = f"""<table>
<tr><th>凭据提供者</th><td><code>maas-key</code>（provider_status={esc(secret.get('provider_status'))}）</td></tr>
<tr><th>CSMS 凭据状态</th><td><b>{esc(secret.get('state'))}</b></td></tr>
<tr><th>MaaS 直连结果</th><td>HTTP <b>{esc(maas.get('status'))}</b>，error_code=<code>{esc(maas.get('error_code'))}</code></td></tr>
<tr><th>错误信息</th><td>{esc(maas.get('error_msg'))}</td></tr>
</table>
<div class="callout bad"><b>当前不可用：</b><code>maas-key</code> 的 CSMS 凭据处于 <b>FROZEN</b>，MaaS 直连返回 401。历史成功调用见 a06 / a07；当前直连成功截图无法生成，需先解冻或更新 Key。</div>"""
    pages["20261206-a04-maas-frozen.html"] = page(
        "MaaS Key 当前状态：冻结", "MaaS 401 / 直连未通过", "bad", body,
        "maas-key 凭据状态与 MaaS 直连只读测试",
    )

    body = """<pre>2026-12-03 23:59:56.818 [93] INFO  agent_server:275: [StatusPropagation] Tool error recorded:
success=False data=None error='Skill not found: weavetime-schedule-v2'

2026-12-03 23:59:56.818 [93] INFO  agent_server:259: [AfterToolCallPatch]
result type=ToolOutput, is_error=True,
result_preview=success=False data=None
error='Skill not found: weavetime-schedule-v2'</pre>
<div class="callout bad"><b>结论：</b>模型已进入排程意图并尝试调用 Skill，但运行时沙箱找不到 <code>weavetime-schedule-v2</code>。这不是桥接客户端错误，需要平台侧重新安装/绑定 Skill。</div>"""
    pages["20261206-a05-skill-not-found.html"] = page(
        "运行时 LTS：Skill not found", "平台运行未通过", "bad", body,
        "LTS 原文摘录（已去除会话 ID 等无关字段）",
    )

    body = """<pre>2026-12-02 23:20:24.138 [93] INFO  agent_server:259: [AfterToolCallPatch]
result type=ToolOutput, is_error=False,
result_preview=success=True data={'stdout': '{"plan": {"blocks": [
{"chunkIndex": 1, "chunkMinutes": 60, "confidence": ...</pre>
<div class="callout ok"><b>历史成功证据：</b>2026-12-02 的工具调用曾返回结构化 plan.blocks，说明工具/Skill 链路在历史上成功过；但这是旧版本/旧配置，不能代表当前 v13 已通过。</div>"""
    pages["20261206-a06-tooloutput-success.html"] = page(
        "历史 ToolOutput 成功（2026-12-02）", "历史成功 / 非当前版本", "ok", body,
        "LTS 中历史工具调用成功记录（仅摘录关键字段）",
    )

    body = """<table>
<tr><th>2026-12-03 23:46:52</th><td>input 24,686 / output 292 / total 24,978 / cache 10,176；duration 9.19s</td></tr>
<tr><th>2026-12-03 23:59:03</th><td>input 25,425 / output 147 / total 25,572 / cache 4,800；duration 4.98s</td></tr>
<tr><th>2026-12-04 00:00:26</th><td>input 81,007 / output 4,086 / total 85,093 / cache 54,848；duration 76.48s</td></tr>
</table>
<div class="callout ok"><b>历史模型调用成功：</b>GLM-5.3 在 Key 冻结前有真实的 token 用量与 latency 记录；可用于“历史效果”说明，但当前复测仍是 401，需分开表述。</div>"""
    pages["20261206-a07-usage-success.html"] = page(
        "历史模型调用用量（GLM-5.3）", "历史成功 / Key 冻结前", "ok", body,
        "LTS llm_usage summary 摘录（已脱敏）",
    )

    body = """<table>
<tr><th>Agent / 运行时 / 模型</th><td><span class="badge ok">配置完成</span> v13，GLM-5.3，IAM</td></tr>
<tr><th>Skill 绑定</th><td><span class="badge warn">配置存在</span> weavetime-schedule-v2</td></tr>
<tr><th>Skill 实际安装</th><td><span class="badge bad">未通过</span> LTS: Skill not found</td></tr>
<tr><th>MaaS Key</th><td><span class="badge bad">未通过</span> CSMS FROZEN / MaaS 401</td></tr>
<tr><th>v14 / Latest -> v14</th><td><span class="badge bad">缺失</span> 最新仍 v13，Latest -> v13</td></tr>
<tr><th>网站主流程</th><td><span class="badge warn">未复测</span> 诊断机访问 1.95.90.149 超时；历史 v3 证据见 docs/evidence/v3-20261129</td></tr>
<tr><th>AgentArts 工单</th><td><span class="badge warn">待队长提供</span> 工单号与已知 Bug 说明</td></tr>
<tr><th>历史成功</th><td><span class="badge ok">有</span> 2026-12-02 ToolOutput / 2026-12-03 模型用量</td></tr>
</table>
<div class="callout bad"><b>统一口径：</b>“配置完成，但当前平台运行未完全通过。” 不能写成“AgentArts 已全部通过”。当前阻塞是模型 Key 冻结和 Skill 未安装；本地后端/桥接回归已通过。</div>"""
    pages["20261206-a08-status-summary.html"] = page(
        "AgentArts 当前结论：配置完成，运行未完全通过", "不得表述为全部通过", "bad", body,
        "初赛材料统一状态口径（2026-12-06）",
    )

    body = """<table>
<tr><th>当前最新版本</th><td><b>v13</b>（2026-12-02 更新）</td></tr>
<tr><th>Latest 指向</th><td><b>v13</b></td></tr>
<tr><th>v14</th><td><span class="badge bad">未创建</span> 控制面版本列表中不存在 v14</td></tr>
<tr><th>要求的 v14 截图</th><td>① v14 版本详情；② 访问方式 Latest 的 target_version_name = v14</td></tr>
</table>
<div class="callout bad"><b>缺失项，不得用 v13 冒充：</b>请队长在 AgentArts 控制台对运行时执行“编辑 → 保存为新版本 v14”，并把访问方式 <code>Latest</code> 指向 v14，然后补两张控制台截图。当前材料只能写“v14 未创建，Latest -> v13”。</div>"""
    pages["20261206-a09-v14-missing.html"] = page(
        "v14 / Latest -> v14：缺失，需队长补交", "缺失 / 不得用 v13 冒充", "bad", body,
        "按初赛证据要求，v14 与 Latest 指向 v14 的截图当前不存在",
    )

    body = """<table>
<tr><th>当前凭据状态</th><td><b>FROZEN</b>（CSMS）</td></tr>
<tr><th>当前直连结果</th><td>HTTP <b>401</b>，ModelArts.81003</td></tr>
<tr><th>历史成功证据</th><td>2026-12-03 运行时模型调用有真实 token 用量（见 a07）</td></tr>
<tr><th>缺失项</th><td>“MaaS Key 直连成功”的当前截图（HTTP 200 + 模型返回）</td></tr>
</table>
<div class="callout bad"><b>需要补交：</b>先解冻/更新 <code>maas-key</code>（或使用有效 MaaS Key），再直接调用 MaaS 并截图 200 响应。不要把历史运行时成功截图写成“当前直连成功”。</div>
<pre>POST https://api.modelarts-maas.com/openai/v1/chat/completions
Authorization: Bearer &lt;本地有效 Key，不截图&gt;
{"model":"GLM-5.3","messages":[{"role":"user","content":"hi"}],"max_tokens":10}</pre>"""
    pages["20261206-a10-maas-success-missing.html"] = page(
        "MaaS Key 直连成功截图：当前缺失", "待补交 / 不得伪造", "bad", body,
        "当前 Key 冻结，无法生成直连成功截图；历史成功仅作参考",
    )

    body = """<table>
<tr><th>工单号</th><td><span class="badge warn">待队长提供</span> 当前材料中未找到 AgentArts 工单号</td></tr>
<tr><th>Bug 1</th><td><code>maas-key</code> CSMS 凭据 FROZEN；MaaS 直连 401 ModelArts.81003</td></tr>
<tr><th>Bug 2</th><td>运行时沙箱 <code>Skill not found: weavetime-schedule-v2</code>（Agent 配置中已绑定）</td></tr>
<tr><th>Bug 3</th><td>v14 未创建，Latest 仍指向 v13（需补版本与访问方式截图）</td></tr>
<tr><th>环境事实</th><td>诊断机访问 <code>1.95.90.149:80/8000</code> 超时；网站主流程未在 2026-12-06 复测</td></tr>
</table>
<div class="callout warn"><b>建议工单描述：</b>“AgentArts 运行时 managed-weavetime-planner-v0 的 maas-key 凭据被冻结，MaaS 调用 401；同时运行时沙箱提示 Skill not found: weavetime-schedule-v2。请协助解冻凭据并确认 Skill 安装/绑定，提供 v14 版本与 Latest 指向 v14 的配置证据。”</div>"""
    pages["20261206-a11-ticket-known-bugs.html"] = page(
        "AgentArts 工单号与已知 Bug", "工单号待提供 / 已知 Bug 已列", "warn", body,
        "用于向队长/平台提交工单和统一材料口径",
    )
    return pages


def main() -> int:
    pages = render_all()
    for name, content in pages.items():
        (HERE / name).write_text(content, encoding="utf-8")
        png = HERE / (name.replace(".html", ".png"))
        height = "1700" if "a02" in name else "1100"
        cmd = [
            str(EDGE), "--headless=new", "--disable-gpu", "--hide-scrollbars",
            f"--window-size=1400,{height}", f"--screenshot={png}",
            f"file:///{HERE.as_posix()}/{name}",
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        print(name, "->", png.name, png.exists(), png.stat().st_size if png.exists() else 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
