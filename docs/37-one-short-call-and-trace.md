# 一次短调用与 Trace 取证（操作手册）

> 负责人：李丹阳　日期：2026-11-14
> 适用：AgentArts 里已注册 `schedule_week`、`validate_plan`，ECS 已重新部署并配置工具令牌。
> 目标：**只调用一次模型**，拿到「返回 JSON + Trace 截图 + 延迟/用量」四类证据。
> 令牌策略：队长决定沿用现有令牌，不轮换；AgentArts Header 与服务器 env 保持一致即可。

---

## 0. 先确认三件事

| 检查 | 命令/位置 | 通过标准 |
|---|---|---|
| ECS 已部署最新代码 | 本机 `python backend/tools/check_remote.py --base http://1.95.90.149:8000` | 5 项全 PASS |
| 令牌已生效 | 同上 | `[PASS] 鉴权 无令牌返回 401` |
| AgentArts 工具鉴权 | 控制台两个工具的 Header | `X-WeaveTime-Token` = 服务器当前令牌（部署脚本可能生成了新令牌，必须同步更新） |

> **注意**：本轮不换密钥。部署脚本默认保留/提示输入现有令牌，不会自动生成；
> 如果确实执行过 `GENERATE_TOKEN=1`，必须把新令牌同步到 AgentArts 两个工具的 Header。
> 在服务器执行 `sudo grep '^WEAVETIME_TOOL_TOKEN=' /etc/weavetime/weavetime.env`
> 可以核对当前值（只在本地看，不要贴群/截图）。

---

## 1. 在 AgentArts 里发起唯一一次调用

1. 打开智能体 → **编排/调试** 页面（不是“发布”页）。
2. 模型选 **GLM-5.3**，关闭「深度思考/深度推理」；温度用默认值。
3. 确认工具列表里有 `schedule_week`，并且描述是 `docs/36` 第 4.1 节那段。
4. 在对话框粘贴下面这条（**只发一次，不要重试、不要点重新生成**）：

```
本周五前交实验报告，预计4小时；周三19:00-21:00社团；每天最多学习6小时。请排本周计划。
```

5. 等待回答结束。一次模型调用内部可能先后调用 `schedule_week` 和 `validate_plan`，
   这是正常的，**不要因为调用了两个工具就再发一次**。

---

## 2. 保存四类证据

### 2.1 工具配置截图

截两个工具的配置页，能看到：工具名、URL、方法、Header 名、参数结构。
**把令牌值打码**（只留 `X-WeaveTime-Token: ****`）。

命名：`docs/evidence/agentarts/20261114-a10-tool-config.png`

### 2.2 对话结果截图

截最终回答，能看出它给出了具体时间块，而不是只列待办。

命名：`docs/evidence/agentarts/20261114-a11-short-call-answer.png`

### 2.3 Trace / 观测截图

在本次运行的详情里找「观测」「调用链」「Trace」或「运行详情」：

1. 展开 `schedule_week` 节点；
2. 截图要同时包含：工具名、输入参数、返回状态、耗时（latency）；
3. 如果有 token 用量，也一起截进来；
4. 展开 `validate_plan`（如果调用了）再截一张。

命名：
- `docs/evidence/agentarts/20261114-a12-trace-schedule.png`
- `docs/evidence/agentarts/20261114-a13-trace-validate.png`（如有）

> 控制台里看不到 Trace 时：截「运行详情/调用记录」里展开的工具节点，效果等价；
> 不要用本地日志冒充 Trace。

### 2.4 返回 JSON + 延迟（脚本，不消耗模型 token）

在仓库根目录执行：

```powershell
$env:WEAVETIME_TOOL_TOKEN="<服务器当前令牌>"
python backend/tools/capture_tool_call.py --base http://1.95.90.149:8000 --label agentarts-verify
```

输出：`docs/evidence/agentarts/20261114-tool-call-agentarts-verify.json`

里面有：请求、完整响应、HTTP 状态、`latency_ms`。**不含令牌**。

> 这个脚本是直接调 HTTP 端点，用来证明“接口返回结构正确、延迟可复现”；
> 它不能替代 AgentArts 的 Trace 截图，两者一起提交。

---

## 3. 填部署记录

在 `docs/35-agentarts-evidence.md` 第 6 节补齐：

```markdown
| 日期 | 2026-11-14 |
| 部署 commit | <ECS 上 git rev-parse --short HEAD> |
| 公网地址 | http://1.95.90.149:8000 |
| 短调用输入 | 本周五前交实验报告，预计4小时；周三19:00-21:00社团；每天最多学习6小时。 |
| schedule_week | 成功，<n> 个时间块，<latency> ms |
| validate_plan | 成功/未调用，errorCount=<n> |
| Trace 截图 | docs/evidence/agentarts/20261114-a12-trace-schedule.png |
| 备注 | 令牌已打码；只调用一次模型 |
```

---

## 4. 常见问题

| 现象 | 处理 |
|---|---|
| 模型只聊天、不调工具 | 在输入后加一句“请调用 schedule_week 工具”，**仍然只发一次**；或检查工具描述是否包含“必须调用” |
| 401 | AgentArts Header 与服务器令牌不一致；更新 Header 后**重新发一次**（这次算重试，需要说明） |
| 400 SCHEMA_ERROR | 看 `details[].path`；这是参数结构问题，不是模型问题，修正工具参数定义后再调 |
| 工具返回旧结果（没有 90 分钟上限/休息缓冲） | ECS 还是旧构建；先重新部署，再调 |
| Trace 里没有工具节点 | 工具没被真正调用；不要补截图，先修工具配置 |

---

## 5. 成本与合规

- 只调用 **1 次**模型；脚本调用不计模型 token。
- 截图里不得出现：令牌、AK/SK、手机号、学号、真实日历。
- 证据文件命名统一 `YYYYMMDD-aNN-描述.png`，放在 `docs/evidence/agentarts/`。
