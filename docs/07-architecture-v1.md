# WeaveTime 架构 v1.1

> 团队：Ycubed
> 版本：v1.1
> 日期：2026-11-04
> 负责人：方可圆
> 说明：本文只描述当前 MVP 的真实边界；未验收的能力统一标记为“待云端”或“后续”。

## 1. 架构目标

本版本覆盖大学生一周计划 Agent 的最小闭环：

- 用户输入本周目标、固定安排和任务；
- 前端只调用统一入口 `/api/plan`，不直接接触工具令牌或 AK/SK；
- 后端负责契约适配、确定性排程/校验、计划提交和 JSON 存储；
- AgentArts Managed Agents 负责理解、追问、任务分解和解释；
- 确定性 `schedule_week` 工具负责排程和校验；
- 真实模式通过签名桥连接 AgentArts WebSocket 运行时；
- 开发期默认使用本地确定性模式，避免反复消耗模型费用。

## 2. MVP 架构图

![WeaveTime 架构图 v1.1](07-architecture-v1.svg)

## 3. 组件与当前状态

| 层 | 组件 | 当前状态 | 责任 |
|---|---|---|---|
| 用户层 | 大学生 / 项目小组 | 场景已定义 | 输入任务、课程、DDL 和偏好，确认计划 |
| 前端 | React + TypeScript + Ant Design | Agent Trace 和契约适配已提交；任俊瑶已在 Node 22+ 环境完成构建验证 | 对话、任务列表、周计划、未排项、校验和确认写入 |
| 后端 | Python 3.10+ 标准库 HTTP 服务 | 已实现，134 个测试通过 | `/api/plan`、`/api/validate`、`/v1/schedule`、`/v1/validate`、日历和提交接口 |
| 契约层 | snake_case 对外契约 + camelCase 内部模型 | 已冻结并有 Schema 同步测试 | 统一前端、后端、AgentArts 工具字段 |
| 编排层 | `local` / `proxy` 双模式 | 本地模式已验收；proxy 已用 mock 上游验收；真实上游待 ECS | 本地排程或转发 AgentArts 上游 |
| 排程与校验 | `scheduler.py` / `validator.py` | 已实现 | 任务拆分、截止、依赖、睡眠、工作窗口、每日负荷和冲突校验 |
| 日历与存储 | JSON runtime store | 已实现 | 读取事件和任务、提交计划、回读计划、更新任务状态 |
| AgentArts | Managed Agents + Runtime v3 | 已创建；GLM-5.3 冒烟调用成功 | Agent 编排、运行和观测 |
| 签名桥 | `bridge/server.py` + `bridge/agentarts_client.py` | 外壳与 mock 链路已通过；真实桥接待 ECS/公网 | 将 WebSocket + IAM 签名封装为普通 HTTP |
| 工具注册 | `schedule_week` → `/v1/schedule` | 本地接口和注册包已完成；控制台注册待公网地址 | 供 AgentArts 调用确定性排程 |
| 知识库 / RAG | 校历、课程规则、比赛规则 | 未接入 | 后续提供来源引用；不得阻塞主链路 |

## 4. 两条链路

### 4.1 前端到排程

```text
React 前端
  → POST /api/plan
  → 契约适配层
  → local：本地排程/校验
  → proxy：签名桥 → AgentArts → schedule_week
  → 契约 v1 响应
```

### 4.2 AgentArts 工具调用

```text
AgentArts Agent
  → HTTP POST /v1/schedule
  → X-WeaveTime-Token 或 Authorization: Bearer
  → 确定性排程/校验
  → blocks / unscheduled / issues / summary
```

两条链路使用同一个后端，但入口和鉴权不同：前端只调用 `/api/plan`，AgentArts 工具只注册 `/v1/schedule`。

## 5. 当前已验证

- 后端：134 个单元测试通过；
- 签名桥：10 个单元测试通过；
- 本地全链路：13/13 通过；
- 20 条边界场景：20/20 通过，见 `docs/22-boundary-scenarios.md`；
- 5 个 golden 场景连续运行 3 次，fingerprint 全部一致；
- `/v1/schedule` 的 401、200、字段错误和 Bearer 兼容已测试；
- `/api/plan` 的 local 模式、提交、回读和非法计划拒绝已测试；
- proxy + mock bridge 实际 HTTP 链路通过：`mode=proxy`，且 `validation_result.status=not_run`；
- AgentArts 已完成 GLM-5.3 结构化 JSON 冒烟调用；
- 前端 `AgentTrace` 源码已提交，任俊瑶已在 Node 22+ 环境完成一次生产构建。

## 6. 当前未完成

| 项目 | 当前状态 | 完成标准 |
|---|---|---|
| 本机前端依赖一致性 | 当前机器仍显示 Node 20.18，`node_modules` 状态不完整 | 在项目目录用 Node 22+ 重新执行安装和构建 |
| ECS 公网服务 | 等待积分/资源（预计 11/14） | `/healthz` 公网 200，`check_remote.py` 三项 PASS |
| AgentArts 工具注册 | 等待公网地址 | `schedule_week` 调用成功，Trace 可见 |
| 真实主链路 | 尚未验收 | 前端 → `/api/plan` → bridge → AgentArts → `/v1/schedule` 返回真实模型结果 |
| 知识库 / RAG | 尚未接入 | 3 份最小语料可引用，不阻塞核心排程 |
| 30 条场景评测 | 已有 20 条边界 + 5 个 golden | 补足统计、失败样例和最终报告 |

## 7. 安全与成本边界

- 前端不保存 AK/SK、工具令牌或真实日历；
- 后端不向前端返回鉴权头或底层日志；
- AK/SK 只放在可信桥/本机私有环境，不进入公开仓库；
- 工具调用使用 `X-WeaveTime-Token`，服务端未配置令牌时仅限本地开发；
- 公开截图不得包含手机号、账号 ID、AK/SK、真实课程和团队合照原图；
- 开发期默认 Mock 或 local，真实模型每天最多一次短调用；
- 相同输入必须得到相同 fingerprint，禁止靠重复调用碰结果。

## 8. 对外表述边界

可以说：

> 本地确定性排程、校验、计划提交、20 条边界场景和代理桥接口已经通过验证；AgentArts 已完成 GLM-5.3 单 Agent 冒烟调用。

暂时不能说：

> 真实 AgentArts 主链路已经完成，或公网 Demo 已经可用。

真实主链路必须等 ECS、公网工具注册和一次真实 Trace 完成后再更新状态。
