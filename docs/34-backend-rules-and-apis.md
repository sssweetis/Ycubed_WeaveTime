# 后端规则与接口（11/13 版）

> 负责人：李丹阳　日期：2026-11-13
> 主题：日期/周规则、任务状态、任务生命周期、对话澄清、附件、重新排程、事务边界
> 代码：`week.py`、`store.py`、`chat.py`、`service.py`

---

## 1. 日期与周规则（唯一来源：后端）

| 规则 | 实现 |
|---|---|
| “今天” | 服务器东八区真实日期，**不接受客户端传日期** |
| 默认周 | 未传 `week_start` 时，永远使用**真实当天所在周的周一** |
| 显式周 | 传入任何日期都会**归一到该周周一**，响应注明 `week_start_source=explicit` |
| 响应字段 | `week_start` / `week_start_source`（`today` / `explicit`）/ `today` |
| 健康检查 | `GET /healthz` 的 `week` 字段返回 today / currentWeekStart / currentWeekEnd |
| 非法日期 | 返回 400 `CONTRACT_ERROR`，**不创建任何任务** |

示例：

```json
POST /api/plan
{ "tasks": [{ "task_id": "T1", "title": "写作业", "estimated_minutes": 60 }] }

→ {
  "week_start": "2026-11-09",       // 真实当天（11/13）所在周的周一
  "week_start_source": "today",
  "today": "2026-11-13",
  ...
}
```

> 这条规则解决“学习 20 小时被排到错误日期”：没给周时不会再用截止时间反推，而是固定在真实本周。

---

## 2. 任务状态

统一四态，`overdue` 是派生值，不落库：

| 状态 | 含义 | 存储 | 返回 |
|---|---|---|---|
| `todo` | 待开始 | ✅ | ✅ |
| `doing` | 进行中 | ✅ | ✅ |
| `done` | 已完成 | ✅ | ✅ |
| `overdue` | 未完成且已过截止 | ❌（派生） | ✅ |

- 旧数据里的 `pending` 读入时自动视为 `todo`；
- 编辑状态只接受 `todo/doing/done`，传 `overdue` 或 `finished` → 400；
- 派生规则：`status != done` 且 `deadline < now` → `overdue`。

---

## 3. 任务生命周期接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/calendar` | 读本周事件与任务（可省略 `week_start`） |
| GET | `/api/tasks` | 只读任务清单，返回 `{week_start, tasks, plan_stale}`；支持 `session_id` |
| POST | `/api/calendar/tasks` | 新建任务 |
| PATCH | `/api/calendar/tasks/{id}` | 改标题、截止、优先级、时长、依赖、状态 |
| POST | `/api/tasks/{id}/complete` | 标记完成，返回 `{task, completed, plan_stale}` |
| DELETE | `/api/calendar/tasks/{id}` | 删除任务 |
| POST | `/api/calendar/tasks/merge` | 合并多个任务，并重新校验已提交计划 |
| POST | `/api/chat/regenerate` | 重新生成：复用当前会话任务，返回新 proposal，不新增任务 |
| POST | `/api/plan/regenerate` | 按当前任务重新生成计划（不写入） |
| POST | `/api/plan/reschedule` | 重新排程并返回与当前草案的差异（不写入） |
| POST | `/api/plan/commit` | 用户确认写入（会再校验一次） |

### 编辑/删除/合并的影响

- 任一编辑、删除、合并都会把已提交计划标记为 `stale=true`；
- 合并会重新跑校验，返回 `revalidation: {valid, errors, warnings, metrics}`；
- 前端应提示“计划已过期，请重新生成”。

合并规则：

- 至少两个任务；时长求和（上限 1440）；
- 截止取最早；优先级取最高；硬约束任一为硬则合并为硬；
- 依赖取并集并去掉被合并的 id；
- 返回 `{task, removed, plan_stale, revalidation}`。

---

## 4. 对话：Session + 槽位 + 四种返回类型

