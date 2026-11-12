# 把排程工具封装成 AgentArts 可调用服务（注册包）

> 负责人：李丹阳　日期：2026-11-04
> 对应任务：将排程工具封装为 AgentArts 可调用服务；确保相同输入结果稳定
> 代码、本地验证和 20 条边界场景已完成；剩下的是**公网地址、AgentArts 控制台注册和一次真实 Trace**——这几步需要 ECS 和主账号操作，下面是可以直接照抄的注册包。

---

## 1. 当前状态

| 项 | 状态 |
|---|---|
| 工具服务（本地） | ✅ `POST /v1/schedule`、`/api/plan`、`/api/validate` 全部可用 |
| 参数结构 | ✅ `backend/schemas/request.schema.json` |
| 结果稳定性 | ✅ 同请求两次 `plan_fingerprint` 相同，148 个后端测试 + 10 个桥测试守着 |
| OpenAPI 描述 | ✅ `backend/openapi.yaml` |
| 本地代理链路 | ✅ `proxy + mock bridge` 已通过，真实 AgentArts 上游待 ECS |
| 公网地址 | ❌ 无（本地 `127.0.0.1` 平台访问不到） |
| AgentArts 内注册 | ❌ 未做（需主账号点击） |

---

## 2. 注册哪个端点

**注册 `/v1/schedule`，不要注册 `/api/plan`。**

- `/v1/schedule` 是工具层：吃结构化 `tasks/events/constraints`，吐 `blocks/unscheduled/issues/summary`，适合给 Agent 当工具；
- `/api/plan` 是前端入口：内部会调用本地排程或转发 AgentArts，若注册成工具会形成"AgentArts → 后端 → AgentArts"的回路。

---

## 3. 工具定义（可直接粘贴到控制台）

**名称**：`schedule_week`

**描述**（这段会进模型上下文，别省）：

```
把结构化任务与固定安排排成一周计划，并用确定性规则校验冲突、依赖、截止与负荷。

输入：{tasks, events, constraints}，字段见请求 Schema。
输出：{blocks, unscheduled, issues, summary}。

硬性要求：
1. 相同输入必须得到相同结果，服务端已保证，不要重试以求不同结果；
2. 若返回 error 且 code=SCHEMA_ERROR，按 details[].path 修正字段后只重试一次；
3. unscheduled 非空时，必须把 reason 原样转告用户，不得自行改写时间或忽略；
4. 不允许把 issues 里的 error 说成"已通过"。
```

**请求参数**（JSON Schema 摘要，完整版见 `backend/schemas/request.schema.json`）：

```json
{
  "type": "object",
  "required": ["tasks"],
  "properties": {
    "constraints": {
      "type": "object",
      "properties": {
        "horizonStart": { "type": "string", "description": "ISO8601，建议周一 00:00，如 2026-11-02T00:00:00+08:00" },
        "horizonDays": { "type": "integer", "default": 7 },
        "dailyTaskLimitMinutes": { "type": "integer", "default": 360 },
        "focusBlockMinutes": { "type": "integer", "default": 90 },
        "bufferMinutes": { "type": "integer", "default": 15 },
        "sleepStart": { "type": "string", "default": "23:30" },
        "sleepEnd": { "type": "string", "default": "07:30" },
        "workWindowStart": { "type": "string", "default": "08:00" },
        "workWindowEnd": { "type": "string", "default": "23:00" }
      }
    },
    "events": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["id", "title", "start", "end"],
        "properties": {
          "id": { "type": "string" },
          "title": { "type": "string" },
          "start": { "type": "string" },
          "end": { "type": "string" },
          "recurrence": { "type": "string", "enum": ["none", "daily", "weekly"] }
        }
      }
    },
    "tasks": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["id", "title", "estimateMinutes"],
        "properties": {
          "id": { "type": "string" },
          "title": { "type": "string" },
          "deadline": { "type": "string" },
          "estimateMinutes": { "type": "integer" },
          "priority": { "type": "string", "enum": ["high", "medium", "low"] },
          "constraintLevel": { "type": "string", "enum": ["hard", "soft"] },
          "dependsOn": { "type": "array", "items": { "type": "string" } },
          "splittable": { "type": "boolean" },
          "minChunkMinutes": { "type": "integer" }
        }
      }
    }
  }
}
```

**调用设置**：超时 20 秒；失败最多重试 1 次（仅在 `SCHEMA_ERROR` 修正参数后，或网络超时）。

**鉴权头**：服务端已启用 `WEAVETIME_TOOL_TOKEN` 时，注册工具必须能带鉴权信息，两种都支持：

