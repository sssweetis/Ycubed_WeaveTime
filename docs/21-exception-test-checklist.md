# 异常与边界测试清单（11/9）

> 负责人：李丹阳　日期：2026-11-03
> 目标：把"失败时怎么表现"变成可复现的测试，而不是靠临场发挥。
> 运行：`cd backend && python -m unittest discover -s tests -t .` + `cd bridge && python -m unittest discover -s tests -t .`

---

## 1. 测试矩阵

| # | 场景 | 触发方式 | 期望结果 | 已有测试 | 状态 |
|---|---|---|---|---|---|
| 1 | 签名客户端超时 | `FAKE_MODE=slow` + `AGENTARTS_TIMEOUT=1` | 抛 `RuntimeError: 超时` → 桥 502 | `bridge/tests::test_client_timeout` | ✅ |
| 2 | 代理上游超时 | stub 延迟 3s + `PLAN_UPSTREAM_TIMEOUT=1` | 503 `UPSTREAM_UNAVAILABLE` | `test_upstream_timeout_maps_to_503` | ✅ |
| 3 | 上游 500 | stub 返回 500 | 502 `UPSTREAM_BAD_RESPONSE` | `test_upstream_500_maps_to_502` | ✅ |
| 4 | 上游非 JSON | stub 返回 `not-json` | 502，提示不是合法 JSON | `test_upstream_bad_json_maps_to_502` | ✅ |
| 5 | 上游缺契约字段 | stub 只返回 `assistant_message` | 502，提示缺哪些字段 | `test_upstream_missing_keys_maps_to_502` | ✅ |
| 6 | 上游连不上 | 关闭端口 | 503 | `test_unreachable_maps_to_503` | ✅ |
| 7 | 未配置上游地址 | 删除 `PLAN_UPSTREAM_URL` | 503，提示变量名 | `test_missing_url_maps_to_503` | ✅ |
| 8 | 字段缺失 | `/api/plan` 去掉 `estimated_minutes` | 400 + `details[].path=$.tasks[0].estimated_minutes` | `local_e2e` 第 11 项；`test_models` | ✅ |
| 9 | 令牌缺失 | `/v1/schedule` 不带 header | 401 `UNAUTHORIZED` | `test_auth::test_schedule_without_token_401` | ✅ |
| 10 | 令牌错误 | 带错误 `X-WeaveTime-Token` | 401 | `test_auth::test_schedule_with_wrong_token_401` | ✅ |
| 11 | Bearer 兼容 | `Authorization: Bearer <token>` | 200 | `test_auth::test_bearer_fallback` | ✅ |
| 12 | 提交非法计划 | 两个重叠块 | 422 `PLAN_INVALID`，且不落盘 | `test_calendar_api::test_invalid_draft_rejected_and_not_persisted` | ✅ |
| 13 | 计划含未知任务 | 块引用 `T99` | 400 `CONTRACT_ERROR` | `test_calendar_api::test_unknown_task_rejected` | ✅ |
| 14 | 排不下（unscheduled） | 截止早于可用时间 | `status=fail`、`need_confirmation=true`、`errors` 非空 | `test_adapter::TestInfeasible` | ✅ |
| 15 | 只有 warning | 两块间隔 5 分钟 | `valid=true`、`warnings` 含 `BUFFER_VIOLATION` | `test_warnings_only_still_valid` | ✅ |
| 16 | 未知路径 | `GET /no-such-path` | 404 | `local_e2e` 第 13 项 | ✅ |
| 17 | 模型只回自然语言 | fake 客户端 `FAKE_MODE=text` | 桥返回 `not_run` + 空计划，不编造 | `test_text_only_marks_not_run` | ✅ |
| 18 | 模型回代码块 JSON | `FAKE_MODE=fenced` | 正常解析 | `test_parses_fenced_json` | ✅ |
| 19 | 密钥泄露 | 客户端报错回显 AK/SK | 错误信息中替换为 `***` | `test_nonzero_exit_raises_and_redacts` | ✅ |
| 20 | 上游 401/403/429 | stub 返回对应状态 | 502，不向前端透传 401 | `test_upstream_auth_and_rate_limit_errors_are_not_passed_through` | ✅ |
| 21 | 令牌回显 | 带令牌触发 400 | 响应体不含令牌 | `test_token_never_echoed_in_error_response` | ✅ |
| 22 | 知识库无依据 | 问"量子纠缠与超导材料" | `found=false`，不编造 | `test_no_evidence_returns_not_found` | ✅ |

合计：**19 项**，其中后端 203 个测试、桥 10 个测试覆盖。

---

## 2. 还测不了的（等真实环境）

| 项 | 为什么现在测不了 | 真实链路上怎么验 |
|---|---|---|
| AgentArts 端到端超时 | 需要真实运行时 | 断网/限流时观察 `/api/plan` 是否 502/503，并记录耗时 |
| 模型输出大段非 JSON | 需要真实模型 | 观察是否走 `not_run` 兜底、是否仍展示原文摘要 |
| 令牌轮换 | 需要服务器改环境变量 | 改 `WEAVETIME_TOOL_TOKEN` → 重启 → 旧令牌应 401 |
| 并发与重复提交 | 单用户演示，未做压测 | 连点两次确认，检查计划是否幂等（指纹一致） |
| 时区/夏令时 | 固定 `+08:00` | 换一台时区不同的机器跑 `local_e2e`，结果应一致 |

---

## 3. 手工复现命令（答辩/排障用）

```bash
# 全链路 13 项（含 401/400/422/404）
cd backend && python tools/local_e2e.py

# 代理异常（本地假上游，不花钱）
cd backend && python -m unittest tests.test_proxy_e2e -v

# 令牌
cd backend && python -m unittest tests.test_auth -v

# 桥的解析与超时
cd bridge && python -m unittest discover -s tests -t . -v
```

---

## 4. 前端联调时的三个观察点

1. `validation_result.status=not_run` 时，界面**不能**显示绿色"通过"；
2. `unscheduled` 非空时，确认按钮要变成"确认并知悉风险"，并列出原因；
3. 502/503 时只自动重试一次，第二次失败要给出"稍后再试"而不是无限转圈。
