# AgentArts 证据目录（2026-12-06）

> 运行时：`managed-weavetime-planner-v0`（ID `203f13e3-74b5-4dd2-a0a0-eb48df25551a`，region `cn-southwest-2`，workspace `default`）
> 当前实测：2026-12-06 16:11–16:35（Asia/Shanghai）
> 敏感信息：不含 AK/SK、API Key、手机号；账号 ID 已打码；环境变量只列名称不列值

## 0. 先看结论：哪些通过、哪些没通过

| 检查项 | 当前结论 | 依据 |
|---|---|---|
| 本地回归（后端 / 桥 / E2E / 边界 / 评测 / Fingerprint） | **通过** | commit `f78b65a`，回归时工作区干净；`current/05-local-regression.png` |
| MaaS Key 直连 | **通过** | HTTP 200，模型返回 `OK`；`current/03-maas-direct-200.png` |
| Runtime Invocation 鉴权 + 模型调用 | **通过** | “只回复 OK”返回 `assistant_message=OK`；`current/01-runtime-invocation-ok.png` |
| Runtime Invocation 排程 Skill | **未通过** | `skill_tool` 返回 `Skill not found: weavetime-schedule-v2`；`current/02-schedule-blocked.png` |
| v14 / Latest -> v14 | **未证实** | 同一 AK/SK 查询控制面仍为 v13，版本列表 v1–v13，没有 v14；`current/04-control-plane-v13.png` |
| AgentArts Playground | **平台已知 Bug** | 工单 `BUG2026112604923`，当前未修复；不重复测试 |
| 线上模式 | **仍为 local** | 未切 proxy；未改网站；未删 Agent/运行时/Skill |

> 不能写成“AgentArts 已全部通过”或“端到端全部通过”。
> 也不能把 `current/` 的接口实测页写成控制台截图；控制台截图仍由队长补交（见第 4 节）。

### 0.1 与队长 2026-12-06 同步的差异

队长同步称：MaaS 直连 200、Skill `weavetime-schedule-v2` 已确认、Latest -> v14、ECS/网站恢复。

本次用队长提供的 AK/SK 实测：

- MaaS 直连 200、CSMS `maas-key` 状态 `ENABLED` —— **与同步一致**；
- Runtime Invocation 模型调用可以返回 `OK` —— **鉴权链路已打通**；
- 但控制面 `latest_version` 仍是 **v13**，版本列表只有 v1–v13，**没有 v14**；
- 同一运行时的 `skill_tool` 明确返回 **`Skill not found: weavetime-schedule-v2`**；
- 因此排程请求只能返回“排程服务调用失败”，`schedule_draft=[]`、`written=false`。

需要队长确认：

1. v14 是否发布到了**另一个账号 / 工作空间 / 区域**，或尚未真正发布到本运行时；
2. Skill 是否绑定在 v14 上、而当前实际运行的是 v13；
3. 补 v14 版本详情与 Latest 的 `target_version_name = v14` 控制台截图。

## 1. 当前证据（`current/`）

| 文件 | 内容 | 结论 |
|---|---|---|
| `current/01-runtime-invocation-ok.png/html` | WebSocket E2A `chat.send`，“只回复 OK”，结束帧 `succeeded/e2a.complete`，返回 `OK` | **通过** |
| `current/02-schedule-blocked.png/html` | “明天下午三点开会一小时”，ToolOutput 计数 1/1/1，`skill_tool` 返回 Skill not found；`/plan` 与 `/api/chat` 均安全失败 | **未通过**（Skill 未加载） |
| `current/03-maas-direct-200.png/html` | MaaS OpenAI 兼容接口直连 200，GLM-5.3 返回 `OK`，Key 长度 86、前缀 `8ho1` | **通过** |
| `current/04-control-plane-v13.png/html` | 控制面只读查询：latest v13、版本 v1–v13、无 v14；`maas-key` ENABLED | **未证实 v14** |
| `current/05-local-regression.png/html` | commit `f78b65a`、工作区干净；后端 292、桥 32、E2E 13/13、边界 20/20、评测 30/30、Fingerprint 一致 | **通过** |

## 2. 历史诊断快照（`historical/`，只说明过程，不作当前结论）

这些是 2026-12-06 14:27 的控制面采集快照和更早的控制台截图。保留它们是为了说明排查过程，**不能作为当前 v14 / Skill 生效 / 端到端通过的证据**。

