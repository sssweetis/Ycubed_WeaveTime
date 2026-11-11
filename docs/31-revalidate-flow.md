# 重验流程（手改计划后如何校验）

> 负责人：李丹阳　日期：2026-11-11
> 对应任务：接入 `/v1/validate` 重验流程（后端部分已完成，前端按本文接入）
> 代码：`backend/weavetime/adapter.py::validate_contract`、`POST /api/validate`
> 测试：`backend/tests/test_revalidate_flow.py`（4 个用例）

---

## 1. 什么时候重验

| 触发 | 是否重验 |
|---|---|
| Agent 刚生成计划 | 顺带返回 `validation_result`，**不必再调** |
| 用户手动拖动/新增/删除计划块 | **必须调** `/api/validate` |
| 用户改了截止时间或任务时长 | 先重新规划，再校验 |
| 只是改任务状态（待办/完成） | 不需要重验 |

原则：**计划内容变了就重验，状态变了不用。**

---

## 2. 时序

```
前端                         后端                        存储
  │  用户拖动/新增块            │                          │
  │ ── POST /api/validate ───▶ │                          │
  │    {tasks, calendar_events,│  契约校验：重叠/依赖/截止/负荷
  │     schedule_draft}        │                          │
  │ ◀── {valid, errors,        │                          │
  │      warnings, metrics} ── │                          │
  │                            │                          │
  │  valid=true  → 允许「确认写入」
  │  valid=false → 标红冲突块，禁止提交
  │                            │
  │ ── POST /api/plan/commit ▶ │ ── 再校验一次 ──▶ 落盘
```

提交时后端会**再校验一遍**（`/api/plan/commit`），不依赖前端是否调用过 validate——这是最后一道闸。

---

## 3. 请求与响应

```json
POST /api/validate
{
  "week_start": "2026-11-02",
  "daily_load_limit_minutes": 360,
  "tasks": [ { "task_id": "T1", "title": "实验报告", "estimated_minutes": 180,
               "constraint_type": "hard", "deadline": "2026-11-06T18:00:00+08:00",
               "dependencies": [] } ],
  "schedule_draft": [
    { "task_id": "T1", "date": "2026-11-02", "start_time": "09:00", "end_time": "12:00" }
  ]
}
```

```json
{
  "valid": false,
  "errors": [
    { "code": "OVERLAP", "message": "任务A 与 任务B 时间重叠", "task_ids": ["T1", "T2"] }
  ],
  "warnings": [
    { "code": "BUFFER_VIOLATION", "message": "两块之间只隔 5 分钟", "task_ids": ["T1", "T2"] }
  ],
  "metrics": { "scheduled_minutes": 180, "daily_load": { "2026-11-02": 180 }, "block_count": 1 }
}
```

---

## 4. 前端要做的三件事

1. **拖动结束才调用**（防抖 300–500ms），不要每帧调；
2. `valid=false` 时：把 `errors[].task_ids` 对应的块标红，顶部显示第一条 message，**禁用「确认写入」**；
3. `valid=true` 但 `warnings` 非空：允许提交，但要展开提示（软约束不阻断）。

状态文案沿用三态：

| valid | 页面 | 按钮 |
|---|---|---|
| true | 绿色「校验通过」 | 可点 |
| false | 红色「存在冲突」+ 冲突列表 | 禁用 |
| 未调用 | 灰色「未校验」 | 可点但提示"改动尚未校验" |

---

## 5. 后端已保证

- 校验是确定性的：同一份 `tasks + schedule_draft` 多次调用结果一致；
- 提交接口会**独立再校验**，前端漏调也不会写入非法计划；
- 错误码固定：`OVERLAP` / `DEPENDENCY_ORDER` / `DEADLINE_MISS` / `DAILY_OVERLOAD` / `EVENT_CONFLICT` 等（见 `docs/18`）。

---

## 6. 测试覆盖（`test_revalidate_flow.py`）

| 用例 | 断言 |
|---|---|
| 生成的计划 | `valid=true` |
| 手改造成重叠 | `valid=false`，含 `OVERLAP` |
| 修正后再次校验 | `valid=true` |
| 手改导致超截止 | `valid=false`，含 `DEADLINE_MISS` |

复现：

```bash
cd backend
python -m unittest tests.test_revalidate_flow -v
```
