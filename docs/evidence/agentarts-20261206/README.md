# AgentArts 证据目录（2026-12-06）

> 运行时：`managed-weavetime-planner-v0`
> 最新状态来源：队长 2026-12-06 同步（a12）
> 控制面采集：2026-12-06 14:27（Asia/Shanghai）
> 敏感信息：不含 AK/SK、API Key、手机号；账号 ID 已打码；环境变量只列名称不列值

## 0. 最新口径（队长 2026-12-06 同步）

**平台配置已更新；当前阻塞是 AgentArts Playground 平台已知 Bug，不是网页、MaaS Key 或桥接代码。**

- MaaS Key 已处理：直连 MaaS HTTP 200，能触发模型响应；此前空输出主要是 `max_tokens` 被 reasoning 消耗，以及 PowerShell 中文字符显示问题。
- Skill `weavetime-schedule-v2` 已确认；运行时 `Latest` 已指向 **v14**；不再按 Skill 缺失/版本未生效排查。
- ECS/网站已恢复：`1.95.90.149:22` 可连接，`:80` HTTP 200，`:8000/healthz` HTTP 200。
- Playground 仍卡住；新建最小智能体也能复现；华为云工程师确认平台已知问题，工单 **BUG2026112604923**；当前未修复。
- 线上继续 local；不切 proxy；不改网站；不删 Agent/运行时/Skill；保留桥接代码和分支。
- 下一步：等 IAM 工作空间授权后，用 Runtime Invocation 测“只回复 OK”200 + 最终输出、“明天下午三点开会一小时”、ToolOutput 只出现一次，再验证 `/plan` 与 `/api/chat`。

> a01–a11 是 14:27 的控制面采集快照，保留用于说明诊断过程；最新结论以 **a12** 和队长同步为准。

## 1. 最新状态证据

| 文件 | 内容 | 状态 |
|---|---|---|
| `20261206-a12-captain-update.png` | 队长最新同步：MaaS 200、v14/Latest、ECS 恢复、Playground 工单 BUG2026112604923、当前动作与下一步 | **最新结论 / 以此为准** |

## 2. 控制面采集快照（2026-12-06 14:27，历史诊断）

| 文件 | 内容 | 说明 |
|---|---|---|
| `20261206-a01-runtime-config.png` | 运行时 v13、访问域名、调用配置、模型、Skill 绑定 | 14:27 快照 |
| `20261206-a03-agent-model-skill.png` | Agent `weavetime-planner-v0`、GLM-5.3、IAM、Skill | 14:27 快照 |
| `20261206-a02-versions-latest.png` | 版本列表 v13–v1；Latest 的 `target_version_name = v13` | 14:27 快照；队长已确认最新 Latest -> v14 |
| `20261206-a04-maas-frozen.png` | `maas-key` CSMS FROZEN；MaaS 直连 401 | 14:27 快照；队长已确认直连 200 |
| `20261206-a05-skill-not-found.png` | LTS：`Skill not found: weavetime-schedule-v2` | 14:27 快照；队长已确认 Skill 生效 |
| `20261206-a08-status-summary.png` | 14:27 统一状态表 | 历史诊断 |
| `20261206-a09-v14-missing.png` | 14:27 v14 缺失说明 | 队长已确认 v14；需补截图 |
| `20261206-a10-maas-success-missing.png` | 14:27 MaaS 成功截图缺失 | 队长已确认 200；需补截图 |
| `20261206-a11-ticket-known-bugs.png` | 14:27 此前工单/Bug 页 | 最新工单 BUG2026112604923 见 a12 |

## 3. 历史成功证据

| 文件 | 内容 | 说明 |
|---|---|---|
| `20261206-a06-tooloutput-success.png` | 2026-12-02 ToolOutput 成功返回 `plan.blocks` | 历史成功 |
| `20261206-a07-usage-success.png` | 2026-12-03 GLM-5.3 用量：24,686/292、25,425/147、81,007/4,086 | 历史成功，Key 冻结前 |

