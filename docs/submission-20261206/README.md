# 初赛技术材料交付（2026-12-06）

> 负责人：李丹阳
> 汇总/上传：方可圆
> 状态：初赛材料收尾，不再新增功能；本目录只含文档与证据，没有修改网站、线上配置、Agent、运行时或 Skill。

## 1. 交付文件

| 文件 | 内容 | 格式 |
|---|---|---|
| `01-作品介绍-技术部分.docx` / `.pdf` | 作品简介与一句话价值、痛点/场景、Agent 编排、工作流架构、模型与资产、AgentArts 配置、当前状态、指标、安全/成本/局限/规划 | Word + PDF |
| `02-最终回归与效果指标.docx` / `.pdf` | 274 后端、32 桥、13/13 E2E、20/20 边界、30/30 评测、28 附件、11 proxy；AgentArts 当前阻塞 | Word + PDF |
| `03-接口说明.docx` / `.pdf` | 现有接口冻结说明、`/api/plan` 契约、`/api/chat` 四态、错误码；不新增接口 | Word + PDF |
| `04-AgentArts证据目录.docx` / `.pdf` | 当前状态截图、历史成功证据、缺失项、已知 Bug、复现方式 | Word + PDF |
| `05-给方可圆的需求清单.docx` / `.pdf` | 需要方可圆/队长补充的团队信息与证据清单 | Word + PDF |
| `assets/architecture.png` | 工作流架构图 | PNG |
| `../evidence/agentarts-20261206/` | a01–a11 当前证据、历史截图、snapshot.json、README | 目录 |

## 2. 统一口径（必须遵守）

**本地回归全部通过；AgentArts 配置完成，但当前平台运行未完全通过；网站主流程当前未复测。**

- 本地：后端 274、桥 32、E2E 13/13、边界 20/20、评测 30/30、附件 28、proxy 11 全通过（2026-12-06，commit `e6e981d`）。
- AgentArts：
  - 运行时/Agent/模型/Skill 配置存在（v13、GLM-5.3、IAM、weavetime-schedule-v2）；
  - `maas-key` 的 CSMS 凭据 **FROZEN**，MaaS 直连 **401 ModelArts.81003**；
  - 运行时 LTS：**Skill not found: weavetime-schedule-v2**；
  - **v14 未创建**，Latest 仍指向 **v13**；
  - 历史成功：2026-12-02 ToolOutput 返回 plan.blocks；2026-12-03 模型用量 24,686/292、25,425/147、81,007/4,086。
- 网站：诊断机访问 `1.95.90.149:80/8000` 超时；历史 v3 B-05/B-06 通过，2026-12-06 未复测。

> 不能写成“AgentArts 已全部通过”或“端到端全部通过”。历史成功证据只能标注为历史。

## 3. 需要补交的证据（缺一不可）

| 缺失项 | 当前情况 | 补交方式 |
|---|---|---|
| v14 与 Latest -> v14 截图 | v14 未创建，Latest -> v13 | 队长在控制台“编辑 → 保存为新版本 v14”，Latest 指向 v14，截两张图 |
| MaaS Key 直连成功截图 | CSMS FROZEN，直连 401 | 解冻/更新 `maas-key`，直连 MaaS 200 截图 |
| AgentArts 工单号 | 未找到 | 队长提供，或按 `04` 中建议描述提交后回填 |
| 当前控制台配置截图 | 登录受 MFA 限制，本次用 API 快照 | 队长登录后补运行时/Agent/模型/Skill 页面 |
| 网站主流程当前复测 | 诊断机网络超时 | 在可达网络按 `docs/53` 复测并截图 |

## 4. 复现

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime
python backend\tools\final_regression.py
python docs\evidence\agentarts-20261206\collect_snapshot.py
python docs\evidence\agentarts-20261206\make_evidence.py
```

`collect_snapshot.py` 只读查询 AgentArts/Identity/CSMS 并脱敏；`make_evidence.py` 生成证据页/PNG；均不修改运行时、Agent、Skill 或线上配置。

## 5. 证据目录

详见 `docs/evidence/agentarts-20261206/README.md`。核心证据：

- `20261206-a01-runtime-config.png`：运行时 v13 配置；
- `20261206-a02-versions-latest.png`：v14 缺失、Latest -> v13；
- `20261206-a03-agent-model-skill.png`：Agent/GLM-5.3/Skill 绑定；
- `20261206-a04-maas-frozen.png`：MaaS Key FROZEN / 401；
- `20261206-a05-skill-not-found.png`：LTS Skill not found；
- `20261206-a06-tooloutput-success.png`：历史 ToolOutput 成功；
- `20261206-a07-usage-success.png`：历史模型用量；
- `20261206-a08-status-summary.png`：统一状态表；
- `20261206-a09-v14-missing.png`：v14 缺失说明；
- `20261206-a10-maas-success-missing.png`：MaaS 直连成功截图缺失；
- `20261206-a11-ticket-known-bugs.png`：工单/已知 Bug。
