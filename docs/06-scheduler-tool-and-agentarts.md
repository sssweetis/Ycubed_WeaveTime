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
├── schemas/            request / plan 的 JSON Schema（机器可读的结构定义）
└── tests/              113 个单元测试（结构 / 排程 / 校验 / 稳定性 / Schema 一致性 / 黄金快照）
```

**测试结果**：`python -m unittest discover -s tests -t .` → 71 passed；5 条样例连续 3 次运行指纹完全一致；打乱 tasks/events 输入顺序结果不变。

---

## 2. JSON 结构定义（v1）

机器可读版本：`backend/schemas/request.schema.json` 与 `backend/schemas/plan.schema.json`（JSON Schema 2020-12）。
下面是同一份结构的人读版。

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
| `id` / `title` | string | 必填 | 事件标识与名称（课程、会议、兼职等） |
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
| 输出不因重构漂移 | 5 条样例的完整计划存为黄金快照，逐字段比对 | `test_golden.py`（`tests/golden/`） |
| Schema 与代码不分叉 | 字段、required、枚举、issue code 双向校验 | `test_schema_sync.py` |

**现场演示用法**：同一请求连点两次，两个 `planFingerprint` 完全相同——比说十句"我们结果稳定"都管用。

---

## 7. 接入 AgentArts 作为可调用工具

> **控制台实测（10/29）**：应用入口在「开发中心 → 智能体管理」，工具/Skill 配置在「开发配置」，部署在「智能体运行时」，对外访问走「网关」；**新建智能体时可选工作流 / 多智能体编排**，11/8 直接在平台内编排四个角色。
> 注册路径是：**智能体管理 → 选择 `weavetime-planner-v0` → 工具/Skill → 新增自定义工具（HTTP）→ 填 URL 与参数 → 保存并发版**；调用链在「观测」里看。
> 平台对自定义工具的具体格式（OpenAPI / URL+参数 / MCP）以页面要求为准，下面按最常见的 HTTP 工具写法准备。

**前置条件**：AgentArts 要能访问到这个服务，所以需要公网地址（当前运行时已有网关域名，但那是 AgentArts 侧入口，不等于能访问我们的服务）。三条路，按优先级：

1. 部署到华为云 ECS（2C4G 足够），绑定域名或 IP——**决赛要求可公网访问，迟早要做**；
2. 内网穿透（cpolar / frp）临时演示，仅限开发期；
3. 平台若支持"自定义工具/MCP 托管"，按平台要求注册（需在"开发配置"里确认）。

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
| 5 条样例的黄金快照 | ✅ 完成（`backend/tests/golden/`，`test_golden.py` 逐字段比对） |
| JSON Schema（机器可读） | ✅ 完成（`backend/schemas/request.schema.json`、`plan.schema.json`） |
| 校验器骨架 | ✅ 完成并覆盖 13 类规则（`validator.py`） |
| 第一版排程工具 + 单元测试 | ✅ 完成，113 个测试全过 |
| 封装为 AgentArts 可调用服务 | ✅ 本地服务完成（`service.py` + `openapi.yaml`）；平台注册待 10/31 |
| 相同输入结果稳定 | ✅ 已用测试与指纹证明 |

---

## 10. 与 AgentArts 当前输出包的对齐（10/30 补充）

队长 10/30 的首跑返回了 `tasks`、`schedule_draft`、`validation_result`、`need_confirmation`、`clarifying_questions` 五个字段。它和排程工具的边界必须写死，否则 10/31 联调一定返工。

**边界原则**：Agent 负责“把话变成参数 + 把结果讲给人听”，排程工具只负责“给定参数算计划”。两边用同一套字段，不做二次翻译。

| Agent 输出字段 | 来源 | 与工具的对应关系 |
|---|---|---|
| `tasks[]` | 理解 Agent 从对话抽取 | 直接作为 `/v1/schedule` 的 `tasks`；字段名必须一致（`estimateMinutes` / `dependsOn` / `constraintLevel`） |
| `constraints` | 对话中的作息与偏好 | 直接作为请求的 `constraints` |
| `schedule_draft` | **工具返回** | 等于工具返回的 `plan.blocks`，不要模型自己重写时间 |
| `validation_result` | **工具返回** | 由 `plan.issues` + `plan.summary` 组成，`status` 取 `passed` / `failed` / `not_run` |
| `need_confirmation` | 工具返回推导 | `plan.unscheduled` 非空 或 `errorCount > 0` 时为 `true` |
| `clarifying_questions[]` | 理解 Agent 生成 | 采用对象结构（与 10/30 实测一致），不再退回字符串数组 |

`clarifying_questions` 建议结构（前端可直接渲染）：

```json
{
  "question": "实验报告大概要写几个小时？",
  "options": ["4 小时", "6 小时", "不确定"],
  "allowFreeText": true,
  "relatedTaskId": "t_report",
  "why": "时长决定能否在截止前排完"
}
```

**三条硬规则（写进主 Agent 提示词）**

1. `schedule_draft` 的时间只能来自工具返回，**模型不得自行编造或微调**；
2. `validation_result.status` 只能是 `not_run` / `passed` / `failed`；工具没调用就必须是 `not_run`，不许伪造成 `passed`；
3. `unscheduled` 非空时，`need_confirmation` 必须为 `true`，并把 `reason` 原样转述。

> 10/30 首跑已经做对了第 2 条（缺信息时返回空计划 + `not_run`），保持这个习惯。
