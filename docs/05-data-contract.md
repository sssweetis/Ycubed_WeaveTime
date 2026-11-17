# WeaveTime 对外数据契约 v1

> 版本：v1.0  
> 日期：2026-10-31  
> 对应 Schema：`schemas/plan.schema.json`

## 1. 目标

本文件只定义**对外契约**，供前端、AgentArts 主 Agent 和适配层使用。后端工具的 camelCase Schema 位于 `backend/schemas/`，由适配层负责转换，前端不直接依赖。

## 2. 顶层结构

Agent 最终只返回以下 JSON：

```json
{
  "assistant_message": "给用户的回复",
  "clarifying_questions": [],
  "tasks": [],
  "schedule_draft": [],
  "unscheduled": [],
  "validation_result": {
    "status": "not_run",
    "reason": "尚未接入校验工具",
    "errors": [],
    "warnings": []
  },
  "need_confirmation": false
}
```

## 3. ClarifyingQuestion

当信息不足时返回对象，便于前端生成选项：

```json
{
  "id": "q1",
  "question": "你有哪些固定课程？",
  "options": [
    { "id": "q1a", "label": "我来填写" },
    { "id": "q1b", "label": "没有固定课程" }
  ],
  "free_input": true
}
```

## 4. Task

```json
{
  "task_id": "T1",
  "title": "人工智能实验报告",
  "deadline": "2026-11-01T23:59:00+08:00",
  "priority": "high",
  "estimated_minutes": 240,
  "constraint_type": "hard",
  "dependencies": [],
  "assumed": false
}
```

约束：

- `priority`：`low / medium / high / urgent`；
- `constraint_type`：`hard / soft`；
- `estimated_minutes`：正整数；
- `dependencies`：前置 `task_id` 数组；
- `assumed=true` 时必须向用户说明该值是系统估计。

## 5. ScheduleBlock

```json
{
  "task_id": "T1",
  "date": "2026-10-31",
  "start_time": "09:00",
  "end_time": "11:00",
  "reason": "周末上午专注时间完整",
  "evidence": ["用户输入"],
  "confidence": "high"
}
```

约束：

- 使用本地时间 `Asia/Shanghai`；
- `start_time < end_time`；
- 不安排 `00:00–07:00`；
- 硬约束不得重叠；
- 每个块必须能追溯到任务。


## 6. Unscheduled

`unscheduled` 是顶层可选数组：为兼容旧输出可以省略，但适配层必须始终显式提供；没有未排任务时返回空数组。

```json
{
  "task_id": "T1",
  "task_title": "课程论文",
  "reason_code": "DAILY_LIMIT",
  "reason": "截止前的可用时间不足，未将无法完成的任务写入计划",
  "placed_minutes": 0,
  "remaining_minutes": 240,
  "options": ["降低每日其他任务负荷", "调整截止时间"]
}
```

`reason_code` 固定为：

```text
NO_SLOT_BEFORE_DEADLINE
DAILY_LIMIT
NO_FREE_TIME
DEPENDENCY_BLOCKED
```

前端必须优先读取 `unscheduled`，不能只通过 `tasks` 与 `schedule_draft` 的时长差推算，否则会丢失原因和可选项。

## 7. ValidationResult

```json
{
  "status": "pass",
  "reason": "检查通过",
  "errors": [],
  "warnings": [
    {
      "code": "HIGH_DAILY_LOAD",
      "message": "周六任务接近每日上限",
      "task_ids": ["T1", "T2"]
    }
  ]
}
```

状态：

- `not_run`：未调用校验工具；
- `pass`：无 error，且 `unscheduled` 为空；
- `fail`：存在 error，或 `unscheduled` 非空。

## 8. 校验器输入输出

校验器输入：

```json
{
  "tasks": [],
  "calendar_events": [],
  "schedule_draft": [],
  "daily_load_limit_minutes": 360
}
```

校验器输出：

```json
{
  "valid": false,
  "errors": [],
  "warnings": [],
  "metrics": {
    "scheduled_minutes": 0,
    "daily_load": {}
  }
}
```

AgentArts 将校验器结果摘要写入 `validation_result`，不得伪造 `pass`。

## 9. 当前决定

- 缺失信息时允许任务和计划为空；
- 追问最多 3 条；
- 用户未回答时允许估计，但必须标记 `assumed=true`；
- `validate_schedule` 未接入时统一返回 `not_run`；
- 计划生成后必须请用户确认，`need_confirmation=true`；
- `unscheduled` 非空时，`need_confirmation=true`；
- 前端计划块 key 使用 `${task_id}#${date}#${start_time}`；
- 对外状态只允许 `not_run / pass / fail`。
- 字段冻结后，10 月 31 日至 11 月 15 日只允许兼容性扩展，不允许重命名。
## 10. 对话会话扩展（2026-11-17，兼容性新增）

`/api/chat` 在原有顶层结构上增加 `type`、`session_id`、`draft`、`proposal_id`、`version`、`expires_at`、`written` 字段，不删除既有字段：

- `type=clarification`：缺少任务名/时长/日期，或输入不是任务；`tasks` 和 `schedule_draft` 为空；
- `type=proposal`：已生成草案，`need_confirmation=true`，`written=false`；`proposal_id/version/expires_at` 必填；
- `type=negotiation`：排不下，返回 `requested_minutes`、`scheduled_minutes`、`options`，不是 HTTP 错误；
- `type=confirmed`：只能由 `POST /api/chat/confirm` 返回，`written=true`。

会话通过 `session_id` 隔离并持久化；排程只读取当前会话草稿。确认失败错误码：

`NEED_CLARIFICATION` / `TASK_EXPIRED` / `SCHEDULE_CONFLICT` / `PLAN_STALE` /
`PROPOSAL_ALREADY_CONFIRMED` / `PROPOSAL_EXPIRED` / `PROPOSAL_VERSION_CONFLICT`。

`GET /api/capabilities` 固定返回 `version/week/attachments/chat/plan/tasks/errorCodes`；
`GET /api/plan` 与 `/api/calendar` 固定返回 `plan_stale`。详细字段见 `docs/34` 第 4 节。
