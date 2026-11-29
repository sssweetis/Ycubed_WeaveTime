# 本地完整适配链路报告

> 负责人：李丹阳　日期：2026-11-03（对应计划 11/6）
> 目的：在 ECS 与真实 AgentArts 就绪前，先证明「日历 → 排程 → 校验 → 提交 → 回读」整条链路在本地可跑、可复现、错误可定位。
> 结论：**13 项全部通过**；代理链路（service proxy → 桥）本地打通，但**真实 AgentArts 调用尚未验证**，不能对外宣称主链路完成。

---

## 1. 一键自检

```bash
cd backend
python tools/local_e2e.py
```

实际输出（2026-11-03）：

```
检查项                               结果    说明
----------------------------------------------------------------------------------------
GET /healthz                      PASS  mode=local
GET /api/calendar（演示数据）           PASS  events=2 tasks=2
POST /api/calendar/events         PASS  event_id=e03
POST /api/plan（生成计划）              PASS  status=pass blocks=4
重复调用 fingerprint 一致               PASS  fingerprint=2487972eb7da2b11
POST /api/plan/commit（落盘）         PASS  fingerprint=2487972eb7da2b11
GET /api/plan（回读）                 PASS  blocks=4
PATCH /api/calendar/tasks/{id}    PASS  T01=done
POST /v1/schedule 无令牌 → 401       PASS  status=401
POST /v1/schedule 正确令牌 → 200      PASS  blocks=2
字段缺失 → 400 且带 path                PASS  $.tasks[0].estimated_minutes
非法计划 → 422 且不落盘                   PASS  status=422
未知路径 → 404                        PASS  status=404
----------------------------------------------------------------------------------------
合计 13 项，失败 0 项
```

覆盖了计划里要求的三项检查：`/healthz`、工具令牌、错误返回。

---

## 2. 代理链路（本地假上游）

```bash
# 终端 A
cd bridge && python server.py            # 127.0.0.1:8100，mock 客户端

# 终端 B
cd backend
$env:PLAN_UPSTREAM_MODE="proxy"
$env:PLAN_UPSTREAM_URL="http://127.0.0.1:8100/plan"
python -m weavetime.service
```

实际输出：

```
bridge  /healthz → {"client": "mock_client:call", "status": "ok"}
service /healthz → {"planApi": {"mode": "proxy", "upstreamConfigured": true,
                                "upstreamHost": "127.0.0.1:8100"}}

POST /api/plan →
  mode=proxy  bridge=mock  status=not_run  blocks=2
  message=[MOCK 桥] 收到 2 个任务，返回 2 个占位时间块。
```

关键点：mock 桥把 `validation_result.status` 标成 `not_run`，并带 `bridge: "mock"`，**不会假装校验通过**。
真实调用只差把 `BRIDGE_CLIENT` 换成队长的签名客户端（见 `bridge/README.md` 第 3 节）。

---

## 3. 字段映射核对

| 场景 | 期望 | 实际 | 依据 |
|---|---|---|---|
| 硬任务排不下 | `status=fail`、`need_confirmation=true`、`errors` 非空 | 一致 | `tests/test_adapter.py::TestInfeasible` |
| 计划块重叠 | `valid=false`、`errors[].code=OVERLAP` | 一致 | `test_overlap_detected` |
| 只有间隔不足（warning） | `valid=true`、`warnings` 非空 | 一致 | `test_warnings_only_still_valid` |
| 未知任务进计划 | 400 `CONTRACT_ERROR` | 一致 | `test_unknown_task_rejected` |
| 提交非法计划 | 422 `PLAN_INVALID`，不落盘 | 一致 | `test_calendar_api.py` |
| 同一请求两次 | `plan_fingerprint` 相同 | 一致 | `docs/17` |
| 上游返回错/连不上 | 502 / 503 | 一致 | `test_proxy_e2e.py` |

`unscheduled` 与 `validation_result` 的对应关系（写进前端展示逻辑）：

```
unscheduled 非空            → need_confirmation = true，status = fail
issues 里有 error           → status = fail
issues 只有 warning         → status 可 pass，但 warnings 必须展示
soft 任务放不下             → 进 unscheduled（不是 error），同样需要用户确认
```

---

## 4. 复现命令

```bash
cd backend
python tools/local_e2e.py                                  # 13 项链路
python -m unittest discover -s tests -t .                  # 266 个测试
python tools/fingerprint_report.py --out ../docs/17-fingerprint-report.md
```

---

## 5. 仍未验证（必须等真实环境）

| 项 | 阻塞 | 验收方式 |
|---|---|---|
| 真实 AgentArts 调用 | 需要 ECS + 签名桥 + AK/SK | `/api/plan` 返回 `mode=proxy` 且文案来自模型；「观测」有记录 |
| 工具注册 | 需要公网地址 | AgentArts 里调用 `schedule_week` 成功 |
| 公网可达性 | ECS 未部署 | `check_remote.py` 三项 PASS |
| 延迟与费用 | 需真实调用 | 记录 latency / token，写入评测表 |

**口径**：本地链路完成 ≠ 主链路完成。对外只能说"本地全链路已通过，云端待部署"。
