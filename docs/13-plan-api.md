# 统一编排入口 `/api/plan`（契约 v1）

> 负责人：李丹阳　日期：2026-11-02
> 目的：给前端一个**唯一入口**，让"前端 → 后端 → AgentArts → 工具"这条链可被验证，而不是只证明后端会排程。
> 契约以 `docs/05-data-contract.md` + `schemas/plan.schema.json` 为准；本文只描述入口行为。

---

## 1. 为什么需要这个入口

在此之前仓库里只有两个工具端点：

- `POST /v1/schedule`：排程（camelCase，`blocks/issues/summary`）
- `POST /v1/validate`：校验（camelCase）

它们证明的是"排程器可用"，**证明不了主链路**。`/api/plan` 补上三件事：

1. 前端只调一个地址，不再关心内部是本地排程还是 AgentArts；
2. 出入参都是契约 v1（snake_case、`schedule_draft`、`pass/fail`），与前端和队长文档一致；
3. 通过 `mode` 字段明确告诉调用方：这次是本地算的，还是真的走了 AgentArts。

---

## 2. 端点总览

| 方法 | 路径 | 用途 | 谁调用 |
|---|---|---|---|
| GET | `/healthz` | 健康检查，返回当前编排模式与上游是否已配置 | 运维 / 联调 / 演示前自检 |
| **POST** | **`/api/plan`** | **统一编排入口（契约 v1 进、契约 v1 出）** | **前端** |
| POST | `/api/validate` | 契约 v1 校验（用户手改计划后复验） | 前端 |
| POST | `/v1/schedule` | 底层排程工具（camelCase） | AgentArts 工具调用 / 后端内部 |
| POST | `/v1/validate` | 底层校验工具（camelCase） | AgentArts 工具调用 / 后端内部 |
| GET | `/v1/schema` | 字段说明 | 联调 |

前端只应该知道 `/api/plan` 和 `/api/validate`；`/v1/*` 是工具层。

**鉴权（11/03 起）**：`/v1/schedule` 与 `/v1/validate` 需要请求头 `X-WeaveTime-Token`，值与服务器环境变量 `WEAVETIME_TOOL_TOKEN` 一致；未配置该变量时不校验（仅限本地开发）。`/healthz`、`/v1/schema`、`/api/*` 不校验令牌，避免前端接触密钥。

---

## 3. 请求

```json
{
  "week_start": "2026-11-02",
  "daily_load_limit_minutes": 360,
  "calendar_events": [
    { "event_id": "e_ml", "title": "机器学习课", "date": "2026-11-03", "start_time": "08:00", "end_time": "09:40" }
  ],
  "tasks": [
    {
      "task_id": "T1",
      "title": "人工智能实验报告",
      "deadline": "2026-11-06T18:00:00+08:00",
      "priority": "urgent",
      "estimated_minutes": 240,
      "constraint_type": "hard",
      "dependencies": [],
      "assumed": true
    }
  ]
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `tasks[].task_id` / `title` / `estimated_minutes` | ✅ | 缺任何一个直接 400 |
| `deadline` | 否 | ISO8601；只给 `YYYY-MM-DD` 时按当天 23:59 处理 |
| `priority` | 否 | `low/medium/high/urgent`，`urgent` 在工具层映射为 `high` |
| `constraint_type` | 否 | `hard/soft`，默认 `hard` |
| `dependencies` | 否 | 前置 `task_id` 数组 |
| `assumed` | 否 | `true` 时工具层标记为"系统估计"，`evidence` 会写明 |
| `calendar_events[]` | 否 | 支持 `date+start_time+end_time` 或 `start+end`（ISO） |
| `week_start` | 否 | 规划周起点；缺省时按最早截止时间所在周的周一 |
| `daily_load_limit_minutes` | 否 | 默认 360 |

---

## 4. 响应

```json
{
  "assistant_message": "已生成 2 个时间块，覆盖 1 个任务，硬约束全部通过。",
  "clarifying_questions": [],
  "tasks": [ ... 原样回显，`urgent` 不降级 ... ],
  "schedule_draft": [
    {
      "block_id": "T1#2026-11-02#08:00",
      "task_id": "T1",
      "title": "人工智能实验报告",
      "date": "2026-11-02",
      "start_time": "08:00",
      "end_time": "09:30",
      "chunk_index": 1,
      "minutes": 90,
      "reason": "距截止还有 104 小时 30 分钟；周一 08:00–09:30 是可用空档",
      "evidence": ["系统估计：「周五前交实验报告」"],
      "confidence": "high"
    }
  ],
  "unscheduled": [],
  "validation_result": {
    "status": "pass",
    "reason": "所有硬约束通过",
    "errors": [],
    "warnings": []
  },
  "need_confirmation": false,
  "metrics": {
    "block_count": 2,
    "scheduled_minutes": 180,
    "unscheduled_count": 0,
    "daily_load": { "2026-11-02": 180 },
    "hard_constraint_satisfied": true
  },
  "plan_fingerprint": "9f2c1ab34d5e6f70",
  "mode": "local"
}
```

约定：

- `block_id = ${task_id}#${date}#${start_time}`，前端可直接当 React key；
- `evidence` 是字符串数组，前端按列表渲染；
- `validation_result.status` 只有三种：`not_run / pass / fail`；
  - `pass` = 无 error **且** 无未排任务；
  - `fail` = 有 error 或有未排任务（此时 `need_confirmation=true`）；
  - `not_run` = 工具未调用（本地模式不会出现，proxy 模式下由上游决定）；
