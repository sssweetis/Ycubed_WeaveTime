# WeaveTime v3 体验与接口契约

> 状态：`team-review`
> 起草日期：2026-11-27
> 负责人：方可圆
> 适用范围：删除、多任务、消息修改、文档转候选任务、前端体验修复

## 0. 三方确认记录

- [x] 方可圆：确认本契约作为本轮联调唯一字段来源。
- [ ] 李丹阳：确认后端可以按本契约实现。
- [ ] 任俊瑶：确认前端可以按本契约接入。

三方确认回复统一使用：

```text
我已阅读 docs/43-experience-v3-contract.md，对接口字段、删除语义、消息回退、文档候选任务和版本校验无异议。
```

确认完成后再把顶部状态改为 `frozen`，之后新增字段必须先修改契约和验收表。

## 1. 本轮范围冻结

### 1.1 本轮必须完成

- 删除单个时间段、缩短任务时长、删除整个任务。
- Session 级删除、置顶，单条消息删除和最后一条用户消息修改。
- 一次输入解析多个任务。
- 自然语言修改任务的 proposal 流程。
- PDF、DOCX、TXT、Markdown 转候选任务；图片和扫描 PDF 尽量 OCR。
- 移动端 UI、警告关闭、输入框恢复、任务定位、帮助入口。
- 所有写操作必须经过用户确认。

### 1.2 本轮明确不做

- 不做多用户账号体系。
- 不做多人共享日历。
- 不做任意文件格式解析。
- 不承诺扫描件 100% OCR 成功。
- 不允许模型直接写入日历。
- 不允许前端在接口失败后自行伪造成功状态。
- 不在本轮新增复杂项目管理、甘特图或第三方日历双向同步。

## 2. 核心不变量

1. `clarification`、`negotiation`、`proposal` 阶段写入数必须为 `0`。
2. 只有 `proposal_id + proposal_version + session_id` 正确的确认请求可以提交计划。
3. 删除和修改必须同时校验 `session_id`，不能只按 `task_id` 操作。
4. `block_id` 必须属于指定的 `task_id` 和 `session_id`。
5. 客户端不得自行补齐日期、时长、版本号或删除范围。
6. 附件只能生成候选任务，用户确认前不得调用排程器。
7. 所有时间以服务端 `Asia/Shanghai` 为准。
8. 任一版本冲突必须返回 `409`，前端刷新后再操作，不自动重试写操作。
9. 写操作必须原子执行，失败不得留下半份数据。
10. 删除或修改已确认任务时，必须显示影响范围并再次确认。

## 3. 统一实体

### 3.1 Session

```json
{
  "session_id": "s_xxx",
  "session_version": 8,
  "pinned": false,
  "created_at": "2026-11-27T10:00:00+08:00",
  "updated_at": "2026-11-27T10:10:00+08:00",
  "messages": [],
  "draft": {},
  "proposal": null,
  "plan_version": 3
}
```

### 3.2 Message

```json
{
  "message_id": "m_xxx",
  "session_id": "s_xxx",
  "turn_id": "turn_xxx",
  "role": "user|assistant",
  "text": "先健身再训练，各1小时，明天晚上",
  "created_at": "2026-11-27T10:10:00+08:00",
  "affected_task_ids": ["T1", "T2"],
  "proposal_id": "p_xxx",
  "proposal_version": 1
}
```

### 3.3 Task

```json
{
  "task_id": "T1",
  "session_id": "s_xxx",
  "source_message_id": "m_xxx",
  "title": "健身",
  "estimated_minutes": 60,
  "deadline": "2026-11-28T23:59:00+08:00",
  "priority": "medium",
  "constraint_type": "soft",
  "status": "todo",
  "version": 1
}
```

### 3.4 Schedule Block

```json
{
  "block_id": "T1#2026-11-28#19:00",
  "task_id": "T1",
  "session_id": "s_xxx",
  "date": "2026-11-28",
  "start_time": "19:00",
  "end_time": "20:00",
  "minutes": 60
}
```

### 3.5 Document Candidate

```json
{
  "candidate_id": "dc_xxx",
  "title": "提交实验报告",
  "deadline_text": "下周三前",
  "resolved_deadline": null,
  "estimated_minutes": null,
  "confidence": 0.78,
  "source_page": 4,
  "source_quote": "实验报告下周三前交",
  "missing": ["resolved_deadline", "duration"],
  "requires_confirmation": true
}
```

