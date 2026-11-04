# 2026-11-04 验证报告（李丹阳）

> 对应队长布置的 5 项：测试与 `/api/plan`、proxy 桥 dry-run、令牌与指纹、边界场景、commit 保护。
> 结论：**全部完成**；边界场景还额外抓出 3 个真实缺陷并已修复。
> 相关：`docs/22-boundary-scenarios.md`（20 条明细）、`docs/21-exception-test-checklist.md`

---

## 1. 后端测试与 `/api/plan` 实跑

**测试数**：计划里写 113，实际已扩到 **134 个**（新增边界场景与异常用例）。

```
python -m unittest discover -s tests -t .
Ran 134 tests in 7.4s
OK
```

一次 `/api/plan`（local 模式）的实际输出摘要：

```
STATUS fail   BLOCKS 3   UNSCHEDULED 1   FP c08960cbe6294f45

MSG 已生成 3 个时间块，但有 1 个任务排不下：竞赛作品信息表（截止时间前的可用时间不足…）。
    需要你确认是否延期或减少工作量。

UNSCHEDULED
[{
  "task_id": "T02",
  "task_title": "竞赛作品信息表",
  "reason_code": "NO_SLOT_BEFORE_DEADLINE",
  "reason": "截止时间前的可用时间不足，放入会超时或被其他任务占满；已尝试排入的部分已撤销，未把无法完成的任务写进计划",
  "options": ["延长截止时间", "减少预计时长", "提高优先级（当前为high）"],
  "placed_minutes": 0,
  "remaining_minutes": 120
}]
```

> 这里同时验证了"硬任务放不下 → 整体撤销、不部分写入"的行为。

---

## 2. proxy 桥 dry-run

本地起桥（mock 客户端）+ 后端 `proxy` 模式，实际结果：

```
bridge  /healthz → {"client": "mock_client:call", "status": "ok"}
service /healthz → {"planApi": {"mode": "proxy", "upstreamConfigured": true,
                                "upstreamHost": "127.0.0.1:8100"}}

POST /api/plan →
  mode=proxy  bridge=mock  status=not_run  blocks=2
  message=[MOCK 桥] 收到 2 个任务，返回 2 个占位时间块。
```

映射与异常覆盖（测试名可在 `docs/21` 查）：

| 场景 | 结果 |
|---|---|
| 401（无令牌 / 错令牌） | ✅ 401 `UNAUTHORIZED` |
| 400（字段缺失 / 拼错） | ✅ 400 `CONTRACT_ERROR`，带 `details[].path` |
| 超时（客户端 1s / 上游 1s） | ✅ 502 `UPSTREAM_BAD_RESPONSE`（桥）/ 503（代理） |
| 上游 500 / 非 JSON / 缺字段 | ✅ 502 |
| `pass` | 无 error 且无未排 |
| `fail` | 有 error 或有未排 |
| `not_run` | 桥 mock / 模型只回自然语言 |

---

## 3. 工具令牌与指纹

```
POST /v1/schedule 无令牌      → 401
POST /v1/schedule 正确令牌    → 200（blocks=2）
Authorization: Bearer <token> → 200（兼容）
```

同一请求连续 3 次：

```
3 runs unique fingerprints: 1  {'5aaccd763e0c1d6b'}
```

完整报告（5 次 × 5 样例 + 乱序 + 契约层）见 `docs/17`。

---

## 4. 20 条边界场景

数据源 `backend/data/boundary_cases.json`，执行器 `backend/weavetime/scenarios.py`，
报告 `docs/22-boundary-scenarios.md`，回归测试 `tests/test_boundary_scenarios.py`。

**20/20 通过**，覆盖：

| 类别 | 条数 | 例子 |
|---|---|---|
| 时间重叠 | 1 | 截止前唯一空档被课程占住 |
| 时间不足 | 1 | 只剩 1 小时，任务要 3 小时 |
| 依赖 | 1 | 前置失败 → 后继 `DEPENDENCY_BLOCKED` |
| 无空档 | 1 | 整周被固定安排占满 |
| 截止冲突 | 1 | 三个 4 小时任务撞同一截止 |
| 每日上限 / 不可拆分 / 锁定 / 软约束 / 睡眠 / 最小块 / 空输入 / 拆分 | 8 | — |
| 非法字段 | 5 | 拼错、缺时长、非法优先级、重复 id、未知依赖 |
| 校验器重叠 | 1 | 手改后 `OVERLAP` |
| 计划提交 | 1 | 非法 422 + 重复提交幂等 |

### 这批场景抓出的 3 个真实缺陷（已修）

1. **`/api/plan` 没返回 `unscheduled`**：契约与前端类型都有，适配层漏了 → 已补，字段与
   `schemas/plan.schema.json` 完全对齐；
2. **适配层丢掉 `splittable` / `max_chunk_minutes`**：不可拆分任务被拆段 → 已补映射；
3. **拼错字段被静默忽略**（如 `estimateMintes`）→ 适配层改为拒绝未知字段并给出路径；
   另修正 `NO_FREE_TIME` 与 `NO_SLOT_BEFORE_DEADLINE` 的判定边界。

---

## 5. `/api/plan/commit` 保护

```
非法计划（两块重叠）→ 422 PLAN_INVALID
提交后存储：committed = false（没有写入）
合法计划提交两次 → 指纹相同（幂等）
落盘后回读：committed = true，指纹 a08b28cc5dbe6e19
```

对应测试：`test_calendar_api::test_invalid_draft_rejected_and_not_persisted`、
`test_commit_is_idempotent`、边界场景 `b20_commit_guard`。

---

## 6. 复现命令

```bash
cd backend
python -m unittest discover -s tests -t .          # 134 个
python tools/local_e2e.py                          # 13 项链路
python tools/boundary_report.py                    # 20 条边界场景
python tools/fingerprint_report.py --out ../docs/17-fingerprint-report.md

cd ../bridge
python -m unittest discover -s tests -t .          # 10 个
```
