# 代理接口说明（`/api/plan`）与环境变量矩阵

> 负责人：李丹阳　日期：2026-11-03
> 对应任务：验证同一请求 fingerprint 一致；输出代理接口说明；复核部署所需环境变量
> 配套：`docs/13-plan-api.md`（入口契约）、`docs/17-fingerprint-report.md`（一致性实测）、`deploy/README.md`（部署）

---

## 1. 谁调用谁

```
① 前端（浏览器）
      │  POST /api/plan            （契约 v1，snake_case）
      ▼
② 本服务（ECS）
      │  PLAN_UPSTREAM_MODE=local  → 本地排程，不花 token
      │  PLAN_UPSTREAM_MODE=proxy  → 转发给上游（HTTP，契约 v1）
      ▼
③ 上游（二选一）
      a) 签名 HTTP 桥（推荐）──▶ AgentArts 运行时（WebSocket + IAM 签名）
      b) 已是 HTTP 的网关（若平台提供）
```

另一条独立链路是给 AgentArts 当工具用：

```
AgentArts 智能体 ── POST /v1/schedule（带 X-WeaveTime-Token 或 Bearer）──▶ 本服务排程
```

两条链路共用一个服务，但**入口不同、鉴权不同**，不要混。

---

## 2. 为什么需要"签名 HTTP 桥"

AgentArts 运行时不是普通 REST：

- 传输是 **WebSocket**；
- 鉴权是 **IAM AK/SK + V11-HMAC-SHA256 签名**；
- 调用方需要自己算签名、维护会话。

因此 `PLAN_UPSTREAM_URL` **不能**直接填运行时地址。两种做法：

| 方案 | 做法 | 评估 |
|---|---|---|
| **a. 签名桥（推荐）** | 把队长本地的 `managed_agents_client.py` 包一层 HTTP（本机或 ECS），对外只暴露 `POST /plan`，返回契约 v1 | 后端零改动；AK/SK 只存在桥里；11/8 能最快跑通 |
| b. 平台网关 | 若 AgentArts 后续提供带鉴权的 HTTP 网关，直接填地址 | 取决于平台，当前没有 |

桥的最小接口约定：

```
POST http://127.0.0.1:8100/plan
Content-Type: application/json
{契约 v1 请求}

→ 200 {assistant_message, tasks, schedule_draft, validation_result, need_confirmation}
```

桥不需要实现排程逻辑，只负责"签名 + 转发 + 把运行时输出整理成契约 v1"。

---

## 3. `/api/plan` 的代理行为

| 项 | 约定 |
|---|---|
| 方法/路径 | `POST /api/plan` |
| 请求 | 契约 v1（`week_start`、`tasks`、`calendar_events`…） |
| 透传内容 | 请求体**原样**转发，不改字段 |
| 透传鉴权 | 若配置 `PLAN_UPSTREAM_AUTH`，作为 `Authorization` 头附上 |
| 超时 | `PLAN_UPSTREAM_TIMEOUT`，默认 30 秒 |
| 成功 | 上游 200 且含契约必需字段 → 原样返回，并加 `mode: "proxy"` |
| 失败 | 见第 5 节错误码；**不会**回退到本地排程（避免"以为是 AgentArts 其实是本地算的"） |
| 指纹 | proxy 模式的 `plan_fingerprint` 以上游为准，本地不承诺确定性 |

---

## 4. 环境变量矩阵

### 4.1 本服务（ECS）

| 变量 | 必填 | 默认 | 敏感 | 说明 |
|---|---|---|---|---|
| `WEAVETIME_HOST` | 生产必填 | `127.0.0.1` | 否 | ECS 上设 `0.0.0.0` |
| `WEAVETIME_PORT` | 否 | `8000` | 否 | 也兼容 `APP_PORT` |
| `WEAVETIME_TOOL_TOKEN` | 公网必填 | 空（不校验） | **是** | `/v1/*` 的令牌；空值仅限本地 |
| `WEAVETIME_STORE_PATH` | 否 | `backend/data/runtime/store.json` | 否 | 日历/计划存储 |
| `PLAN_UPSTREAM_MODE` | 否 | `local` | 否 | `local` / `proxy` |
| `PLAN_UPSTREAM_URL` | proxy 必填 | 空 | 否（地址本身不敏感） | 上游 HTTP 地址 |
| `PLAN_UPSTREAM_AUTH` | 否 | 空 | **是** | 上游鉴权头，如 `Bearer xxx` |
| `PLAN_UPSTREAM_TIMEOUT` | 否 | `30` | 否 | 秒 |
| `WEAVETIME_ACCESS_LOG` | 否 | 未设置 | 否 | 设 `1` 打印访问日志，默认静默 |