> 历史成功只证明“曾经可用”；队长 2026-12-06 已确认最新状态，当前不再按 Skill 缺失排查。

## 4. 历史控制台截图（仅作历史参考）

| 文件 | 内容 | 说明 |
|---|---|---|
| `historical-01-runtime-console-logs.png` | 运行时详情/日志（2026-10-29） | 历史控制台截图 |
| `historical-02-agent-console-detail.png` | Agent 详情（2026-10-29） | 历史控制台截图 |
| `historical-03-runtime-version-v3.png` | 运行时 v3 配置（2026-11-03） | 历史版本，不是 v13/v14 |
| `historical-04-runtime-versions.png` | 运行时版本列表（2026-11-03） | 历史版本列表 |
| `historical-05-agent-schedule-test.png` | Agent 排程测试（2026-10-30） | 历史测试截图 |
| `historical-06-glm-json.png` | GLM JSON 返回（2026-11-03） | 历史模型返回 |

> 这些截图只用于说明“历史上曾完成配置/测试”，不能作为 2026-12-06 当前 v14 的通过证据。

## 5. 仍需补交的截图/证据

1. **v14 与 Latest -> v14 的控制台截图**
   - 队长已确认 v14/Latest；需要补两张图：v14 版本详情、访问方式 `Latest` 的 `target_version_name = v14`。
2. **MaaS Key 直连成功截图**
   - 队长已确认 HTTP 200；需要补一张 200 + 模型返回截图。
3. **AgentArts 工单号**
   - 已提供 **BUG2026112604923**（Playground 平台已知 Bug）；请确认写入材料。
4. **当前控制台配置截图**
   - 本次控制台登录受 MFA 限制，当前配置证据使用控制面 API 只读快照（a01–a03）。
   - 如评审强制要求控制台截图，请队长登录后补。
5. **网站主流程当前复测**
   - 队长确认 ECS/网站恢复；本诊断机网络路径仍超时，未在本地复测。
   - 需要在可达网络环境按 `docs/53-team-self-check-and-evidence.md` 复测并截图。

## 6. 已知 Bug / 工单

| 编号 | 现象 | 状态 |
|---|---|---|
| AA-01 | 此前 MaaS 401 / 空输出 | 队长已处理，直连 200；空输出主要因 `max_tokens` 被 reasoning 消耗 + PowerShell 中文显示 |
| AA-02 | 此前 LTS `Skill not found` | 队长已确认 `weavetime-schedule-v2` 生效 |
| AA-03 | 此前 v14 未创建 | 队长已确认 `Latest -> v14`；需补截图 |
| AA-04 | AgentArts Playground 卡住；新建最小智能体也复现 | 平台已知 Bug；工单 **BUG2026112604923**；未修复 |
| AA-05 | 网站从本诊断机不可达 | 队长确认 `:80/:8000` 恢复；本机网络路径问题 |

最新工单：

```text
BUG2026112604923
问题：AgentArts Playground 卡住；新建最小智能体也能复现。
华为云工程师确认是平台已知问题，当前未修复。
影响：不能依赖 Playground 做验收；改用 Runtime Invocation 接口测试。
说明：不是我们的网页、MaaS Key 或桥接代码导致。
```

## 7. 复现方式

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime
python docs\evidence\agentarts-20261206\collect_snapshot.py
python docs\evidence\agentarts-20261206\make_evidence.py
```

`collect_snapshot.py` 只读查询控制面/Identity/CSMS，并做脱敏；`make_evidence.py` 用当前快照生成 HTML 与 PNG。
两个脚本都不修改 AgentArts 运行时、Agent、Skill 或线上配置。

## 8. 文件清单

- `20261206-a12-captain-update.png/html`：队长最新状态同步
- `20261206-a01` ~ `a11`：14:27 控制面采集快照（历史诊断）
- `historical-01` ~ `historical-06`：历史控制台截图
- `snapshot.json`：14:27 只读快照（脱敏）
- `collect_snapshot.py` / `make_evidence.py`：证据采集与生成脚本
