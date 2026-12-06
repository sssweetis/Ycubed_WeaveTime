# -*- coding: utf-8 -*-
"""生成 2026-12-06 当前实测证据页（不含密钥）。

与 make_evidence.py 的区别：
- make_evidence.py 读取 14:27 的 snapshot.json，生成的是历史诊断快照；
- 本脚本只写 current/ 下的当前实测结果，历史快照已统一移到 historical/。

所有页面均由真实命令输出整理，不做“通过”美化；未通过的项目明确写未通过。
"""

from __future__ import annotations

import html
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
CUR = HERE / "current"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
STAMP = "2026-12-06 16:11–16:35（Asia/Shanghai）"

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
.badge.ok { background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
.badge.bad { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }
.badge.warn { background: #fff7ed; color: #9a3412; border: 1px solid #fed7aa; }
table { width: 100%; border-collapse: collapse; margin-top: 16px; font-size: 13px; }
th, td { border: 1px solid #e2e8f0; padding: 9px 12px; vertical-align: top; text-align: left; }
th { background: #f1f5f9; color: #334155; font-weight: 700; width: 230px; }
td code { background: #f1f5f9; border-radius: 4px; padding: 2px 5px; font-family: Consolas, monospace; }
pre { margin: 16px 0 0; padding: 15px 18px; background: #0f172a; color: #e2e8f0; border-radius: 10px;
      font-size: 12px; line-height: 1.6; white-space: pre-wrap; word-break: break-word;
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


def page(title: str, badge: str, badge_class: str, subtitle: str, body: str,
         source: str = "Runtime Invocation 实测 / 控制面只读 API", stamp: str = STAMP) -> str:
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{esc(title)}</title><style>{CSS}</style></head>
<body><div class="card">
  <div class="top"><div><h1>{esc(title)}</h1><div class="sub">{esc(subtitle)}<br>
  采集时间：{esc(stamp)}　来源：{esc(source)}</div></div>
  <div class="badge {badge_class}">{esc(badge)}</div></div>
  {body}
  <div class="foot">本页由真实命令输出整理；不含 AK/SK、API Key、手机号或完整账号 ID，认证信息已隐藏。
  每一项只代表对应检查项，不能据此写成“AgentArts 端到端全部通过”。</div>
</div></body></html>"""


def render() -> None:
    CUR.mkdir(parents=True, exist_ok=True)

    pages: dict[str, str] = {}

    pages["01-runtime-invocation-ok.html"] = page(
        "Runtime Invocation 短调用成功",
        "200 / OK",
        "ok",
        "运行时 managed-weavetime-planner-v0；WebSocket E2A chat.send；最小 IAM Header 签名；模型 GLM-5.3",
        """<table>
<tr><th>调用方式</th><td><code>wss://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-weavetime-planner-v0/ws</code></td></tr>
<tr><th>请求方法</th><td><code>chat.send</code>（is_stream=true）</td></tr>
<tr><th>用户输入</th><td><code>只回复 OK</code></td></tr>
<tr><th>模型配置</th><td><code>client_provider=OpenAI</code>，<code>model_name=GLM-5.3</code>，<code>api_base=https://api.modelarts-maas.com/openai/v1</code>，reasoning 关闭</td></tr>
<tr><th>结束帧</th><td><code>succeeded / e2a.complete</code></td></tr>
<tr><th>返回内容</th><td><b>assistant_message = OK</b></td></tr>
<tr><th>桥接标识</th><td><code>bridge=agentarts-ws</code>，<code>upstream_transport=websocket</code></td></tr>
</table>
<div class="callout ok"><b>结论：</b>Runtime Invocation 的鉴权、WebSocket 通道和模型调用已经实际打通，返回 200 / 最终输出 <code>OK</code>。
这不等于排程链路通过：排程 Skill 未加载的问题见下一张证据。</div>""",
    )

    pages["02-schedule-blocked.html"] = page(
        "排程调用被 Skill 缺失阻断",
        "未通过",
        "bad",
        "同一运行时、同一 AK/SK、同一模型配置；排程请求进入 Agent，但排程 Skill 未加载",
        """<table>
<tr><th>用户输入</th><td><code>明天下午三点开会一小时</code>（附当前日期 2026-12-06，Asia/Shanghai）</td></tr>
<tr><th>流式事件计数</th><td><code>chat.tool_call=1</code>，<code>chat.tool_result=1</code>，<code>chat.tool_update=1</code></td></tr>
<tr><th>工具名</th><td><code>skill_tool</code></td></tr>
<tr><th>工具结果</th><td><b>success=False</b>；<code>error='Skill not found: weavetime-schedule-v2'</code></td></tr>
<tr><th>Agent 最终答复</th><td>已正确解析时间（2026-12-07 15:00–16:00），但明确说明“本次排程服务调用失败，没有写入日历”。</td></tr>
<tr><th>桥 <code>POST /plan</code></th><td>HTTP 200；<code>bridge=agentarts-ws</code>；<code>schedule_draft=[]</code>；<code>validation_result.status=not_run</code>；reason=“排程服务调用失败”。</td></tr>
<tr><th>后端 <code>POST /api/chat</code></th><td>HTTP 200；<code>type=clarification</code>；<code>written=false</code>；errors 含“排程 Skill 加载失败，排程服务未被调用”。</td></tr>
</table>
<div class="callout bad"><b>结论：</b>ToolOutput 只出现 1 次，模型和工具协议本身正常；失败点是运行时未发现 <code>weavetime-schedule-v2</code>。
因此 <code>/plan</code> 与 <code>/api/chat</code> 只验证了“失败时不会假成功、不会写日历”，<b>没有验证真实排程结果</b>。</div>
<div class="callout warn"><b>与队长同步的差异：</b>队长同步称 Skill 已确认、Latest -> v14；但同一 AK/SK 查询控制面仍为 v13，版本列表仅有 v1–v13。
需要队长确认 v14 与 Skill 是否落在另一个账号/工作空间/区域，或尚未真正发布到本运行时。</div>""",
    )

    pages["03-maas-direct-200.html"] = page(
        "MaaS 连通性测试记录（脱敏整理版）",
        "HTTP 200",
        "ok",
        "直连华为云 MaaS OpenAI 兼容接口，验证认证可用、模型可响应；认证信息已隐藏",
        """<table>
<tr><th>接口</th><td><code>POST https://api.modelarts-maas.com/openai/v1/chat/completions</code></td></tr>
<tr><th>模型</th><td><code>GLM-5.3</code></td></tr>
<tr><th>请求</th><td><code>{"model":"GLM-5.3","messages":[{"role":"user","content":"只回复 OK"}],"max_tokens":100}</code></td></tr>
<tr><th>认证</th><td><code>Authorization: Bearer ****</code>（认证信息已隐藏）</td></tr>
<tr><th>记录时间</th><td><code>2026-12-06T23:12:01+08:00</code></td></tr>
<tr><th>响应 ID</th><td><code>c4565e694583424db359030a65ec57bb</code></td></tr>
<tr><th>HTTP 状态</th><td><b>200</b></td></tr>
<tr><th>耗时</th><td>1.492 s</td></tr>
<tr><th>finish_reason</th><td><code>stop</code></td></tr>
<tr><th>模型输出</th><td><code>OK</code></td></tr>
<tr><th>Token 用量</th><td>prompt 15 / completion 59 / total 74；reasoning_tokens 56</td></tr>
<tr><th>CSMS 状态</th><td><code>maas-key</code> = <b>ENABLED</b>（不再是 14:27 快照中的 FROZEN）</td></tr>
</table>
<div class="callout ok"><b>结论：</b>MaaS 认证与模型调用成功。较短 token 限制会被 reasoning 消耗；本次已提高上限并返回 <code>OK</code>。
原始响应已脱敏保存为 <code>03-maas-raw-response.json</code>，可与本页对照。</div>""",
        source="本机直连 MaaS OpenAI 接口测试 + 控制面只读核验",
        stamp="2026-12-06 23:12（Asia/Shanghai）",
    )

    pages["04-control-plane-v13.html"] = page(
        "控制面实际版本与队长同步不一致",
        "v13 / 无 v14",
        "warn",
        "使用同一 AK/SK 只读查询 AgentArts 控制面；用于说明“配置完成”与“实际生效”不是同一件事",
        """<table>
<tr><th>运行时名称</th><td><code>managed-weavetime-planner-v0</code></td></tr>
<tr><th>运行时 ID</th><td><code>203f13e3-74b5-4dd2-a0a0-eb48df25551a</code></td></tr>
<tr><th>区域 / 工作空间</th><td>cn-southwest-2 / default</td></tr>
<tr><th>状态</th><td><code>READY</code></td></tr>
<tr><th>latest_version</th><td><b>v13</b></td></tr>
<tr><th>版本列表</th><td>v13、v12、v11、v10、v9、v8、v7、v6、v5、v4、v3、v2、v1（没有 v14）</td></tr>
<tr><th>访问域名</th><td><code>defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com</code></td></tr>
<tr><th>MaaS 凭据</th><td><code>maas-key</code> 状态 <b>ENABLED</b>，Key 已存在（长度 86）</td></tr>
</table>
<div class="callout warn"><b>结论：</b>MaaS 与运行时鉴权已经恢复，但本账号/本工作空间看到的仍是 <b>v13</b>，没有 v14。
队长 2026-12-06 同步的 “Latest -> v14、Skill 已确认” 与本次实测不一致，需要队长补 v14 版本详情和 Latest 的 <code>target_version_name=v14</code> 截图，并确认运行时/工作空间是否一致。</div>
<div class="callout bad"><b>排程失败的直接证据：</b>同一运行时上，<code>skill_tool</code> 返回 <code>Skill not found: weavetime-schedule-v2</code>。
这与“控制面仍是 v13、v14 不存在”相互印证，说明 Skill 还没有在本运行时生效。</div>""",
    )

    pages["05-local-regression.html"] = page(
        "本地最终回归（干净工作区）",
        "全部通过",
        "ok",
        "代码 commit f78b65a（feat/agentarts-http-bridge 合并 main 42b2c22 后）；最终回归在工作区干净时执行",
        """<table>
<tr><th>代码提交</th><td><code>f78b65a</code>（合并 main <code>42b2c22</code> 后）</td></tr>
<tr><th>工作区</th><td><b>干净</b>（回归时 git status 无未提交改动；报告文件本身除外）</td></tr>
<tr><th>后端单元测试</th><td><b>292</b> 个用例，PASS</td></tr>
<tr><th>桥接测试</th><td><b>32</b> 个用例，PASS</td></tr>
<tr><th>本地全链路 E2E</th><td><b>13/13</b>，PASS</td></tr>
<tr><th>边界场景</th><td><b>20/20</b>，PASS</td></tr>
<tr><th>30 条场景评测</th><td><b>30/30</b> 断言，PASS</td></tr>
<tr><th>Fingerprint 一致性</th><td>三项一致，PASS</td></tr>
<tr><th>原始日志</th><td><code>dist/regression-20261206-f78b65a/</code>（backend-tests.log、bridge-tests.log、local-e2e.log、boundary.log、eval.log、fingerprint.log）</td></tr>
</table>
<div class="callout ok"><b>结论：</b>本地代码与回归全部通过；这只覆盖本地后端、桥接与前端契约，不代表 AgentArts 平台排程链路通过。</div>""",
    )

    for name, content in pages.items():
        html_path = CUR / name
        html_path.write_text(content, encoding="utf-8")
        png = CUR / name.replace(".html", ".png")
        height = 980 if name.startswith(("02", "04")) else 860
        cmd = [
            str(EDGE),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size=1400,{height}",
            f"--screenshot={png}",
            str(html_path),
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        print(name, "->", png.name, png.exists(), png.stat().st_size if png.exists() else 0)

    # 旧版独立页面保留会造成重复，删除后由 03-maas-direct-200 统一承载。
    legacy = CUR / "maas-200.html"
    if legacy.exists():
        legacy.unlink()


if __name__ == "__main__":
    render()
