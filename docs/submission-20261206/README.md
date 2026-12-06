# 初赛技术材料交付（2026-12-06）

> 负责人：李丹阳
> 汇总/上传：方可圆
> 状态：初赛材料收尾，不再新增功能；本目录只含文档与证据，没有修改网站、线上配置、Agent、运行时或 Skill。

## 1. 交付文件

| 文件 | 内容 | 格式 |
|---|---|---|
| `01-作品介绍-技术部分.docx` / `.pdf` | 作品简介与一句话价值、痛点/场景、Agent 编排、工作流架构、模型与资产、AgentArts 配置、最新状态、指标、安全/成本/局限/规划 | Word + PDF |
| `02-最终回归与效果指标.docx` / `.pdf` | 274 后端、32 桥、13/13 E2E、20/20 边界、30/30 评测、28 附件、11 proxy；AgentArts 最新状态与 Playground 工单 | Word + PDF |
| `03-接口说明.docx` / `.pdf` | 现有接口冻结说明、`/api/plan` 契约、`/api/chat` 四态、错误码；不新增接口 | Word + PDF |
| `04-AgentArts证据目录.docx` / `.pdf` | a12 队长最新同步、当前/历史证据、缺失项、已知 Bug、复现方式 | Word + PDF |
| `05-给方可圆的需求清单.docx` / `.pdf` | 需要方可圆/队长补充的团队信息与证据清单 | Word + PDF |
| `assets/architecture.png` | 工作流架构图 | PNG |
| `../evidence/agentarts-20261206/` | a01–a12 证据、历史截图、`snapshot.json`、README | 目录 |

## 2. 最新状态（队长 2026-12-06 同步）

- **MaaS Key 已处理**：直连 MaaS HTTP 200，能触发模型响应；此前空输出主要是 `max_tokens` 被 reasoning 消耗，以及 PowerShell 中文字符显示问题，不是 Key 失效。
- **Skill / 运行时已确认**：Skill `weavetime-schedule-v2`；运行时 `Latest` 已指向 **v14**；不再按 Skill 缺失/版本未生效排查。
- **ECS / 网站已恢复**：`1.95.90.149:22` 可连接，`:80` HTTP 200，`:8000/healthz` HTTP 200；网站已恢复。本诊断机网络路径仍超时，不代表功能问题。
- **Playground 平台已知 Bug**：仍卡住，新建最小智能体也能复现；华为云工程师确认平台已知问题，工单 **BUG2026112604923**，当前未修复；不是网页、MaaS Key 或桥接代码导致。
- **线上继续 local**：不切 proxy；不改网站；不删 Agent/运行时/Skill；保留桥接代码和分支。

## 3. 统一口径

**本地回归全部通过；AgentArts 配置已更新（MaaS 200、Skill 确认、Latest -> v14）；当前阻塞是 Playground 平台已知 Bug（工单 BUG2026112604923）；Runtime Invocation 待 IAM 工作空间授权；网站已由队长确认恢复，本诊断机未复测；线上仍 local。**

- 本地：后端 274、桥 32、E2E 13/13、边界 20/20、评测 30/30、附件 28、proxy 11 全通过（2026-12-06，代码 commit `e6e981d`）。
- 历史成功：2026-12-02 ToolOutput 返回 `plan.blocks`；2026-12-03 模型用量 24,686/292、25,425/147、81,007/4,086。
- 此前 a01–a11 的 v13/FROZEN/Skill not found 是 14:27 控制面采集快照，已由队长同步覆盖；最终以 a12 为准。

> 不能写成“AgentArts 已全部通过”或“端到端全部通过”。

## 4. 需要补交的截图/证据

| 缺失项 | 当前情况 | 补交方式 |
|---|---|---|
| v14 与 Latest -> v14 截图 | 队长已确认 v14/Latest | 补两张控制台截图：v14 详情 + Latest 的 `target_version_name = v14` |
| MaaS Key 直连成功截图 | 队长已确认直连 200 | 补 HTTP 200 + 模型返回截图 |
| AgentArts 工单号 | 已提供 **BUG2026112604923** | 确认写入材料；平台 Playground 已知 Bug |
| 当前控制台配置截图 | 登录受 MFA 限制，本次用控制面 API 快照 | 队长登录后补运行时/Agent/模型/Skill 页面 |
| 网站主流程当前复测 | 队长确认恢复；本机超时 | 在可达网络按 `docs/53` 复测并截图 |

## 5. 下一步（等 IAM 工作空间授权后）

1. Runtime Invocation 测“只回复 OK”：必须返回 200 + 最终输出。
2. 测“明天下午三点开会一小时”。
3. 确认 ToolOutput 只出现一次。
4. 再验证 `/plan` 和 `/api/chat`。
5. 线上继续 local；Playground 平台 Bug 修复前不切 proxy。

## 6. 复现

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime
python backend\tools\final_regression.py
python docs\evidence\agentarts-20261206\collect_snapshot.py
python docs\evidence\agentarts-20261206\make_evidence.py
```

`collect_snapshot.py` 只读查询 AgentArts/Identity/CSMS 并脱敏；`make_evidence.py` 生成证据页/PNG；均不修改运行时、Agent、Skill 或线上配置。

## 7. 证据目录

详见 `docs/evidence/agentarts-20261206/README.md`。核心证据：

- `20261206-a12-captain-update.png`：队长最新状态同步（MaaS 200、v14/Latest、ECS 恢复、Playground 工单）；
- `20261206-a01-runtime-config.png`：14:27 运行时快照；
- `20261206-a02-versions-latest.png`：14:27 Latest -> v13 快照（已被队长同步覆盖）；
- `20261206-a03-agent-model-skill.png`：Agent/GLM-5.3/Skill 绑定；
- `20261206-a04-maas-frozen.png` / `a10`：14:27 MaaS 快照（队长已确认 200）；
- `20261206-a05-skill-not-found.png`：14:27 LTS 快照（队长已确认 Skill 生效）；
- `20261206-a06-tooloutput-success.png`：历史 ToolOutput 成功；
- `20261206-a07-usage-success.png`：历史模型用量；
- `20261206-a08-status-summary.png`：14:27 统一状态表；
- `20261206-a09-v14-missing.png`：14:27 v14 缺失快照（队长已确认 v14）；
- `20261206-a11-ticket-known-bugs.png`：此前工单页（最新工单 BUG2026112604923 见 a12）。
