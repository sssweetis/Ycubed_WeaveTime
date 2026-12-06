# AgentArts 证据目录（2026-12-06）

> 运行时：`managed-weavetime-planner-v0`
> 采集时间：2026-12-06 14:27（Asia/Shanghai）
> 采集方式：AgentArts 控制面只读 API、AgentIdentity/CSMS 只读 API、LTS 日志查询
> 敏感信息：不含 AK/SK、API Key、手机号；账号 ID 已打码；环境变量只列名称不列值

## 0. 统一口径

**配置完成，但当前平台运行未完全通过。**

具体来说：

- Agent、运行时、模型、Skill 的“配置项”存在；
- 当前 MaaS Key 对应的 CSMS 凭据处于 **FROZEN**，MaaS 直连 401；
- 运行时沙箱找不到 `weavetime-schedule-v2`，LTS 报 `Skill not found`；
- 当前最新版本是 **v13**，**v14 未创建**，`Latest` 指向 v13；
- 因此不能写成“AgentArts 已全部通过”。

## 1. 当前状态截图（本次采集）

| 文件 | 内容 | 状态 |
|---|---|---|
| `20261206-a01-runtime-config.png` | 运行时名称、状态、v13、访问域名、调用配置、委托、模型、Skill 绑定、环境变量键名 | 配置存在 |
| `20261206-a02-versions-latest.png` | 版本列表 v13–v1；Latest 的 `target_version_name = v13` | **v14 缺失** |
| `20261206-a03-agent-model-skill.png` | Agent `weavetime-planner-v0`、GLM-5.3、IAM、Skill `weavetime-schedule-v2`、allowed_tools 为空 | 配置存在 |
| `20261206-a04-maas-frozen.png` | `maas-key` CSMS 状态 FROZEN；MaaS 直连 401 ModelArts.81003 | **当前不可用** |
| `20261206-a05-skill-not-found.png` | LTS：`Skill not found: weavetime-schedule-v2`（2026-12-03 23:59:56） | **运行未通过** |
| `20261206-a06-tooloutput-success.png` | 历史 ToolOutput 成功：`plan.blocks`（2026-12-02 23:20:24） | 历史成功，非当前 |
| `20261206-a07-usage-success.png` | 历史 GLM-5.3 用量：24,686/292/24,978；25,425/147/25,572；81,007/4,086/85,093 | 历史成功，Key 冻结前 |
| `20261206-a08-status-summary.png` | 配置/运行/Key/Skill/v14/网站/工单的统一状态表 | **不得表述为全部通过** |
| `20261206-a09-v14-missing.png` | v14 未创建、Latest 仍 v13；需队长补 v14 与 Latest 截图 | **缺失，待补** |
| `20261206-a10-maas-success-missing.png` | 当前 MaaS 直连成功截图缺失；历史成功仅作参考 | **缺失，待补** |
| `20261206-a11-ticket-known-bugs.png` | 工单号待提供；已知 Bug 列表与建议工单描述 | 工单号待补 |

## 2. 历史控制台截图（仅证明曾配置，不代表当前）

| 文件 | 内容 | 说明 |
|---|---|---|
| `historical-01-runtime-console-logs.png` | 运行时详情/日志（2026-10-29） | 历史控制台截图 |
| `historical-02-agent-console-detail.png` | Agent 详情（2026-10-29） | 历史控制台截图 |
| `historical-03-runtime-version-v3.png` | 运行时 v3 配置（2026-11-03） | 历史版本，不是 v13/v14 |
| `historical-04-runtime-versions.png` | 运行时版本列表（2026-11-03） | 历史版本列表 |
| `historical-05-agent-schedule-test.png` | Agent 排程测试（2026-10-30） | 历史测试截图 |
| `historical-06-glm-json.png` | GLM JSON 返回（2026-11-03） | 历史模型返回 |

> 这些截图只用于说明“历史上曾完成配置/测试”，不能作为 2026-12-06 当前 v13/v14 的通过证据。

## 3. 当前缺失的证据（需队长/方可圆补交）

1. **v14 与 Latest -> v14 的控制台截图**
   - 当前控制面版本列表没有 v14，Latest 仍指向 v13。
   - 需要：运行时“编辑 → 保存为新版本 v14”，并把访问方式 `Latest` 指向 v14，截两张图。
2. **MaaS Key 直连成功的当前截图**
   - 当前 `maas-key` CSMS 状态 FROZEN，MaaS 直连 401。
   - 需要：解冻/更新 Key 后，直接调用 MaaS 成功（HTTP 200）的截图；不要把历史运行时成功写成“当前直连成功”。
3. **AgentArts 工单号**
   - 当前材料中没有工单号；需要队长提供，或按 `20261206-a11` 的建议描述提交后回填。
4. **当前控制台配置截图**
   - 本次控制台登录受 MFA 限制，当前配置证据使用控制面 API 只读快照（a01–a03）。
   - 如评审强制要求控制台截图，请队长登录后补 a01–a03 对应的控制台页面截图。
5. **网站主流程当前复测**
   - 诊断机访问 `1.95.90.149:80/8000` 超时；历史 v3 通过证据在 `docs/evidence/v3-20261129/`。
   - 需要在可达网络环境按 `docs/53-team-self-check-and-evidence.md` 复测并截图。

## 4. 已知 Bug / 阻塞

| 编号 | 现象 | 证据 | 影响 |
|---|---|---|---|
| AA-01 | `maas-key` CSMS 凭据 FROZEN，MaaS 直连 401 ModelArts.81003 | `a04` | 模型无法调用，Agent 无法完成推理 |
| AA-02 | 运行时 LTS：`Skill not found: weavetime-schedule-v2` | `a05` | 排程意图无法调用 Skill，返回“排程服务调用失败” |
| AA-03 | v14 未创建，Latest 仍 v13 | `a02` / `a09` | 不满足“v14 + Latest -> v14”证据要求 |
| AA-04 | 网站 `1.95.90.149:80/8000` 从诊断机不可达 | `a08` | 当前网站主流程未能复测 |

建议工单描述：

> AgentArts 运行时 `managed-weavetime-planner-v0` 的 `maas-key` 凭据被冻结，MaaS 调用返回 401 ModelArts.81003；同时运行时沙箱提示 `Skill not found: weavetime-schedule-v2`。请协助解冻凭据、确认 Skill 安装/绑定，并提供 v14 版本与 Latest 指向 v14 的配置证据。

## 5. 复现方式

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime
python docs\evidence\agentarts-20261206\collect_snapshot.py
python docs\evidence\agentarts-20261206\make_evidence.py
```

`collect_snapshot.py` 只读查询控制面/Identity/CSMS，并做脱敏；`make_evidence.py` 用当前快照生成 HTML 与 PNG。
两个脚本都不修改 AgentArts 运行时、Agent、Skill 或线上配置。

## 6. 文件清单

- `snapshot.json`：本次只读快照（脱敏）
- `collect_snapshot.py`：快照采集脚本
- `make_evidence.py`：证据页/截图生成脚本
- `20261206-a01` ~ `a11`：当前状态证据（PNG + HTML）
- `historical-01` ~ `historical-06`：历史控制台截图

> 再次强调：`a01`–`a03` 是“配置完成”证据；`a04`、`a05`、`a09`、`a10` 是“当前未通过/缺失”证据。材料中必须同时保留这两类，不能只截成功项。