`POST /api/chat` 是唯一对话入口。会话跨请求保存在 `backend/data/runtime/sessions.json`
（可用 `WEAVETIME_SESSION_PATH` 覆盖），按 `session_id` 隔离；排程只读当前会话的
`tasks`，不读全局日历。所有“今天/本周/当前时间”以服务端 `Asia/Shanghai` 为准。

请求：

```json
{ "session_id": "s_xxx（可省略，省略则新建）", "text": "周五前交实验报告，4小时" }
```

返回 `type` 固定为四种之一：

| type | 何时返回 | 是否写任务/计划 |
|---|---|---|
| `clarification` | 缺任务名/时长/日期，或“你好”“1”“周五”“可以”等非任务输入 | **否** |
| `proposal` | 信息齐全，已排好草案；带 `proposal_id`、`version`、`expires_at` | **否** |
| `negotiation` | 排不下（如明天前做 20 小时），给可协商选项，不报 500/422 | **否** |
| `confirmed` | 调 `/api/chat/confirm` 且校验通过 | **是** |

`clarification` 关键字段：

```json
{
  "type": "clarification",
  "session_id": "s_xxx",
  "assistant_message": "这件事最晚什么时候要完成？",
  "clarifying_questions": [...],
  "draft": { "title": "实验报告", "duration_minutes": 240 },
  "tasks_preview": [],
  "written": false
}
```

草稿只写 `sessions.json`，任务列表和日历都不动；下一轮补槽位时继续用同一个
`session_id`。

`proposal` 关键字段：

```json
{
  "type": "proposal",
  "session_id": "s_xxx",
  "proposal_id": "p_abc123",
  "version": 1,
  "expires_at": "2026-11-17T20:30:00+08:00",
  "tasks_preview": [...],
  "schedule_draft": [...],
  "validation_result": {...},
  "need_confirmation": true,
  "written": false
}
```

`negotiation` 不是错误：返回 `requested_minutes`、`scheduled_minutes`、`unscheduled`
和 `options`（延长截止 / 减少工作量 / 拆到更多天），由用户选择后重新发起。

### 4.1 确认写入

`POST /api/chat/confirm`：

```json
{ "session_id": "s_xxx", "proposal_id": "p_abc123", "version": 1 }
```

确认时按顺序检查：proposal 是否存在 → 是否已确认 → 版本是否一致 → 是否过期 →
草稿是否变化 → 任务是否已过期 → 计划块是否重叠/超截止 → 重新排程是否一致。
全部通过才一次性写任务和计划（store 单次原子写）。

失败错误码（HTTP 409/410）：

| code | 含义 |
|---|---|
| `NEED_CLARIFICATION` | 没有可确认的方案，先补槽位 |
| `TASK_EXPIRED` | 任务截止时间已经过去 |
| `SCHEDULE_CONFLICT` | 确认前出现新的重叠/排不下 |
| `PLAN_STALE` | 任务或时间变化，原方案失效 |
| `PROPOSAL_ALREADY_CONFIRMED` | 重复确认（含两个浏览器同时确认） |
| `PROPOSAL_EXPIRED` | proposal 过期 |
| `PROPOSAL_VERSION_CONFLICT` | 版本号不一致 |

### 4.2 能力与计划过期

`GET /api/capabilities` 固定返回：

```json
{
  "version": "1.0",
  "week": { "today": "...", "currentWeekStart": "...", "timezone": "Asia/Shanghai" },
  "attachments": { "enabled": true, "types": ["txt"], "maxBytes": 65536 },
  "chat": { "enabled": true, "session": true, "types": ["clarification", "proposal", "negotiation", "confirmed"] },
  "plan": { "planStale": true, "proposalVersion": true },
  "tasks": { "create": true, "update": true, "delete": true, "merge": true },
  "errorCodes": ["NEED_CLARIFICATION", "TASK_EXPIRED", "SCHEDULE_CONFLICT", "PLAN_STALE", "PROPOSAL_ALREADY_CONFIRMED"]
}
```

`GET /api/plan` 与 `/api/calendar` 固定返回 `plan_stale`（同时保留 `planStale` 兼容前端），
任务编辑/删除/合并后由后端置为 `true`；前端应提示“计划已过期，请重新生成”。

