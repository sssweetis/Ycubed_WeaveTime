# 排程工具设计与 AgentArts 接入说明

> 负责人：李丹阳　日期：2026-10-29
> 对应任务：定义任务/时间/依赖/硬约束/软偏好 JSON 结构；建立 5 条测试样例和校验器骨架；实现第一版排程工具并补单元测试；封装为 AgentArts 可调用服务并保证结果稳定
> 代码位置：`backend/`（纯 Python 标准库，零第三方依赖）

---

## 1. 今天交付了什么

```
backend/
├── weavetime/
│   ├── timeutil.py     时间解析、区间运算、canonical JSON 与指纹
│   ├── models.py       数据结构 + JSON 解析校验（未知字段直接报错）
│   ├── scheduler.py    排程器 v1（确定性贪心）
│   ├── validator.py    校验器（13 类规则，全部确定性判断）
│   ├── service.py      HTTP 服务（stdlib，零依赖）
│   └── cli.py          命令行：跑样例 / 校验 / 稳定性检查 / 导出
├── data/cases.json     5 条测试样例（对应 docs/03 的三个真实场景）
└── tests/              59 个单元测试（结构 / 排程 / 校验 / 稳定性）
```

**测试结果**：`python -m unittest discover -s tests -t .` → 59 passed；5 条样例连续 3 次运行指纹完全一致；打乱 tasks/events 输入顺序结果不变。

---

## 2. JSON 结构定义（v1）

### 2.1 顶层

```jsonc
{
  "schemaVersion": "1.0.0",        // 可选
  "constraints": { ... },          // 必填，规划周期与偏好
  "events": [ ... ],               // 固定安排（课程/会议/兼职）
  "tasks": [ ... ]                 // 待安排任务
}
```

未知字段会直接返回 `SCHEMA_ERROR` 并指出字段路径——这是故意的：大模型拼错字段名时要能被立刻发现并自我纠正。

### 2.2 constraints

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `horizonStart` | ISO8601 | 无 | 规划周期起点，建议周一零点；缺省时取所有任务/事件最早时间所在周的周一 |
| `horizonDays` | int | 7 | 规划天数，1–31 |
| `sleepStart` / `sleepEnd` | "HH:MM" | 23:30 / 07:30 | 睡眠保护窗，支持跨夜 |
| `workWindowStart` / `workWindowEnd` | "HH:MM" | 08:00 / 23:00 | 可工作时段 |
| `dailyTaskLimitMinutes` | int | 360 | 每日任务总时长上限 |
| `focusBlockMinutes` | int | 90 | 单个专注块上限 |
| `bufferMinutes` | int | 15 | 不同任务之间的最小间隔 |
| `preferredFocusWindows` | [["09:00","11:30"]] | 空 | 偏好专注时段，设置后任务只能落在这些时段 |
| `noWorkDays` | [1..7] | 空 | 不排任务的星期（1=周一） |
| `granularityMinutes` | int | 15 | 时间粒度 |

### 2.3 tasks

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `id` / `title` | string | 必填 | 任务标识与名称 |
| `deadline` | ISO8601 | 可空 | 截止时间；空表示无截止 |
| `estimateMinutes` | int | 必填 | 预计时长，15–1440 |
| `estimateSource` | user/model/history | user | 时长来源，决定 evidence 文案 |
| `priority` | high/medium/low | medium | 优先级 |
| `splittable` | bool | true | 是否允许拆成多段 |
| `minChunkMinutes` | int | 30 | 最小块长（最后一段允许是余量） |
| `maxChunkMinutes` | int | 空 | 单块上限，空则用 `focusBlockMinutes` |
| `dependsOn` | [id] | [] | 前置任务 |
| `constraintLevel` | hard/soft | hard | hard：必须完成；soft：可放弃 |
| `locked` + `start`/`end` | bool + ISO | false | 锁定任务原样保留，不参与重排 |
| `sourceText` | string | 空 | 用户原话，写进 evidence |
| `missing` | [string] | [] | 待确认字段，会提示给用户 |

### 2.4 events

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `id` / `title` | string | 必填 | |
| `start` / `end` | ISO8601 | 必填 | 首次发生时间 |
| `recurrence` | none/daily/weekly | none | 重复规则 |
| `locked` | bool | true | 是否不可移动 |