- 自定义头 `X-WeaveTime-Token: <token>`（首选）
- `Authorization: Bearer <token>`（平台只提供 API Key / Bearer 字段时用这个）

> 注册前先确认平台的 HTTP 工具配置**能不能加请求头**。如果只能填 URL、没有任何鉴权字段，先别开令牌（或改走安全组白名单），否则工具调用会一直 401。

---

## 4. 一次调用长什么样

请求（节选）：

```json
{
  "constraints": { "horizonStart": "2026-11-02T00:00:00+08:00", "dailyTaskLimitMinutes": 360 },
  "events": [{ "id": "e01", "title": "机器学习课", "start": "2026-11-03T08:00:00+08:00", "end": "2026-11-03T09:40:00+08:00" }],
  "tasks": [{ "id": "T01", "title": "人工智能实验报告", "deadline": "2026-11-06T18:00:00+08:00",
              "estimateMinutes": 240, "priority": "high", "constraintLevel": "hard", "minChunkMinutes": 45 }]
}
```

响应（节选）：

```json
{
  "toolVersion": "weavetime-scheduler/1.0.0",
  "requestFingerprint": "…",
  "planFingerprint": "…",
  "plan": {
    "blocks": [{ "taskId": "T01", "start": "2026-11-02T08:00:00+08:00", "end": "2026-11-02T09:30:00+08:00",
                 "chunkMinutes": 90, "reason": "…", "evidence": "用户输入", "confidence": "high" }],
    "unscheduled": [],
    "issues": [],
    "summary": { "errorCount": 0, "hardConstraintSatisfied": true }
  }
}
```

---

## 5. 控制台注册步骤

> 菜单名称来自 10/29 实测截图。

1. 进入 **开发中心 → 智能体管理**，打开 `weavetime-planner-v0`；
2. 找到 **工具 / Skill** 配置（在智能体编辑页或"开发配置"里），选择 **新增自定义工具（HTTP）**；
3. 名称填 `schedule_week`，描述粘贴第 3 节那段；
4. URL 填公网地址 + `/v1/schedule`（例如 `https://<你的域名>/v1/schedule`）；
5. 参数结构粘贴第 3 节的 JSON Schema（或直接上传 `backend/schemas/request.schema.json`）；
6. 保存并**发布新版本**（不发布不会生效）；
7. 用一条短输入试跑，确认返回里有 `plan.blocks`；
8. 到 **观测** 里确认这次调用出现了工具节点，截图存档。

---

## 6. 验证（注册前先自测公网地址）

```powershell
# 在仓库根目录
python backend/tools/check_remote.py --base https://<你的域名>
```

脚本会依次检查 `/healthz`、`/v1/schedule`、`/api/plan`，并校验返回结构；任何一项失败都会打印原因和排查建议。

期望输出：

```
[PASS] /healthz           status=ok mode=local
[PASS] /v1/schedule       3 blocks, errors=0
[PASS] /api/plan          status=pass, blocks=3
结论：服务可供 AgentArts 调用
```

---

## 7. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 平台调用超时 | 地址是内网/本地 | 换公网 ECS 或内网穿透地址 |
| 400 `SCHEMA_ERROR` | 字段名或类型不对 | 看 `details[].path`，按 schema 改，只重试一次 |
| 503 `UPSTREAM_UNAVAILABLE` | 走的是 `/api/plan` 且未配 `PLAN_UPSTREAM_URL` | 工具别用 `/api/plan`，用 `/v1/schedule` |
| 返回 `unscheduled` 非空 | 约束下确实排不下 | 这是正确行为，原样转述 reason，不要改时间硬塞 |
| 两次结果不同 | 请求内容不同（字段顺序不算） | 比对 `requestFingerprint`，相同才是同一请求 |

---

## 8. 成本注意

工具调用本身不产生模型费用，花钱的是 AgentArts 侧的模型 token。注册后**只做一次短调用**（输入 < 200 字、关闭深度思考），按 `docs/07-cost-control.md` 执行；当前无套餐额度，不要反复试。

---

## 9. 截图清单（注册完成后）

| 编号 | 内容 | 文件名 |
|---|---|---|
| A-09 | 工具配置页（名称 + URL + 参数） | `2026110x-a09-tool-config.png` |
| A-10 | 一次成功调用（返回 `plan.blocks`） | `2026110x-a10-tool-call.png` |
| A-11 | 观测里的工具节点 / Trace | `2026110x-a11-tool-trace.png` |

这三张就是评审材料里"工具编排"的直接证据。