- `plan_fingerprint` 与时间无关，同一请求两次调用相同，可现场演示"结果稳定"；
- `mode` 是兼容性扩展字段：`local` / `proxy`。

---

## 5. 两种模式

| 模式 | 行为 | 适用 |
|---|---|---|
| `local`（默认） | 契约 → 适配层 → 本地排程/校验 → 契约 | 开发、联调、录屏兜底；**不消耗 token** |
| `proxy` | 请求转发到 `PLAN_UPSTREAM_URL`，要求上游返回契约 v1 | 验证"前端 → 后端 → AgentArts → 工具"完整链路 |

环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `PLAN_UPSTREAM_MODE` | `local` | `local` / `proxy` |
| `PLAN_UPSTREAM_URL` | 空 | AgentArts 网关或后端代理地址，**只在服务端配置** |
| `PLAN_UPSTREAM_AUTH` | 空 | 鉴权头（如 `Bearer …`）；AK/SK 不进代码、不进仓库 |
| `PLAN_UPSTREAM_TIMEOUT` | 30 | 秒 |

```powershell
# 本地模式
$env:PLAN_UPSTREAM_MODE="local"; python -m weavetime.service

# 代理模式（地址与鉴权由负责 AgentArts 的人提供，写入服务器环境变量）
$env:PLAN_UPSTREAM_MODE="proxy"
$env:PLAN_UPSTREAM_URL="https://<agentarts-gateway>/..."
```

`GET /healthz` 会返回 `planApi.mode` 与 `upstreamConfigured`，演示前先看一眼，避免"以为走了 AgentArts 其实是本地算的"。

---

## 6. 错误格式

| HTTP | code | 场景 |
|---|---|---|
| 400 | `CONTRACT_ERROR` | 字段缺失/类型错误，`details[].path` 可直接定位 |
| 400 | `SCHEMA_ERROR` | 工具层结构错误（`/v1/*`） |
| 401 | `UNAUTHORIZED` | `/v1/*` 缺少或错误的 `X-WeaveTime-Token` |
| 502 | `UPSTREAM_BAD_RESPONSE` | 上游返回错误状态、非 JSON，或不符合契约 v1 |
| 503 | `UPSTREAM_UNAVAILABLE` | proxy 模式未配置地址，或上游连不上 |
| 500 | `INTERNAL_ERROR` | 兜底，不允许白屏 |

```json
{ "error": { "code": "CONTRACT_ERROR", "message": "缺少 estimated_minutes", "details": [{ "path": "$.tasks[0].estimated_minutes", "message": "..." }] } }
```

---

## 7. 当前状态与公网访问

| 项 | 状态 |
|---|---|
| 适配层 | ✅ 完成（`backend/weavetime/adapter.py`，21 个测试） |
| `/api/plan` 本地模式 | ✅ 完成，HTTP 实测通过 |
| `/api/validate` | ✅ 完成 |
| 工具令牌 | ✅ 完成（`X-WeaveTime-Token`，401/200 已测） |
| 代理模式 | ✅ 代码 + 本地假上游端到端测试通过（转发、401、502、503 全覆盖）；**缺真实上游地址** |
| 部署包 | ✅ `deploy/`（systemd + 环境变量模板 + 运维说明） |
| **公网地址** | ❌ **暂无**，等 11/7 积分到账后部署 ECS |
| 单元测试 | 147 个，全部通过 |

**proxy 的一个前提**：`PLAN_UPSTREAM_URL` 必须是返回契约 v1 的 HTTP 服务。AgentArts 运行时是 WebSocket + AK/SK + V11 签名，不能由本服务直接调用——需要先有一个负责签名的 HTTP 桥（可复用队长本地的 `managed_agents_client.py` 逻辑）。这一点在 `deploy/README.md` 第 5 节也写了。

给出公网地址后，30–60 分钟可上线并跑通 `/healthz` + `/api/plan`。

---

## 8. 验证命令

```powershell
# 健康检查
Invoke-RestMethod http://127.0.0.1:8000/healthz

# 统一入口（契约 v1）
$body = '{"week_start":"2026-11-02","tasks":[{"task_id":"T1","title":"实验报告","deadline":"2026-11-06T18:00:00+08:00","priority":"high","estimated_minutes":180,"constraint_type":"hard","dependencies":[]}]}'
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/plan -Method POST `
  -Body $body -ContentType "application/json; charset=utf-8"
```
