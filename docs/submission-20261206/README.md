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
| `04-AgentArts证据目录.pdf` | current 当前实测 + 控制台/网站截图、historical 历史诊断、已知 Bug、复现方式 |
| `assets/architecture.png` | 工作流架构图 |
| `build_docs.py` + `convert_pdf.py` | 文档生成源文件（DOCX → PDF） |
| `证据/agentarts-20261206/` | 当前实测证据、控制台/网站截图、历史诊断、`snapshot.json`、README |

## 2. 当前实测状态（2026-12-06）

**统一口径：本地回归全部通过；MaaS 与 Runtime Invocation 模型调用已打通；v13 上排程 Skill 未加载；网站 local 模式主流程通过；Playground 平台已知 Bug 未修复；线上仍 local。**

| 检查项 | 结论 | 依据 |
|---|---|---|
| 本地回归 | **通过** | commit `f78b65a`（合并 main `42b2c22` 后），回归时工作区干净；后端 292、桥 32、E2E 13/13、边界 20/20、评测 30/30、Fingerprint 一致 |
| MaaS 连通性 | **通过** | HTTP 200，GLM-5.3 返回 `OK`；CSMS `maas-key` 状态 `ENABLED`；原始响应见 `03-maas-raw-response.json` |
| Runtime Invocation（模型调用） | **通过** | “只回复 OK”返回 `assistant_message=OK` |
| Runtime Invocation（排程 Skill） | **未通过** | `skill_tool` 返回 `Skill not found: weavetime-schedule-v2`；`schedule_draft=[]`，`written=false` |
| 运行时版本 / Latest | **已确认** | 控制台截图与 API 查询均为 v13，Latest -> v13 |
| Playground | **平台已知 Bug** | 工单 `TS202612036HEWY7E6OW3U` / `BUG2026112604923`，当前未修复；不重复测试 |
| 网站主流程 | **local 模式通过** | 2026-12-06 本机复测：首页→真实模式方案→确认→周计划；线上 `planApi.mode=local`，未走 AgentArts proxy |
| 线上模式 | **仍为 local** | 未切 proxy；未改网站；未删 Agent/运行时/Skill |

> 不能写成“AgentArts 已全部通过”或“端到端全部通过”。

### 2.1 技术结论

- 运行时与访问方式：v13，Latest -> v13。
- Skill：`weavetime-schedule-v2` 已在 AgentArts 配置中绑定，但运行时 `skill_tool` 返回 `Skill not found`；排程结果为 `not_run`，未写日历。
- 网站：local 模式主流程通过，但未走 AgentArts proxy。
- Playground：平台已知 Bug，工单 `TS202612036HEWY7E6OW3U` / `BUG2026112604923`。

## 3. 证据目录结构

```text
证据/agentarts-20261206/
├─ current/      当前实测 + 控制台截图 + 网站主流程：01 短调用 OK、02 排程 Skill 缺失、03 MaaS 连通性、04 控制面 v13、05 本地回归、06~11 控制台原图、12~15 网站流程
├─ historical/   历史诊断：20261206-a01~a11、historical-01~06
├─ status/       早期文字同步摘要（历史，不作为结论）
├─ README.md
├─ snapshot.json 14:27 只读快照（历史）
├─ collect_snapshot.py / make_evidence.py   历史快照生成
├─ make_current_evidence.py                 当前实测证据页生成
└─ record_maas_call.py                      MaaS 原始响应记录
```

a01–a11 只作为历史诊断过程，不再作为当前结论。

## 4. 证据完整性

- 控制台：版本列表、运行时 Latest、Agent/模型/Skill、工单截图，见 `current/06`~`11`。
- 网站：首页、真实模式方案、确认、周计划，见 `current/12`~`15`。
- MaaS：整理卡 `current/03-maas-direct-200.png` + 原始响应 `current/03-maas-raw-response.json`。
- 版本：最终确认 v13，Latest -> v13；无需再补版本截图。

## 5. 复现

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime

# 当前实测证据页与 PNG
python docs\evidence\agentarts-20261206\make_current_evidence.py

# 记录 MaaS 原始响应（脱敏）
python docs\evidence\agentarts-20261206\record_maas_call.py

# 本地最终回归（干净工作区）
python backend\tools\final_regression.py

# 重新生成 PDF
python docs\submission-20261206\build_docs.py
python docs\submission-20261206\convert_pdf.py
```

`make_current_evidence.py` 只读生成证据页；`final_regression.py` 只跑测试并写回归报告；均不修改运行时、Agent、Skill 或线上配置。
