# 前端字段对照（给任俊瑶）

> 负责人：李丹阳　日期：2026-11-03
> 对应接口：`POST /api/plan`（契约 v1，snake_case）
> 参考：`docs/05-data-contract.md`、`docs/19` 第 3 节、`src/types.ts`

---

## 1. 怎么拿到数据

| 场景 | 做法 |
|---|---|
| 本地 Mock | 直接读 `examples/demo-response-1031.json`，或调 `POST /api/plan`（`PLAN_UPSTREAM_MODE=local`） |
| 真实模式 | 同一个 `/api/plan`，响应里 `mode` 会变成 `proxy` |

前端不需要区分两套字段，**只认一套契约**；`mode` 只用于页面标记（"Mock 数据" / "实时"）。

---

## 2. 顶层字段 → 页面位置

| 字段 | 类型 | 用在哪 | 注意 |
|---|---|---|---|
| `assistant_message` | string | 对话区 Agent 气泡 | 直接渲染，不要改写 |
| `clarifying_questions[]` | array | 追问卡片 | `{id, question, options:[{id,label}], free_input}`；`free_input=true` 才显示输入框 |
| `tasks[]` | array | 任务列表 / 依赖关系 | 字段见第 3 节 |
| `schedule_draft[]` | array | 周视图时间块 | 字段见第 4 节 |
| `unscheduled[]` | array | **未排入区**（必须显示） | 字段见第 5 节 |
| `validation_result` | object | 校验徽标 + 错误列表 | 见第 6 节 |
| `need_confirmation` | boolean | "确认写入"按钮是否可用 | `true` 时按钮高亮，并在旁边提示原因 |
| `metrics` | object（可选） | 右上角统计 | `block_count / scheduled_minutes / unscheduled_count / daily_load` |
| `plan_fingerprint` | string（可选） | 调试/答辩演示 | 同一请求两次应相同 |
| `mode` | `local` / `proxy` / `mock` | 顶部数据来源标识 | 不要把它当成 `validation_result.status` |

---

## 3. `tasks[]`

```ts
interface Task {
  task_id: string;
  title: string;
  deadline: string | null;       // ISO8601，可能为 null
  priority: 'low' | 'medium' | 'high' | 'urgent';
  estimated_minutes: number;
  constraint_type: 'hard' | 'soft';
  dependencies: string[];        // 前置 task_id
  assumed: boolean;              // true = 系统估计，需要显示"估算"标记
  status?: 'todo' | 'doing' | 'done' | 'overdue';  // 前端本地状态，后端不返回
}
```

- **`assumed=true` 必须显示"系统估算"**（例如标题后加淡色标签），否则用户会以为是精确值；
- `urgent` 是契约里的第四档，颜色要和 `high` 区分开；
- `dependencies` 用于画依赖箭头，不要用标题匹配。

---

## 4. `schedule_draft[]`

```ts
interface Block {
  block_id: string;        // `${task_id}#${date}#${start_time}`，直接当 React key
  task_id: string;
  title: string;
  date: string;            // YYYY-MM-DD
  start_time: string;      // HH:mm
  end_time: string;        // HH:mm
  chunk_index: number;     // 同一任务第几段，从 1 开始
  minutes: number;         // 该段时长
  reason: string;          // 为什么排在这里，直接展示
  evidence: string[];      // 依据来源，列表渲染
  confidence: 'high' | 'medium' | 'low';
}
```

`src/types.ts` 目前缺 `block_id / chunk_index / minutes`，建议补成可选字段：

```ts
export interface ScheduleBlock {
  task_id: string;
  block_id?: string;
  chunk_index?: number;
  minutes?: number;
  date: string;
  start_time: string;
  end_time: string;
  reason: string;
  evidence: string[];
  confidence: Confidence;
}
```

**key 规则**：用 `block_id ?? `${task_id}#${date}#${start_time}``。不要只用 `task_id`——一个任务会被拆成多段。

---

## 5. `unscheduled[]`（最容易被漏掉）

```ts
interface UnscheduledTask {
  task_id: string;
  task_title: string;
  reason: string;       // 必须原样展示
  reason_code?: string; // NO_SLOT_BEFORE_DEADLINE / DAILY_LIMIT / NO_FREE_TIME / DEPENDENCY_BLOCKED
  options?: string[];   // 建议动作，例如"延长截止时间"
  placed_minutes?: number;
  remaining_minutes?: number;
}
```

展示建议：

- 放在周视图下方或右侧独立卡片，标题用"未排入（N）"；
- 每条显示 **任务名 + reason + options**，不要折叠成"其他"；
- 与 `need_confirmation=true` 联动：有未排项时，确认按钮文案改成"确认并知悉风险"；
- **不要**把未排任务画成 0 分钟的时间块。

---

## 6. `validation_result`

```ts
interface ValidationResult {
  status: 'not_run' | 'pass' | 'fail';
  reason: string;
  errors: { code?: string; message: string; task_ids?: string[] }[];
  warnings: { code?: string; message: string; task_ids?: string[] }[];
}
```

| status | 徽标 | 页面行为 |
|---|---|---|
| `not_run` | 灰，"未校验" | 不显示绿色对勾；确认按钮旁提示"尚未校验" |
| `pass` | 绿，"校验通过" | 有 `warnings` 时仍要展开"提醒（N）" |
| `fail` | 红，"存在冲突" | 自动展开 errors，点击条目高亮对应块 |

**三条硬规则**

1. 不要把 `not_run` 显示成"通过"；
2. 不要把 `warnings` 藏起来——软约束提醒也要给用户看；
3. `errors` 非空时，`need_confirmation` 必为 `true`，确认按钮要二次确认。

---

## 7. 错误处理（接口层）

| HTTP | code | 建议文案 | 重试 |
|---|---|---|---|
| 400 | `CONTRACT_ERROR` | "输入缺少必要信息：<path>" | 修正后重试 |
| 400 | `SCHEMA_ERROR` | 同上（工具层） | 修正后重试 |
| 401 | `UNAUTHORIZED` | 前端不应出现；出现说明误调了 `/v1/*` | 不重试，报给李丹阳 |
| 422 | `PLAN_INVALID` | "计划未通过校验，已拒绝保存"，并展示 `details` | 用户修改后重提 |
| 502 | `UPSTREAM_BAD_RESPONSE` | "上游返回异常，请稍后重试" | 最多 1 次 |
| 503 | `UPSTREAM_UNAVAILABLE` | "服务暂不可用" | 最多 1 次 |

---

## 8. 最常踩的四个坑

1. **自己拼解释文案**：`reason` / `evidence` 一律原样渲染，前端拼的文案和模型不一致会被评委追问；
2. **用 `task_id` 当块 key**：分段任务会重复，React 会错位；
3. **忽略 `unscheduled`**：这是产品差异化的核心，藏起来等于把"会协商"讲没了；
4. **把 `mode` 当校验状态**：`mode` 只说明数据来源。