---

## 3. 排程算法（v1，确定性贪心）

```
① 计算"不可动"部分：固定事件 + 锁定任务 + 睡眠窗 + 非工作日 + 工作时段之外
        ↓
② 任务排序键：(截止时间, 优先级, 预计时长降序, id)      ← 完全确定，无随机
        ↓
③ 依赖拓扑：被依赖的任务先处理；同层仍按 ② 排序
        ↓
④ 贪心放置：从最早可用空档开始，块长 ≤ 专注上限，块间保留 buffer，
   受每日上限与偏好时段约束；同一时间段不会被放两次
        ↓
⑤ 放不下 → 不硬塞：
   · 软约束任务：允许部分排入，剩余进 unscheduled
   · 硬约束任务：已放的部分整体撤销，整个任务进 unscheduled
        ↓
⑥ 每个块输出 reason / evidence / confidence
```

**为什么排程不用大模型**：冲突、依赖、负荷这些判断必须 100% 可复现、可测试。模型只负责"把用户的话变成上面的 JSON"和"把结果解释给人听"——这是答辩时的核心口径。

**复杂度**：任务数 × 空档数 × 粒度，20 个任务规模下毫秒级，本地演示无压力。

---

## 4. 校验器规则（13 类）

| code | 级别 | 含义 |
|---|---|---|
| `EVENT_CONFLICT` | error | 与固定安排重叠 |
| `SLEEP_VIOLATION` | error | 落在睡眠时段 |
| `WORKWINDOW_VIOLATION` | error | 超出可工作时段 |
| `NO_WORKDAY_VIOLATION` | error | 排在不排任务的星期 |
| `OVERLAP` | error | 两个时间块重叠 |
| `DEPENDENCY_ORDER` | error | 后继任务早于前置任务完成 |
| `DEADLINE_MISS` | error（软约束任务为 warning） | 晚于截止 |
| `DAILY_OVERLOAD` | error | 单日任务总时长超上限 |
| `UNSPLITTABLE_SPLIT` | error | 不允许拆分的任务被拆开 |
| `MIN_CHUNK_VIOLATION` | error | 非末段短于最小块 |
| `LOCKED_TASK_MOVED` | error | 锁定任务被移动 |
| `MISSING_TASK` | error/warning | 任务完全没进计划 |
| `BUFFER_VIOLATION` / `PREF_WINDOW_VIOLATION` | warning | 间隔不足 / 不在偏好时段 |

`summary.hardConstraintSatisfied` = 没有任何 error，直接作为评测表的"硬约束满足率"分子。

---

## 5. HTTP API

启动：