| 文件 | 内容 | 时点 |
|---|---|---|
| `historical/20261206-a01-runtime-config.*` | 运行时 v13、访问域名、调用配置、模型、Skill 绑定 | 14:27 |
| `historical/20261206-a02-versions-latest.*` | 版本列表 v13–v1；Latest 的 `target_version_name=v13` | 14:27 |
| `historical/20261206-a03-agent-model-skill.*` | Agent `weavetime-planner-v0`、GLM-5.3、IAM、Skill | 14:27 |
| `historical/20261206-a04-maas-frozen.*` | `maas-key` FROZEN；MaaS 直连 401 | 14:27 |
| `historical/20261206-a05-skill-not-found.*` | LTS：`Skill not found: weavetime-schedule-v2` | 14:27 |
| `historical/20261206-a06-tooloutput-success.*` | 2026-12-02 ToolOutput 成功返回 `plan.blocks` | 历史成功 |
| `historical/20261206-a07-usage-success.*` | 2026-12-03 GLM-5.3 用量 24,686/292、25,425/147、81,007/4,086 | 历史成功 |
| `historical/20261206-a08-status-summary.*` | 14:27 统一状态表 | 14:27 |
| `historical/20261206-a09-v14-missing.*` | 14:27 v14 缺失说明 | 14:27 |
| `historical/20261206-a10-maas-success-missing.*` | 14:27 MaaS 成功截图缺失说明 | 14:27 |
| `historical/20261206-a11-ticket-known-bugs.*` | 此前工单/Bug 页 | 历史 |
| `historical/historical-01` ~ `06` | 2026-10/11 的控制台与测试截图 | 历史 |

## 3. 队长同步摘要（`status/`）

| 文件 | 内容 | 性质 |
|---|---|---|
| `status/20261206-a12-captain-update.png/html` | 队长 2026-12-06 同步：MaaS 200、Skill 确认、Latest -> v14、ECS 恢复、Playground 工单 | **文字状态摘要，不是控制台证据** |

> a12 只记录“队长说了什么”，不能替代 v14/Latest 的真实截图，也不能覆盖第 0 节的实测差异。

## 4. 仍需队长补交的截图/证据

1. **v14 版本详情**：控制台版本页，能看到 v14。
2. **Latest 的 `target_version_name = v14`**：访问方式/版本绑定页。
3. **当前 AgentArts 配置页**：运行时、Agent、模型、Skill 四个页面。
4. **当前网站主流程截图**：`1.95.90.149:80` 首页 → 输入 “明天下午三点开会一小时” → proposal/确认 → 日历。本诊断机网络路径仍超时，未本地复测。
5. 如果 v14 与 Skill 实际在另一个工作空间：请给出该工作空间的名称/ID，以及对应的运行时名称。

## 5. 已知 Bug / 工单

| 编号 | 现象 | 当前状态 |
|---|---|---|
| AA-01 | 此前 MaaS 401 / 空输出 | 已解决：Key 直连 200；空输出主要因 `max_tokens` 被 reasoning 消耗 + PowerShell 中文显示 |
| AA-02 | 此前 LTS `Skill not found` | **仍未解决**：2026-12-06 16:xx 实测仍返回 `Skill not found: weavetime-schedule-v2` |
| AA-03 | v14 未创建 | **仍未证实**：控制面仍为 v13，无 v14 |
| AA-04 | AgentArts Playground 卡住；新建最小智能体也复现 | 平台已知 Bug；工单 `BUG2026112604923`；未修复 |
| AA-05 | 网站从本诊断机不可达 | 队长确认 `:80/:8000` 恢复；本机网络路径问题，未复测 |

```text
工单：BUG2026112604923
问题：AgentArts Playground 卡住；新建最小智能体也能复现。
华为云工程师确认是平台已知问题，当前未修复。
影响：不能依赖 Playground 做验收；改用 Runtime Invocation 接口测试。
说明：不是我们的网页、MaaS Key 或桥接代码导致。
```

## 6. 复现方式

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime

# 当前实测证据页与 PNG
python docs\evidence\agentarts-20261206\make_current_evidence.py

# 历史 14:27 快照（只读；会重写 snapshot.json，默认不要覆盖历史数据）
python docs\evidence\agentarts-20261206\collect_snapshot.py
python docs\evidence\agentarts-20261206\make_evidence.py

# 本地最终回归
python backend\tools\final_regression.py
```

Runtime Invocation 相关脚本：

- `bridge/agentarts_ws_client.py`：WebSocket E2A 客户端（最小 Header 签名、模型配置、帧解析）；
- `bridge/probe_ws_tool_count.py`：排程调用与 ToolOutput 计数；
- `bridge/probe_csms.py`：CSMS / MaaS 只读检查。

这些脚本只读或只调用运行时，不修改 Agent、运行时、Skill 或线上配置。

## 7. 文件清单

- `current/01` ~ `05`：2026-12-06 当前实测证据（PNG + HTML）
- `historical/20261206-a01` ~ `a11`：14:27 控制面诊断快照（历史）
- `historical/historical-01` ~ `06`：更早的控制台截图（历史）
- `status/20261206-a12-*`：队长文字同步摘要（非控制台证据）
- `snapshot.json`：14:27 只读快照（脱敏，历史）
- `collect_snapshot.py` / `make_evidence.py`：历史快照采集与生成
- `make_current_evidence.py`：当前实测证据页生成
