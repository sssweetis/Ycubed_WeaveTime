# 11/18 后端请求/响应样例

> 负责人：李丹阳
> 运行环境：`cd backend && python -m weavetime.service`（默认 127.0.0.1:8000）
> 所有时间均为服务端 `Asia/Shanghai`；示例不含令牌。

## 1. 新建对话保留任务/计划

前端“新建对话”现在保留 `chatSessionId` 和当前计划；后端继续用同一个会话：

```json
POST /api/chat
{ "session_id": "s_xxx", "text": "周六开会，2小时" }
```

返回 `type=proposal`，`tasks_preview` 同时包含旧任务“实验报告”和新任务“开会”，
`version` 递增；确认前 `written=false`。新建对话只清空消息，不清空任务。

## 2. 重新生成

```json
POST /api/chat/regenerate
{ "session_id": "s_xxx", "mode": "reschedule" }
```

```json
{
  "type": "proposal",
  "session_id": "s_xxx",
  "proposal_id": "p_new",
  "version": 2,
  "tasks_preview": [{ "task_id": "Txxxx_1", "title": "实验报告" }],
  "schedule_draft": [
    { "task_id": "Txxxx_1", "date": "2026-11-20", "start_time": "14:00", "end_time": "15:30" }
  ],
  "written": false,
  "assistant_message": "我把 1 件事排成了 2 段时间，所有要求都满足了。确认后我再写入日历。"
}
```

- 任务数不变，不追加同名任务；
- 需要“重新询问”时传 `{"mode":"reask","text":"周五前交实验报告，2小时"}`，会更新当前任务再重排。

## 3. 任务清单/完成

```http
GET /api/tasks?week_start=2026-11-16&session_id=s_xxx
```

```json
{
  "week_start": "2026-11-16",
  "tasks": [
    { "task_id": "Txxxx_1", "title": "实验报告", "status": "todo", "estimated_minutes": 120 }
  ],
  "plan_stale": false
}
```

```http
POST /api/tasks/Txxxx_1/complete?week_start=2026-11-16&session_id=s_xxx
```

```json
{
  "task": { "task_id": "Txxxx_1", "status": "done" },
  "completed": true,
  "plan_stale": true
}
```

## 4. Word / PDF / 图片附件

文本：

```json
POST /api/attachments/parse
{ "filename": "通知.txt", "content": "周五前交实验报告" }
```

DOCX/PDF/图片用 base64：

```json
POST /api/attachments/parse
{ "filename": "通知.docx", "content_base64": "UEsDBBQ..." }
```

成功返回：

```json
{
  "supported": true,
  "filename": "通知.docx",
  "type": "docx",
  "size": 12345,
  "parse_status": "parsed",
  "chars": 8,
  "text": "周五前交实验报告",
  "preview": "周五前交实验报告",
  "meta": {},
  "message": "解析完成，可以编辑后发送"
}
```

图片返回 `parse_status=metadata_only`、`meta={format,width,height}`，并提示
“图片文字暂不能自动识别”，不伪造 OCR 文字。

失败：

```json
415 { "error": { "code": "ATTACHMENT_UNSUPPORTED", "message": "暂不支持 .exe 文件..." } }
413 { "error": { "code": "ATTACHMENT_TOO_LARGE", "message": ".pdf 文件不能超过 5120 KB" } }
422 { "error": { "code": "ATTACHMENT_TYPE_MISMATCH", "message": "文件内容不是 PDF（缺少 %PDF 头）" } }
```

## 5. 用户能懂的解释

后端 `assistant_message` / `validation_result.reason` 不再返回“时间块/硬约束”：

```text
我把 1 件事排成了 2 段时间，所有要求都满足了。确认后我再写入日历。
```

排不下时：

```text
我排好了 1 段时间，但有 1 件事当前放不下：课程设计（截止时间前的可用时间不足）。
可以延长截止时间、减少工作量，或者拆到更多天。
```

## 6. Smoke test

```bash
cd backend
python tools/smoke_chat.py
# 24/24 passed
# SMOKE OK
```
