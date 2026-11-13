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
| POST | `/api/calendar/tasks` | 新建任务 |
| PATCH | `/api/calendar/tasks/{id}` | 改标题、截止、优先级、时长、依赖、状态 |
| DELETE | `/api/calendar/tasks/{id}` | 删除任务 |
| POST | `/api/calendar/tasks/merge` | 合并多个任务，并重新校验已提交计划 |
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

## 4. 对话：先澄清，不提前建任务

`POST /api/chat`：

```json
{ "text": "学习20小时" }
```

```json
{
  "mode": "clarify",
  "assistant_message": "先确认两个信息，确认后我再排，不会提前创建任务。",
  "clarifying_questions": [
    { "id": "q_deadline", "question": "这件事最晚什么时候要完成？", "options": [...], "free_input": true },
    { "id": "q_subject", "question": "具体要完成什么？", "options": [...], "free_input": true }
  ],
  "tasks_preview": [],
  "need_confirmation": false,
  "written": false
}
```

信息齐全时：

```json
{ "text": "周五前写完实验报告，大概4小时" }
→ { "mode": "propose", "tasks_preview": [{...}], "need_confirmation": true, "written": false }
```

**两条硬规则**：

1. 缺截止 / 缺时长 / 对象太模糊（“学习”“复习”）→ 只问，不建；
2. 即使信息齐全也只返回 `propose`，**写入必须由用户确认后另调接口**。

支持的时间表达：今天/明天/后天、周X/星期X、M月D日、YYYY-MM-DD；非法日期（2月30日）返回澄清问题而不是异常。

---

## 5. 附件：真正解析，或明确拒绝

| 接口 | 行为 |
|---|---|
| GET `/api/capabilities` | 返回支持的附件类型与大小上限，前端据此决定是否显示入口 |
| POST `/api/attachments/parse` | 解析 `.txt/.md/.csv` 文本，返回内容与预览 |

- 支持：`txt / md / markdown / csv`，≤ 64 KB；
- 不支持的类型 → **415** `ATTACHMENT_UNSUPPORTED`，并返回支持列表；
- 超大 → **413** `ATTACHMENT_TOO_LARGE`；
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
