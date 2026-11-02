# 日历读取与计划提交接口（v1）

> 负责人：李丹阳　日期：2026-11-02
> 对应任务：实现日历读取和计划提交的简单数据接口；补充接口测试
> 代码：`backend/weavetime/store.py`（存储）、`backend/weavetime/service.py`（路由）

---

## 1. 范围与取舍

这版只解决"前端能读到日历、能把确认后的计划存下来"，不做多用户、权限、同步。

| 做 | 不做 |
|---|---|
| 按周读事件与任务 | 账号体系、多人协作 |
| 增删改事件、改任务状态 | 与真实教务/日历系统同步 |
| 提交计划并校验后落盘 | 版本历史、回滚 |
| 演示数据一键重置 | 数据库、缓存、消息队列 |

存储用 JSON 文件（零依赖、可直接打开看）：默认 `backend/data/runtime/store.json`，首次运行自动从 `backend/data/store.example.json` 初始化；运行时目录已加入 `.gitignore`。

---

## 2. 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/calendar?week_start=YYYY-MM-DD` | 读一周的固定事件与任务 |
| POST | `/api/calendar/events` | 新增固定事件 |
| DELETE | `/api/calendar/events/{event_id}?week_start=...` | 删除事件 |
| POST | `/api/calendar/tasks` | 新增任务 |
| PATCH | `/api/calendar/tasks/{task_id}?week_start=...` | 改状态（`pending` / `done`）或字段 |
| GET | `/api/plan?week_start=YYYY-MM-DD` | 读已提交的计划 |
| POST | `/api/plan/commit` | **提交计划：先校验，通过才落盘** |

所有接口都要求 `week_start`，格式 `YYYY-MM-DD`；缺省或格式错 → 400 `CONTRACT_ERROR`。

---

## 3. 读日历

```
GET /api/calendar?week_start=2026-11-02
```

```json
{
  "week_start": "2026-11-02",
  "events": [
    { "event_id": "e01", "title": "机器学习课", "date": "2026-11-03",
      "start_time": "08:00", "end_time": "09:40", "recurrence": "weekly", "locked": true }
  ],
  "tasks": [
    { "task_id": "T01", "title": "人工智能实验报告", "deadline": "2026-11-06T18:00:00+08:00",
      "priority": "high", "estimated_minutes": 240, "constraint_type": "hard",
      "dependencies": [], "assumed": false, "status": "pending" }
  ],
  "plan_committed": false
}
```

- 事件按 `date → start_time → event_id` 排序，任务按 `task_id` 排序，**同一份数据每次返回一致**；
- 查询一周没有数据时返回空数组，不报错（前端首次进入不会 404）。

---

## 4. 写日历

新增事件（`event_id` 可省略，服务端生成 `e01`、`e02`…）：

```json
POST /api/calendar/events
{ "week_start": "2026-11-02", "title": "社团活动",
  "date": "2026-11-05", "start_time": "19:00", "end_time": "21:00" }
```

校验规则：

- `title` 必填；`end_time > start_time`；时间必须是合法 `HH:mm`；
- `event_id` 重复 → 409 `DUPLICATE_ID`；
- 删除不存在的事件 → 404 `NOT_FOUND`。

任务状态更新：

```json
PATCH /api/calendar/tasks/T01?week_start=2026-11-02
{ "status": "done" }
```

`status` 只接受 `pending` / `done`，其他值 400。

---

## 5. 提交计划

```json
POST /api/plan/commit
{
  "week_start": "2026-11-02",
  "schedule_draft": [ /* /api/plan 返回的块，原样传回即可 */ ],
  "tasks": [],            // 可选；缺省用存储里的任务
  "calendar_events": []   // 可选；缺省用存储里的事件
}
```

处理顺序：

1. 读取该周任务与事件；
2. 用契约 v1 校验器检查重叠、依赖、截止、负荷、睡眠；
3. **校验不通过 → 422 `PLAN_INVALID`，不写入任何数据**；
4. 通过 → 落盘并返回指纹。

成功响应：

```json
{
  "committed": true,
  "week_start": "2026-11-02",
  "plan_fingerprint": "2c662b19b53df0a4",
  "validation_result": { "status": "pass", "reason": "所有硬约束通过", "errors": [], "warnings": [] },
  "plan": { "blocks": [], "validation": {}, "plan_fingerprint": "2c662b19b53df0a4" }
}
```

**为什么拒绝非法计划**：演示时前端可能传回被手工拖拽过的块，允许写入会让"已提交计划"和"校验结果"互相矛盾。先拒绝，再让用户改，数据才可信。

重复提交同一份计划 → 指纹相同、覆盖写入，接口幂等。

---

## 6. 重置演示数据

```bash
# 删除运行时存储，下次启动会从 store.example.json 重新初始化
rm -rf backend/data/runtime
```

或者改环境变量指向另一份文件：

```powershell
$env:WEAVETIME_STORE_PATH="D:\huawei-ict\Ycubed_WeaveTime\backend\data\runtime\demo2.json"
```

---

## 7. 测试

`backend/tests/test_calendar_api.py`，21 个用例，覆盖：

| 类别 | 覆盖点 |
|---|---|
| 读 | 空周、排序、重复读一致、缺参/错格式 |
| 写 | 自动生成 id、重复 id 409、非法时间、删除、删除不存在 404 |
| 任务 | 改状态、非法状态、缺时长 |
| 提交 | 成功落盘、幂等、非法计划 422 且不落盘、未知任务、空计划 |
| HTTP | 真实起服务，走 `/api/calendar`、`/api/plan/commit`、`/healthz` |

---

## 8. 与主链路的关系

```
前端 ──GET /api/calendar──▶ 后端（读事件/任务）
前端 ──POST /api/plan────▶ 后端 ──(local/proxy)──▶ 排程/AgentArts
前端 ──POST /api/plan/commit──▶ 后端（校验通过才落盘）
前端 ──PATCH /api/calendar/tasks/...──▶ 记录完成状态
```

计划提交是"用户确认"的落地点：**没有调用 commit 就说明计划还没被接受**，这也对应契约里的 `need_confirmation`。