> 任务编辑、删除、合并必须走后端 `PATCH/DELETE/POST` 接口，不能只改前端内存。

---

## 5. 附件：Word / PDF / 图片 / 文本

| 接口 | 行为 |
|---|---|
| GET `/api/capabilities` | 返回 `attachments.types`、`maxBytes`、`maxBytesByType`、`parseStatus` |
| POST `/api/attachments/parse` | 解析文本、DOCX、PDF、PNG/JPG；二进制用 `content_base64` |

- 文本（txt/md/markdown/csv）≤ 64 KB；DOCX/PDF/图片 ≤ 5 MB；
- 返回 `{filename, type, size, parse_status, chars, text, preview, meta, message}`；
- `parse_status`：`parsed`（提取到文字）、`metadata_only`（图片只读尺寸）、`no_text`（文件正常但没有文字）；
- 失败：415 `ATTACHMENT_UNSUPPORTED`、413 `ATTACHMENT_TOO_LARGE`、400 `ATTACHMENT_ENCODING` / `ATTACHMENT_BINARY_REQUIRED`、422 `ATTACHMENT_CORRUPT` / `ATTACHMENT_TYPE_MISMATCH`；
- 图片暂不做 OCR，返回尺寸和“请补充图片中的文字”的提示，不伪造文字；
- 解析结果**不会自动创建任务**，必须走 `/api/chat` 澄清 + 用户确认。

前端要求：根据 `/api/capabilities` 显示或隐藏附件按钮；隐藏时标注“附件解析待接入”，不要留一个点了没反应的入口。

---

## 6. 事务边界：坏请求只影响当前请求

| 场景 | 保证 |
|---|---|
| 字段拼错 / 类型错误 | 400，**存储不变** |
| 非法日期 / 非法状态 | 400，**存储不变** |
| 聊天澄清 | 200，**不写任务** |
| 附件解析 | 200/415/413，**不写任务** |
| 计划校验失败 | 422，**不提交计划** |
| 重新生成/重新排程 | 200，**不写计划**（只有 commit 写） |

实现方式：所有写操作先解析校验、再一次性原子替换 JSON 文件；失败路径直接抛错，不触碰存储。

测试覆盖：`tests/test_chat_attachment.py`、`tests/test_task_lifecycle.py` 都有“失败后任务数不变”的断言。

---

## 7. 排程器：专注上限与休息缓冲

- **90 分钟专注上限**：可拆分任务的单块时长 ≤ `focusBlockMinutes`（默认 90），即使任务自定义了更大的 `max_chunk_minutes` 也会被压到 90；
- **休息缓冲**：任意两个相邻块之间至少 `bufferMinutes`（默认 15），**同一任务的多段之间也要留**；
- 例外：`splittable=false` 的任务按用户要求整块放入，可能超过 90 分钟（会在 `reason` 里说明）；
- 任务合并/编辑后，已提交计划标记 stale，合并接口会重新校验。

测试：`tests/test_scheduler.py::TestSchedulerConstraints`（上限 + 缓冲逐块断言）。

---

## 8. 健康检查

`GET /healthz` 现在返回：

```json
{
  "status": "ok",
  "week": { "today": "2026-11-13", "currentWeekStart": "2026-11-09", "currentWeekEnd": "2026-11-15" },
  "store": { "file": "store.json", "exists": true },
  "knowledge": { "chunk_count": 12, "sources": ["校历.md", "..."], "threshold": 0.15 },
  "attachments": { "enabled": true, "types": ["txt", "md", "markdown", "csv"], "maxBytes": 65536 },
  "toolTokenEnabled": true,
  "planApi": { "mode": "local", "upstreamConfigured": false }
}
```

用途：部署后一眼确认“周规则、存储、知识库、附件、令牌、编排模式”是否就绪。

---

## 9. 回归

```bash
cd backend
python -m unittest discover -s tests -t .      # 194 个
python tools/local_e2e.py                      # 13 项
python tools/boundary_report.py                # 20 条
python tools/eval_report.py                    # 30 条
```