## 4. 对话接口

### 4.1 `POST /api/chat`

请求：

```json
{
  "text": "先健身再训练，各1小时，明天晚上",
  "session_id": "s_xxx",
  "week_start": "2026-11-30",
  "client_message_id": "c_xxx"
}
```

响应 `type`：

```text
clarification | proposal | negotiation | confirmed
```

通用返回字段：

```json
{
  "type": "proposal",
  "session_id": "s_xxx",
  "session_version": 9,
  "turn_id": "turn_xxx",
  "user_message_id": "m_xxx",
  "assistant_message_id": "m_xxx",
  "operation": "create|update|delete",
  "proposal_id": "p_xxx",
  "proposal_version": 2,
  "plan_version": 3,
  "written": false,
  "need_confirmation": true,
  "plan_stale": false
}
```

### 4.2 多任务规则

- 一次请求可以返回多个任务。
- 多任务必须放在同一个 `tasks[]` 中，不生成多个 proposal。
- 每个任务必须有独立 `source_message_id`。
- 任一必填字段缺失时，整个 turn 返回 `clarification`，不能先提交部分任务。
- 用户确认一次 proposal 后，才可批量提交该 proposal 中的全部任务。

### 4.3 自然语言修改

```json
{
  "type": "proposal",
  "operation": "update",
  "target_task_id": "T1",
  "diff": {
    "before": {
      "deadline": "2026-11-28T23:59:00+08:00",
      "estimated_minutes": 120
    },
    "after": {
      "deadline": "2026-11-27T23:59:00+08:00",
      "estimated_minutes": 60
    }
  },
  "written": false,
  "need_confirmation": true
}
```

自然语言修改不能直接写回任务；必须生成新 proposal 并由用户确认。

## 5. 消息与会话接口

### 5.1 修改最后一条用户消息

```http
POST /api/chat/messages/{message_id}/revise
```

```json
{
  "session_id": "s_xxx",
  "text": "把复习改到明天，1小时",
  "expected_session_version": 8,
  "cascade": "detach|delete_tasks"
}
```

规则：

- 只允许修改最后一条用户消息。
- 旧 proposal 失效。
- 删除该消息之后的 AI 回复。
- 本轮未确认任务和未排项回退。
- 已确认任务必须二次确认后才能撤销。
- 返回新的 clarification 或 proposal，不直接写入。

### 5.2 删除单条消息

```http
DELETE /api/chat/messages/{message_id}?session_id=s_xxx&rewind=true&cascade=detach
```

- 普通消息可直接删除。
- 产生过任务的消息删除时，默认回退该轮之后的消息和未确认方案。
- 涉及已确认任务时必须返回 `CASCADE_CONFIRMATION_REQUIRED`。

### 5.3 Session 列表、置顶和删除

```http
GET    /api/chat/sessions
PATCH  /api/chat/sessions/{session_id}
DELETE /api/chat/sessions/{session_id}?cascade=detach|delete_tasks
```

置顶请求：

```json
{
  "pinned": true
}
```

删除规则：

- `cascade=detach`：只删除对话，保留已确认日历任务。
- `cascade=delete_tasks`：删除对话及该 Session 产生的任务和计划，必须二次确认。

## 6. 任务删除接口

### 6.1 删除一个或多个时间段

```http
POST /api/tasks/{task_id}/delete
```

```json
{
  "session_id": "s_xxx",
  "week_start": "2026-11-30",
  "delete_scope": "block",
  "block_ids": ["T1#2026-12-01#19:00"],
  "adjust_estimate": false,
  "expected_plan_version": 3
}
```

### 6.2 删除整个任务

```json
{
  "session_id": "s_xxx",
  "week_start": "2026-11-30",
  "delete_scope": "task",
  "block_ids": [],
  "adjust_estimate": false,
  "expected_plan_version": 3
}
```

### 6.3 删除语义

| 操作 | 任务 | 时间段 | 剩余时长 |
|---|---|---|---|
| block + adjust=false | 保留 | 删除选中段 | 进入未排时间 |
| block + adjust=true | 保留或按 0 分钟删除 | 删除选中段 | 总时长减少 |
| task | 删除 | 全部删除 | 不保留 |

