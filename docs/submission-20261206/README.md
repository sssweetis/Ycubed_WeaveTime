# 初赛技术材料交付（2026-12-06）

> 负责人：李丹阳
> 汇总/上传：方可圆
> 状态：初赛材料收尾，不再新增功能；本目录只含文档与证据，没有修改网站、线上配置、Agent、运行时或 Skill。

## 1. 交付文件

最终只交付评委可读的 PDF 和必要生成源文件；Word 仅作为生成中间产物，不重复打包进交付压缩包。

| 文件 | 内容 |
|---|---|
| `01-作品介绍-技术部分.pdf` | 作品简介与一句话价值、痛点/场景、Agent 编排、工作流架构、模型与资产、AgentArts 实测状态、指标、安全/成本/局限/规划 |
| `02-最终回归与效果指标.pdf` | 后端 292、桥 32、E2E 13/13、边界 20/20、评测 30/30、Fingerprint；AgentArts 实测状态与 Playground 工单 |
| `03-接口说明.pdf` | 现有接口冻结说明、`/api/plan` 契约、`/api/chat` 四态、错误码；不新增接口 |
| `04-AgentArts证据目录.pdf` | current 当前实测 + 控制台截图、historical 历史诊断、status 队长同步、缺失项、已知 Bug、复现方式 |
| `assets/architecture.png` | 工作流架构图 |
| `build_docs.py` + `convert_pdf.py` | 文档生成源文件（DOCX → PDF） |
| `../evidence/agentarts-20261206/` | 当前实测证据、历史诊断、队长同步摘要、`snapshot.json`、README |

## 2. 当前实测状态（2026-12-06 16:11–16:35）

**统一口径：本地回归全部通过；MaaS 与 Runtime Invocation 模型调用已打通；排程 Skill 未在当前运行时加载；控制面仍为 v13、v14 未证实；Playground 平台已知 Bug 未修复；网站已由队长确认恢复，本诊断机未复测；线上仍 local。**

| 检查项 | 结论 | 依据 |
|---|---|---|
| 本地回归 | **通过** | commit `f78b65a`（合并 main `42b2c22` 后），回归时工作区干净；后端 292、桥 32、E2E 13/13、边界 20/20、评测 30/30、Fingerprint 一致 |
| MaaS 连通性 | **通过** | HTTP 200，GLM-5.3 返回 `OK`；CSMS `maas-key` 状态 `ENABLED`；原始响应见 `03-maas-raw-response.json` |
| Runtime Invocation（模型调用） | **通过** | “只回复 OK”返回 `assistant_message=OK` |
| Runtime Invocation（排程 Skill） | **未通过** | `skill_tool` 返回 `Skill not found: weavetime-schedule-v2`；`schedule_draft=[]`，`written=false` |
| v14 / Latest -> v14 | **未证实** | 控制台截图与 API 查询均显示 v13，版本列表 v1–v13，没有 v14 |
| Playground | **平台已知 Bug** | 工单 `TS202612036HEWY7E6OW3U` / `BUG2026112604923`，当前未修复；不重复测试 |
| 网站主流程 | **local 模式通过** | 2026-12-06 本机复测：首页→真实模式方案→确认→周计划；线上 `planApi.mode=local`，未走 AgentArts proxy |
| 线上模式 | **仍为 local** | 未切 proxy；未改网站；未删 Agent/运行时/Skill |

> 不能写成“AgentArts 已全部通过”或“端到端全部通过”。

### 2.1 与队长同步的差异

队长同步称 Skill 已确认、Latest -> v14；但控制台截图与同一 AK/SK 的 API 查询都显示 v13，版本列表仅有 v1–v13，且同一运行时的 `skill_tool` 仍返回 `Skill not found`。需要队长确认 v14/Skill 是否在另一个账号、工作空间或区域，或尚未真正发布到本运行时。

## 3. 证据目录结构

```text
docs/evidence/agentarts-20261206/
├─ current/      当前实测 + 控制台截图 + 网站主流程：01 短调用 OK、02 排程 Skill 缺失、03 MaaS 200、04 控制面 v13、05 本地回归、06~11 控制台原图、12~15 网站流程
├─ historical/   历史诊断：20261206-a01~a11、historical-01~06
├─ status/       队长文字同步摘要 a12（非控制台证据）
├─ README.md
├─ snapshot.json 14:27 只读快照（历史）
├─ collect_snapshot.py / make_evidence.py   历史快照生成
└─ make_current_evidence.py                 当前实测证据页生成
```

a01–a11 只作为历史诊断过程，不再作为当前结论；a12 只是文字状态摘要，不是控制台证据。

## 4. 需要补交的截图/证据

| 缺失项 | 当前情况 | 补交方式 |
|---|---|---|
| v14 版本详情 | 控制台与 API 均只有 v13 | 如确实存在 v14，补版本页截图；否则以 v13 归档 |
| Latest -> v14 | 控制台 Latest -> v13 | 同上；如无 v14，请确认以 v13 归档 |
| 工作空间确认 | 当前查询为 `default` | 若 v14 在别的空间，给出空间名称/ID 与运行时名称 |

控制台配置截图已收到（版本列表、运行时 Latest、Agent/模型/Skill、工单），见 `current/06`~`11`。网站主流程截图已在本机实测并保存，见 `current/12`~`15`；线上后端为 local，不是 AgentArts proxy。MaaS 直连 200 已有本机实测页 `current/03-maas-direct-200.png`；如评委强制要求控制台截图，再补 MaaS 侧截图。

## 5. 复现

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime

# 当前实测证据页与 PNG
python docs\evidence\agentarts-20261206\make_current_evidence.py

# 本地最终回归（干净工作区）
python backend\tools\final_regression.py

# 重新生成 PDF
python docs\submission-20261206\build_docs.py
python docs\submission-20261206\convert_pdf.py
```

`make_current_evidence.py` 只读生成证据页；`final_regression.py` 只跑测试并写回归报告；均不修改运行时、Agent、Skill 或线上配置。
