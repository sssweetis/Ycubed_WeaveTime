# WeaveTime 排程工具（后端 v1）

排程与校验的确定性实现，**零第三方依赖**（只用 Python 3.10 标准库），任何一台装了 Python 的电脑都能直接跑。

设计说明见 [`docs/06-scheduler-tool-and-agentarts.md`](../docs/06-scheduler-tool-and-agentarts.md)。

---

## 快速开始

```bash
cd backend

# 1) 跑全部测试样例，看摘要
python -m weavetime.cli data/cases.json

# 2) 跑单元测试（266 个）
python -m unittest discover -s tests -t .

# 3) 稳定性检查：每个样例跑 3 次，比对指纹
python -m weavetime.cli data/cases.json --stability 3

# 4) 启动 HTTP 服务（默认 127.0.0.1:8000）
python -m weavetime.service
```

Windows PowerShell 指定端口：

```powershell
$env:WEAVETIME_PORT="8000"; python -m weavetime.service
```

---

## 目录结构

```
backend/
├── weavetime/
│   ├── timeutil.py     时间解析、区间运算、canonical JSON、指纹
│   ├── models.py       数据结构 + JSON 解析（未知字段直接报错）
│   ├── scheduler.py    排程器 v1（确定性贪心）
│   ├── validator.py    校验器（13 类规则）
│   ├── adapter.py      契约 v1（snake_case）↔ 工具层（camelCase）适配
│   ├── orchestrator.py 统一入口 /api/plan（local / proxy 两种模式）
│   ├── store.py        日历 / 任务 / 已提交计划的 JSON 存储
│   ├── sessions.py     跨请求会话存储（草稿 / proposal / 确认状态）
│   ├── chat_flow.py    意图路由 + 槽位 + 排程 + 确认状态机
│   ├── documents.py    文档分类 / 候选任务（规则版，不写日历）
│   ├── intent_rules.json 人工维护的意图拦截规则
│   ├── chat.py         无状态对话兼容入口
│   ├── service.py      HTTP 服务（stdlib http.server）
│   └── cli.py          命令行入口
├── data/cases.json     5 条测试样例
├── data/store.example.json  演示数据模板（首次运行复制到 data/runtime/）
├── schemas/            请求 / 响应 JSON Schema（工具注册、前端契约）
├── tools/check_remote.py   公网自检脚本（健康 + 鉴权 + 排程 + 校验 + 契约）
├── tools/capture_tool_call.py  一次短调用取证（不写令牌）
├── tools/smoke_chat.py    对话/排程 smoke test（队长 7 条清单）
├── tools/import_corpus.py  官方语料导入（强制来源/更新时间）
├── tools/knowledge_audit.py 语料核验审计（未核验退出码 1）
├── tests/              266 个单元测试 + 黄金快照
└── openapi.yaml        工具注册用的 OpenAPI 描述
```

---

## 测试样例

| id | 场景 | 考察点 |
|---|---|---|
| `case_a` | 竞赛冲刺周 | 固定课表、任务拆分、软硬约束、睡眠保护 |
| `case_b` | 考试周 + 跨人依赖 | 外部依赖、依赖顺序、考试前倒排 |
| `case_c` | 多 DDL 冲突 | 过载识别、敢说"排不下"、硬任务不部分塞入 |
| `case_d` | 极简输入 | 缺字段标注、系统估计证据、可解释字段 |
| `case_e` | 不可行 + 依赖阻塞 | 原因码、依赖阻塞、软任务仍可排 |

样例全部为脱敏演示数据，不含任何真实个人信息。

---

## JSON Schema 与黄金快照

| 文件 | 用途 |
|---|---|
| `schemas/request.schema.json` | 请求体结构，给 AgentArts 工具注册、前端契约、队友对齐字段用 |
| `schemas/plan.schema.json` | 响应结构，含 `issues` 的全部 code 枚举 |
| `tests/golden/*.json` | 5 条样例的完整计划快照 |

两层防漂移：

1. `tests/test_schema_sync.py`：Schema 与代码必须一致——代码多出字段、枚举不同、required 没被强制，测试都会失败；
2. `tests/test_golden.py`：任何算法改动导致已有场景输出变化，测试都会失败，必须显式更新快照。

确认输出变化是有意为之（例如修 bug 或调规则）后，重新生成快照：

```bash
python -m tests.regen_golden
```

并在提交信息里写清"为什么输出变了"，方便回溯。

---

## 命令行

```bash
python -m weavetime.cli data/cases.json                 # 摘要表
python -m weavetime.cli data/cases.json --case case_a   # 单个样例完整计划
python -m weavetime.cli data/cases.json --validate      # 只看校验问题
python -m weavetime.cli data/cases.json --stability 3   # 稳定性检查
python -m weavetime.cli data/cases.json --export out/   # 导出计划 JSON
```

---

## HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/healthz` | 健康检查（含当前编排模式与上游配置状态） |
| GET | `/v1/schema` | 字段说明 |
| **POST** | **`/api/plan`** | **统一编排入口：契约 v1 进、契约 v1 出（前端只调这个）** |
| POST | `/api/validate` | 契约 v1 校验（用户手改计划后复验） |
| POST | `/v1/schedule` | 底层排程工具 |
| POST | `/v1/validate` | 底层校验工具 |
| GET | `/api/calendar?week_start=YYYY-MM-DD` | 读一周的固定事件与任务 |
| POST | `/api/calendar/events` | 新增固定事件 |
| DELETE | `/api/calendar/events/{event_id}` | 删除事件 |
| POST | `/api/calendar/tasks` | 新增任务 |
| PATCH | `/api/calendar/tasks/{task_id}` | 编辑任务（标题/截止/优先级/时长/状态） |
| DELETE | `/api/calendar/tasks/{task_id}` | 删除任务 |
| POST | `/api/calendar/tasks/merge` | 合并任务并重新校验已提交计划 |
| GET | `/api/plan?week_start=YYYY-MM-DD` | 读已提交的计划 |
| POST | `/api/plan/commit` | 提交计划（校验通过才落盘） |
| POST | `/api/plan/regenerate` | 按当前任务重新生成（不写入） |
| POST | `/api/plan/reschedule` | 重新排程并返回差异（不写入） |
| POST | `/api/chat` | 对话：先澄清，信息齐全只给草案，不直接建任务 |
| GET | `/api/capabilities` | 附件支持类型、周上下文、能力开关 |
| POST | `/api/attachments/parse` | 解析 txt/md/csv 文本，不自动建任务 |

**周规则**：省略 `week_start` 时使用服务器真实当天所在周的周一；显式传入会归一到周一，响应带 `week_start_source`。详见 [`docs/34-backend-rules-and-apis.md`](../docs/34-backend-rules-and-apis.md)。

日历与计划存储在 JSON 文件里：默认 `data/runtime/store.json`，首次运行从 `data/store.example.json` 初始化；删除 `data/runtime/` 即可重置演示数据。接口细节见 [`docs/14-calendar-and-plan-api.md`](../docs/14-calendar-and-plan-api.md)。

`/api/plan` 有两种模式，用环境变量切换：

| 变量 | 默认 | 说明 |
|---|---|---|
| `PLAN_UPSTREAM_MODE` | `local` | `local`：本地排程，不耗 token；`proxy`：转发到 AgentArts 网关 |
| `PLAN_UPSTREAM_URL` | 空 | proxy 模式的上游地址（只在服务端配置） |
| `PLAN_UPSTREAM_AUTH` | 空 | 鉴权头；AK/SK 不进代码与仓库 |

完整契约、错误码与公网部署选项见 [`docs/13-plan-api.md`](../docs/13-plan-api.md)。

调用示例（PowerShell）：

```powershell
$body = Get-Content -Raw data/cases.json | ConvertFrom-Json
$req = $body.cases[0].request | ConvertTo-Json -Depth 20 -Compress
Invoke-RestMethod -Uri http://127.0.0.1:8000/v1/schedule -Method POST `
  -Body $req -ContentType "application/json; charset=utf-8"
```

或 Python：

```python
import json, urllib.request

case = json.load(open("data/cases.json", encoding="utf-8"))["cases"][0]
req = urllib.request.Request(
    "http://127.0.0.1:8000/v1/schedule",
    data=json.dumps(case["request"]).encode("utf-8"),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req) as resp:
    payload = json.load(resp)
print(payload["planFingerprint"], payload["plan"]["summary"])
```

响应要点：

- `requestFingerprint` / `planFingerprint`：与时间无关的指纹，同一请求两次调用完全相同；
- `plan.blocks[]`：每块带 `reason` / `evidence` / `confidence`；
- `plan.unscheduled[]`：放不下的任务，带 `reasonCode` 与可选动作；
- `plan.issues[]`：校验问题，`error` 级别的存在即表示硬约束未满足。

错误格式：

```json
{"error": {"code": "SCHEMA_ERROR", "message": "...", "details": [{"path": "$.constraints.horizonStart", "message": "..."}]}}
```

---

## 公网开发与访问令牌

当通过 ECS 或其他稳定公网地址暴露服务时，必须设置：

```powershell
$env:WEAVETIME_TOOL_TOKEN="随机长令牌"
```

`/v1/schedule` 和 `/v1/validate` 必须携带：

```text
X-WeaveTime-Token: <WEAVETIME_TOOL_TOKEN>
```

`/healthz` 和 `/v1/schema` 保持公开。未配置令牌时仅建议本地开发使用。

## 设计要点

1. **模型不参与"排得对不对"的判断**：排程与校验都是确定性代码，可测试、可复现。
2. **同一时间段不会被放两次**：每放一块都从可用时段中扣除。
3. **硬约束任务不接受"部分排入"**：放不下就整体撤销并说明原因，避免计划看起来完成了实际没有。
4. **不可拆分任务忽略专注上限**：整块放入，否则进 `unscheduled`。
5. **不输出时间戳**：计划里没有任何与运行时刻相关的字段，保证指纹稳定。

---

## 常见问题

| 现象 | 处理 |
|---|---|
| `ModuleNotFoundError: weavetime` | 必须在 `backend/` 目录下运行，或设置 `PYTHONPATH` 指向 `backend/` |
| 端口被占用 | 设 `WEAVETIME_PORT=8010` 换端口 |
| 中文乱码 | 终端编码设为 UTF-8；HTTP 响应已声明 `charset=utf-8` |
| 想接真实模型 | 本工具不调用大模型；模型调用在 AgentArts 侧完成，本服务只负责排程与校验 |

---

## 下一步

- 11/1：注册为 AgentArts 自定义工具（需要公网地址，`openapi.yaml` 已备好）；
- 11/2：补日历读取与计划提交接口；
- 11/8：实现最小改动重规划（输出 `ChangeSet`）。