成功响应：

```json
{
  "deleted": true,
  "scope": "block",
  "deleted_block_ids": ["T1#2026-12-01#19:00"],
  "deleted_task_id": null,
  "remaining_minutes": 90,
  "plan_stale": true,
  "plan_version": 4
}
```

## 7. 任务编辑接口

```http
PATCH /api/calendar/tasks/{task_id}?week_start=2026-11-30&session_id=s_xxx
```

```json
{
  "title": "复习高数",
  "deadline": "2026-11-29T23:59:00+08:00",
  "priority": "high",
  "estimated_minutes": 120,
  "expected_version": 1
}
```

任务被编辑后：

- 后端增加任务版本和计划版本。
- 计划标记为 `plan_stale=true`。
- 前端显示“计划已变化，请重新生成”。
- 用户重新生成或确认新 proposal 后才能写入。

## 8. 文档转候选任务接口

### 8.1 兼容接口

```http
POST /api/attachments/parse
```

维持“只提取文本”的兼容行为，不负责任务提取。

### 8.2 新接口

```http
POST /api/attachments/extract-tasks
```

请求：

```json
{
  "filename": "课程通知.pdf",
  "content_base64": "...",
  "session_id": "s_xxx",
  "document_date": "2026-11-20",
  "timezone": "Asia/Shanghai"
}
```

响应：

```json
{
  "type": "document_candidates",
  "filename": "课程通知.pdf",
  "parse_status": "parsed|ocr_required|partial|no_text",
  "document_type": "course_notice|course_syllabus|competition|meeting|unknown",
  "candidates": [],
  "warnings": [],
  "written": false,
  "need_confirmation": true
}
```

规则：

- 只生成候选任务，不调用排程器。
- 候选任务必须带原文和页码。
- 无法确定的日期、时长写入 `missing`。
- OCR 失败必须明确返回 `ocr_required` 或 `no_text`。
- 用户勾选并提交候选任务后，再创建 proposal。

## 9. 错误码

| HTTP | code | 场景 |
|---|---|---|
| 400 | `BAD_REQUEST` | 参数或 JSON 格式错误 |
| 404 | `TASK_NOT_FOUND` | 任务不存在 |
| 404 | `BLOCK_NOT_FOUND` | 时间段不存在 |
| 404 | `SESSION_NOT_FOUND` | Session 不存在 |
| 404 | `MESSAGE_NOT_FOUND` | 消息不存在 |
| 409 | `PLAN_VERSION_CONFLICT` | 计划版本变化 |
| 409 | `SESSION_VERSION_CONFLICT` | 会话版本变化 |
| 409 | `CASCADE_CONFIRMATION_REQUIRED` | 删除已确认任务需要二次确认 |
| 409 | `PROPOSAL_ALREADY_CONFIRMED` | 重复确认 |
| 422 | `NEED_CLARIFICATION` | 缺少必要槽位 |
| 422 | `INTENT_CONFIRMATION_REQUIRED` | 输入意图不明确 |
| 422 | `ATTACHMENT_TYPE_MISMATCH` | 文件内容与扩展名不符 |
| 415 | `ATTACHMENT_UNSUPPORTED` | 不支持的文件类型 |
| 413 | `ATTACHMENT_TOO_LARGE` | 文件过大 |

错误统一格式：

```json
{
  "error": {
    "code": "PLAN_VERSION_CONFLICT",
    "message": "计划已经变化，请刷新后重试。",
    "details": {}
  }
}
```

## 10. 前端事实来源

- 后端响应是任务、计划和删除结果的唯一事实来源。
- 前端可以在请求中显示乐观加载状态，但不能先删除本地数据再等待接口。
- 接口失败时保留原状态并允许重试。
- `plan_stale=true` 时禁用旧 proposal 的确认和写入操作。
- 附件候选任务未确认前，不显示“已写入”或“已安排”。

## 11. 冻结与变更规则

- 新增字段必须先修改本文档和验收表。
- 前后端字段名称不得自行创造同义字段。
- 任何写接口必须包含会话和版本校验。
- 任何验收未通过的功能不能进入发布版本。
- 本文件经三人确认后从 `draft-for-freeze` 改为 `frozen`。