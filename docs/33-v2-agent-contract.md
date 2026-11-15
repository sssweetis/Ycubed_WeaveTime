# WeaveTime v2 Agent 接口契约

> 版本：`v2.0-draft`  
> 冻结日期：2026-11-15  
> 负责人：方可圆  
> 目的：先冻结前后端契约，再并行实现意图、槽位、排程和 UI，禁止各自猜字段。

## 1. 不可违反的规则

1. `clarification` 和 `proposal` 阶段绝对不能写入日历。
2. 只有带 `proposal_id` 和正确 `version` 的确认请求可以提交计划。
3. `session_id` 由服务端校验，排程只能读取当前会话的草稿和当前计划。
4. 所有日期、周次、当前时间以服务端 `Asia/Shanghai` 为准。
5. 槽位未补齐时不得调用 Scheduler。
6. 前后端使用同一套冲突、过去时间、总时长和截止时间校验规则。

## 2. 会话状态

```json
{
  "session_id": "opaque-session-id",
  "phase": "IDLE | COLLECTING_SLOTS | WAITING_CONFIRMATION | COMMITTED",
  "draft": {
    "task_name": "报告",
    "duration_minutes": 120,
    "target_date_range": {
      "start_date": "2026-11-20",
      "end_date": "2026-11-20"
    },
    "preferred_window": {
      "start_time": "14:00",
      "end_time": "18:00"
    }
  },
  "plan_id": "plan-123",
  "plan_version": 3,
  "pending_proposal": {
    "proposal_id": "proposal-123",
    "version": 1,
    "expires_at": "2026-11-15T20:30:00+08:00"
  }
}
```

## 3. `POST /api/chat`

请求：

```json
{
  "session_id": "opaque-session-id",
  "message": "安排周五报告"
}
```

响应 `type` 只能是：

```text
clarification | proposal | negotiation | confirmed
```

### 3.1 `clarification`

用于 HELP、CHITCHAT、QUERY 以及缺少槽位的 CREATE_TASK。

```json
{
  "type": "clarification",
  "intent": "CREATE_TASK",
  "phase": "COLLECTING_SLOTS",
  "reply": "可以，请问周五几点开始？大概需要多久？",
  "missing": ["duration_minutes", "preferred_time"],
  "draft": {
    "task_name": "报告",
    "target_date_range": {
      "start_date": "2026-11-20",
      "end_date": "2026-11-20"
    }
  },
  "requires_confirmation": false
}
```

HELP 示例：

```json
{
  "type": "clarification",
  "intent": "HELP",
  "phase": "IDLE",
  "reply": "你可以直接告诉我‘周五下午3点开会1小时’或‘这周完成实验报告’，我会先确认时间和时长，再给你不含冲突的计划。",
  "missing": [],
  "draft": {},
  "requires_confirmation": false
}
```

### 3.2 `proposal`

```json
{
  "type": "proposal",
  "phase": "WAITING_CONFIRMATION",
  "proposal_id": "proposal-123",
  "version": 1,
  "expires_at": "2026-11-15T20:30:00+08:00",
  "reply": "我先为您安排周五 14:00–16:00，中间有 15 分钟休息，您看可以吗？",
  "plan": {
    "tasks": [],
    "schedule_draft": [],
    "unscheduled": []
  },
  "validation": {
    "status": "pass",
    "errors": [],
    "warnings": []
  },
  "requires_confirmation": true
}
```

### 3.3 `negotiation`

```json
{
  "type": "negotiation",
  "phase": "COLLECTING_SLOTS",
  "reply": "20 小时无法在一天内轻松完成。您希望每天约 2 小时、分 10 天，还是顺延到下周？",
  "options": [
    {
      "id": "spread",
      "label": "每天约 2 小时，分 10 天完成",
      "kind": "spread"
    },
    {
      "id": "extend",
      "label": "顺延到下周",
      "kind": "extend_range"
    },
    {
      "id": "reduce",
      "label": "缩短任务时长",
      "kind": "reduce_duration"
    }
  ],
  "requires_confirmation": false
}
```

### 3.4 `confirmed`

```json
{
  "type": "confirmed",
  "phase": "COMMITTED",
  "reply": "好的，已经为您写入计划。",
  "plan_id": "plan-123",
  "plan_version": 4,
  "requires_confirmation": false
}
```

## 4. `POST /api/plan/confirm`

请求：

```json
{
  "session_id": "opaque-session-id",
  "proposal_id": "proposal-123",
  "version": 1,
  "expected_plan_version": 3
}
```

确认时必须重新检查：

- proposal 是否存在且未过期；
- proposal 是否已经确认；
- plan 是否已变为新版本；
- 新任务是否与当前计划发生冲突；
- 当前时间是否已经越过任何开始时间。

## 5. `GET /api/capabilities`

```json
{
  "attachments": {
    "supported": false,
    "types": [],
    "max_mb": 0,
    "message": "附件解析待接入"
  },
  "features": {
    "plan_stale": true,
    "clarify_before_schedule": true,
    "proposal_confirmation": true
  }
}
```

前端只能按 `attachments.supported` 和 `attachments.types` 显示附件入口。

## 6. `GET /api/plan?week_start=YYYY-MM-DD`

```json
{
  "week_start": "2026-11-09",
  "plan_stale": false,
  "plan_version": 4,
  "plan": {
    "tasks": [],
    "schedule_draft": [],
    "unscheduled": []
  }
}
```

`plan_stale=true` 时，前端必须显示“计划已变化，请重新生成”，并禁用基于旧计划的确认操作。

## 7. 错误码

| HTTP | code | 场景 |
|---|---|---|
| 400 | `BAD_REQUEST` | JSON 或参数格式错误 |
| 404 | `PROPOSAL_NOT_FOUND` | proposal 不存在 |
| 409 | `PLAN_STALE` | plan 已变更 |
| 409 | `SCHEDULE_CONFLICT` | 确认时发现新冲突 |
| 409 | `PROPOSAL_ALREADY_CONFIRMED` | 重复确认 |
| 410 | `TASK_EXPIRED` | 开始时间或截止时间已过 |
| 422 | `NEED_CLARIFICATION` | 槽位未补齐，不能排程 |
| 500 | `INTERNAL_ERROR` | 真正的服务端故障 |

## 8. 共享校验规则

前后端必须对同一份 `PlanResponse` 执行以下检查：

```text
1. 每个 block.start < block.end
2. block.start >= server_now
3. 任意两个 block 不重叠
4. 每个任务的总分钟数 = 用户要求时长
5. block 不超出工作时间和睡眠窗口
6. block 不晚于任务截止时间
7. 所有固定事件不得被移动或重叠
8. 校验失败时禁止确认写入
```

## 9. 变更规则

契约冻结后：

- 新增字段必须先更新本文档和验收样例；
- 不允许前端自行补默认值；
- 不允许排程器通过“静默修正”改变用户明确时间；
- 不允许在 `clarification` / `proposal` 阶段写日历。