```bash
cd backend
python -m weavetime.service            # 默认 127.0.0.1:8000
# 或指定端口
set WEAVETIME_PORT=8000 && python -m weavetime.service
```

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/healthz` | 健康检查 |
| GET | `/v1/schema` | 接口与字段说明（可直接给 AgentArts 工具配置参考） |
| POST | `/v1/schedule` | 排程，返回 `plan` |
| POST | `/v1/validate` | 只校验给定 `blocks`，返回 `issues` + `summary` |

响应包装（`/v1/schedule`）：

```jsonc
{
  "toolVersion": "weavetime-scheduler/1.0.0",
  "schemaVersion": "1.0.0",
  "requestFingerprint": "ff95299b21eb274d",   // 请求内容指纹，与时间无关
  "planFingerprint": "37b0aa9589e40094",      // 计划指纹，与时间无关
  "plan": {
    "blocks": [{ "taskId", "taskTitle", "start", "end", "chunkIndex",
                 "chunkMinutes", "reason", "evidence", "confidence" }],
    "unscheduled": [{ "taskId", "reasonCode", "reason", "placedMinutes",
                      "remainingMinutes", "options" }],
    "issues": [{ "code", "severity", "message", "taskIds" }],
    "summary": { "blockCount", "scheduledMinutes", "unscheduledCount",
                 "errorCount", "warningCount", "hardConstraintSatisfied",
                 "maxDailyLoadMinutes", "dailyLoadMinutes", ... }
  }
}
```

错误格式（400，字段级，便于大模型自我纠正）：

```json
{
  "error": {
    "code": "SCHEMA_ERROR",
    "message": "缺少 horizonStart（规划周期起点，建议传周一）",
    "details": [{ "path": "$.constraints.horizonStart", "message": "..." }]
  }
}
```

命令行：

```bash
python -m weavetime.cli data/cases.json              # 全部样例摘要
python -m weavetime.cli data/cases.json --case case_a # 单个样例完整计划
python -m weavetime.cli data/cases.json --validate    # 只看校验问题
python -m weavetime.cli data/cases.json --stability 3 # 稳定性检查
python -m weavetime.cli data/cases.json --export out/ # 导出计划 JSON
```

---

## 6. 稳定性是怎么保证的（评委可能会追问）

| 保证 | 做法 | 测试 |
|---|---|---|
| 无随机源 | 不用 random / uuid / time.time | `test_no_time_based_or_random_fields_in_plan` |
| 无隐式顺序 | 排序键含 id 兜底；输出 JSON 键排序 | `test_input_order_does_not_matter` |
| 无浮点时间 | 全部用带时区 datetime + 整数分钟 | 结构与算法评审 |
| 指纹可现场比对 | `requestFingerprint` / `planFingerprint` 与时间无关 | `test_request_fingerprint_ignores_key_order` |

**现场演示用法**：同一请求连点两次，两个 `planFingerprint` 完全相同——比说十句"我们结果稳定"都管用。

---

## 7. 接入 AgentArts 作为可调用工具

> 平台对自定义工具的具体格式（OpenAPI / URL+参数 / MCP）以控制台实际要求为准，下面按最常见的 HTTP 工具写法准备，11/1 接入时按平台提示微调。

**前置条件**：AgentArts 要能访问到这个服务，所以需要公网地址。三条路，按优先级：

1. 部署到华为云 ECS（2C4G 足够），绑定域名或 IP——**决赛要求可公网访问，迟早要做**；
2. 内网穿透（cpolar / frp）临时演示，仅限开发期；
3. 平台若支持"本地/MCP 托管"，按平台要求注册。

**工具描述写法**（给模型的工具说明，直接可用）：

```
名称：schedule_week
用途：把结构化任务与固定安排排成一周计划。只做排程与校验，不生成自然语言解释。
输入：{tasks, events, constraints}，字段见 /v1/schema。
输出：{blocks, unscheduled, issues, summary}。
约束：
- 相同输入必须得到相同结果，服务端已保证；
- 若返回 error 且 code=SCHEMA_ERROR，按 details 中的 path 修正后重试；
- unscheduled 非空时，必须把 reason 原样转告用户，不得自行改写或忽略。
```

**需要主 Agent 遵守的两条纪律**（写进系统提示词）：

1. 调 `schedule_week` 之前，任务字段必须已由理解 Agent 抽取完整；缺字段先追问，不要传空值碰运气；
2. `unscheduled` 与 `issues` 必须展示给用户，**不允许模型自作主张改时间**。

`backend/openapi.yaml` 提供了最小 OpenAPI 描述，可直接作为工具注册的起点。

---

## 8. 已知限制与下一步

| 限制 | 计划 |
|---|---|
| 只有"首次规划"，没有重规划 | 11/8 设计最小改动重规划，输出 `ChangeSet` |
| 没有"读取真实日历" | 11/2 做简单数据接口，MVP 用演示数据 |
| 没有知识库检索 | 11/4 接知识库工具，返回来源 + 片段号 + 相似度 |
| 5 条样例 | 11/6 扩到 15 条，11/15 扩到 30 条并做基线对比 |
| 单用户演示 | 比赛范围如此，不做账号体系 |

---

## 9. 与每日计划的对应

| 计划任务 | 今天状态 |
|---|---|
| 定义 JSON 结构 | ✅ 完成（docs/06 第 2 节 + `models.py`） |
| 5 条测试样例 | ✅ 完成（`backend/data/cases.json`） |
| 校验器骨架 | ✅ 完成并覆盖 13 类规则（`validator.py`） |
| 第一版排程工具 + 单元测试 | ✅ 完成，59 个测试全过 |
| 封装为 AgentArts 可调用服务 | ✅ 本地服务完成（`service.py` + `openapi.yaml`）；平台注册待 11/1 |
| 相同输入结果稳定 | ✅ 已用测试与指纹证明 |