### 4.2 不在本服务里（AgentArts 侧 / 桥）

| 变量 | 归属 | 说明 |
|---|---|---|
| `AGENTARTS_WS_URL` / `AGENTARTS_REGION` | 桥 / 队长本地 | 运行时地址 |
| `AGENTARTS_AK` / `AGENTARTS_SK` | 桥 / 队长本地 | **绝不进本服务、不进仓库、不发群** |
| `MAAS_BASE_URL` / `MAAS_MODEL` | AgentArts 应用配置 | 当前 `GLM-5.3` |

> 结论：本服务只需要 9 个变量，其中**只有 2 个敏感**（`WEAVETIME_TOOL_TOKEN`、`PLAN_UPSTREAM_AUTH`），都不进代码仓库。

---

## 5. 错误码与排查

| HTTP | code | 含义 | 排查 |
|---|---|---|---|
| 400 | `CONTRACT_ERROR` | 请求字段缺失/类型错误 | 看 `details[].path` |
| 400 | `SCHEMA_ERROR` | 工具层结构错误 | 对照 `backend/schemas/request.schema.json` |
| 401 | `UNAUTHORIZED` | 工具令牌缺失/错误 | 检查 `X-WeaveTime-Token` 或 `Authorization: Bearer` |
| 422 | `PLAN_INVALID` | 提交的计划未通过校验 | 看 `details[]` 里的 `OVERLAP` / `DEADLINE_MISS` 等 |
| 502 | `UPSTREAM_BAD_RESPONSE` | 上游 5xx、非 JSON、缺契约字段 | 看桥日志；确认桥返回的是契约 v1 |
| 503 | `UPSTREAM_UNAVAILABLE` | 未配 `PLAN_UPSTREAM_URL` 或连不上 | 检查变量、桥是否启动、端口/安全组 |
| 500 | `INTERNAL_ERROR` | 兜底 | 看 `journalctl -u weavetime` |

**映射原则**：上游返回 401/403/429 时**不原样透传**，统一映射为 502，避免前端误以为"本地工具令牌错了"；
只有本服务自己的 `/v1/*` 令牌校验失败才是 401。

---

## 5.1 日志与脱敏（11/9 加固）

| 项 | 行为 |
|---|---|
| 访问日志 | 默认关闭；`WEAVETIME_ACCESS_LOG=1` 时只记录请求行（方法 + 路径 + 状态），**不记录请求体与请求头** |
| 错误响应 | 只返回结构化 `error.code/message/details`，不回显 `Authorization` / `X-WeaveTime-Token` |
| 桥日志 | 默认关闭；开启后同样不打印请求体 |
| 客户端错误 | `bridge/agentarts_client.py` 会把 AK/SK、工具令牌、上游鉴权头替换为 `***` 再抛错 |
| 测试 | `test_token_never_echoed_in_error_response`、`test_nonzero_exit_raises_and_redacts`、`test_upstream_auth_and_rate_limit_errors_are_not_passed_through` |

> 答辩口径：日志里永远不会出现密钥；出问题时看的是状态码与字段路径，不是明文凭据。

---

## 6. 部署与验证（摘要）

```bash
# ECS 上（详见 deploy/README.md）
sudo systemctl enable --now weavetime
curl -s http://127.0.0.1:8000/healthz

# 本地电脑
python backend/tools/check_remote.py --base http://<公网IP>:8000 --token <WEAVETIME_TOOL_TOKEN>
```

三项 PASS 的顺序是：`/healthz`（服务活着）→ `/v1/schedule`（工具可用且令牌正确）→ `/api/plan`（编排入口可用）。

---

## 7. 安全边界（要写进答辩的）

1. **AK/SK 只存在桥或队长本机**，本服务与前端都不接触；
2. **`/v1/*` 有令牌**；`/api/*` 不校验令牌（前端同源，避免把令牌发到浏览器）；
3. 因此公网部署时建议：`/v1/*` 只对 AgentArts 出口放行（安全组或 Nginx 白名单），`/api/*` 只对前端域名放行；
4. 令牌泄露时：改 `WEAVETIME_TOOL_TOKEN` → 重启服务 → 更新 AgentArts 工具配置，三步完成轮换。

---

## 8. 一致性口径（答辩用）

- **本地排程/工具层**：同输入同输出，5 样例 × 5 次指纹一致，打乱输入顺序不变（见 `docs/17`）；
- **proxy 模式**：确定性由上游决定，本地**不做承诺**；
- 现场演示时比对的 `requestFingerprint` / `planFingerprint` 仅在 local 模式下有意义，这一点必须说清，避免被追问时露怯。
