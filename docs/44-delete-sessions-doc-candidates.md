# 11/27 后端：删除安全、会话消息、多任务与文档候选

> 分支：`feat/backend-delete-doc-extraction`
> 范围：只改删除、会话、对话解析、文档候选；未改前端页面结构。

## 1. 删除时间段 / 任务

### 删除一个时间段

```http
POST /api/tasks/{task_id}/blocks/delete
{
  "session_id": "s_xxx",
  "week_start": "2026-11-30",
  "block_id": "Txxxx_1#2026-12-04#14:00",
  "shrink_task": false,
  "plan_version": 2
}
```

返回：

```json
{
  "deleted": true,
  "task_id": "Txxxx_1",
  "block_id": "...",
  "task_deleted": false,
  "remaining_minutes": 150,
  "unscheduled": [{"task_id": "Txxxx_1", "remaining_minutes": 150}],
  "plan_stale": true,
  "plan_version": 3
}
```

- `shrink_task=true`：同时把任务总时长减掉该段；减到 0 才删任务。
- `shrink_task=false`：任务保留，差额进入 `unscheduled` / `remaining_minutes`。
- 删除最后一段同样保留任务为未排；只有 `shrink_task=true` 且到 0 才删除任务。
- 校验 `session_id + task_id`；时间段还必须属于该任务。
- 版本不一致返回 `PLAN_VERSION_CONFLICT`；重复点击已删除段返回 `BLOCK_NOT_FOUND`。

### 删除整个任务

```http
DELETE /api/calendar/tasks/{task_id}?session_id=s_xxx&confirmed=true&plan_version=2
```

- 未传 `session_id` → 400。
- 已提交计划里的任务未传 `confirmed=true` → 409 `TASK_CONFIRMED_REQUIRES_CONFIRM`。
- 删除与计划块一次写入；失败不留半份数据。
- 已完成任务同样需要 `confirmed=true`。

## 2. 会话与消息

新增：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/sessions` | 会话列表（置顶、更新时间、消息/任务数） |
| PATCH | `/api/sessions/{id}` | `{pinned, session_version}` 置顶 |
| DELETE | `/api/sessions/{id}` | 删除整个会话 |
| DELETE | `/api/sessions/{id}/messages/{message_id}` | 删除消息；`delete_tasks=true` 连同已确认任务删除 |
| POST | `/api/sessions/{id}/messages/last/edit` | 修改最后一条用户消息并重新生成 |

消息字段：`message_id / turn_id / role / text / affected_task_ids`。
所有会话写操作返回/接受 `session_version`；不一致返回 `SESSION_VERSION_CONFLICT`。

规则：
- 普通消息可单独删除；
- 产生过任务的消息删除时，回退该轮之后的消息和未确认任务；
- 已确认任务不能静默删除：返回 `CONFIRMED_TASK_DELETE_CONFLICT`，用户选择 `delete_tasks=true` 才连同日历任务删除；
- 修改最后一条用户消息会清空旧 proposal，旧 proposal 不能再确认。

## 3. 多任务与修改

- `analyze_message_set` 支持“先健身再训练，各1小时，明天晚上” → 两个任务、一个 proposal。
- `classify_intent` 支持 `update_task`：例如“把复习高数改到明天1小时”。
- proposal 增加 `operation=update`、`target_task_id`、`before`、`after`；确认前不覆盖已确认任务。
- 每个任务带 `source_message_id`，消息删除/修改时可回退。

## 4. 文档转候选任务

`POST /api/attachments/parse` 现在返回：

```json
{
  "document_type": "课程通知",
  "candidates": [
    {
      "candidate_id": "c1",
      "title": "实验报告",
      "deadline_text": "请于2026-12-20前提交实验报告，预计2小时",
      "resolved_deadline": "2026-12-20T23:59:00+08:00",
      "estimated_minutes": 120,
      "confidence": 0.85,
      "source_page": 1,
      "source_quote": "...",
      "missing": []
    }
  ],
  "ocr_required": false
}
```

- 支持 TXT/MD/DOCX/PDF 文字提取；DOCX 表格文字随 `w:t` 提取。
- 相对日期以 `document_date`（可选）或上传时间为基准；无法判断返回 `null` + `missing=["deadline"]`，不猜。
- 没有预计时长 → `estimated_minutes=null`，不猜。
- 候选任务**不调用排程器、不写日历**。
- 扫描 PDF/图片：`ocr_required=true`、`candidates=[]`，明确提示；当前没有 OCR/视觉模型，不生成假任务。

## 5. 意图规则与 Prompt

- 新增 `backend/weavetime/intent_rules.json`，优先拦截帮助、寒暄、感谢、乱码、纯数字/日期、确认词。
- 新增 `docs/43-agentarts-system-prompt.md`，要求多任务数组、意图、置信度、缺失字段，不虚构日期/时长，不直接写日历。

## 6. 测试

```bash
cd backend
python -m unittest discover -s tests -t .
# Ran 266 tests ... OK
python tools/smoke_chat.py
# 24/24 passed
```

新增覆盖：跨 Session 删除、时间段不属于任务、删除最后一段、缩短到 0、已完成任务删除、版本冲突、消息回退、多任务、UPDATE_TASK、文档候选/缺时长/模糊日期/图片 OCR 提示。

## 7. 未完成 / 限制

- **没有模型/OCR/视觉模型**：文档候选是确定性规则版；扫描件只返回 `ocr_required`，不提取假任务。
- **AgentArts 真实 Trace**：需要账号和工具注册，当前环境无法执行。
- **网页实操**：环境没有 Node/npm，前端改动无法浏览器验收；后端 HTTP 与 smoke 已跑通。
- 多任务解析当前覆盖“先 A 再 B，各…”句式；更复杂的长文档拆分依赖模型或后续规则扩展。
