# WeaveTime 数据契约 v1

> 版本：v1.0  
> 日期：2026-10-31  
> 对应 Schema：`schemas/plan.schema.json`

## 1. 目标

统一 AgentArts、后端校验器、前端展示和测试脚本之间的数据格式，避免每个模块使用不同字段。

## 2. 顶层结构

Agent 最终只返回以下 JSON：

```json
{
  "assistant_message": "给用户的回复",
  "clarifying_questions": [],
  "tasks": [],
  "schedule_draft": [],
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

## 6. ValidationResult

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

- `not_run`：校验工具尚未接入或用户还未提供足够信息；
- `pass`：所有硬约束通过；
- `fail`：存在硬冲突、超截止、依赖错误或负荷超限。

## 7. 校验器输入输出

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

## 8. 当前决定

- 缺失信息时允许任务和计划为空；
- 追问最多 3 条；
- 用户未回答时允许估计，但必须标记 `assumed=true`；
- `validate_schedule` 未接入时统一返回 `not_run`；
- 计划生成后必须请用户确认，`need_confirmation=true`；
- 字段冻结后，10 月 31 日至 11 月 15 日只允许兼容性扩展，不允许重命名。
