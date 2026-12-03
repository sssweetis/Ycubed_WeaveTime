# AgentArts HTTP Runtime 桥接实现与诊断（2026-12-03）

> 分支：`feat/agentarts-http-bridge`
> 状态：**代码与本地测试完成；真实鉴权短调用被凭据/环境阻塞，线上仍 local。**

## 1. 已确认的直接证据

在本机（无凭据）对运行时域名做无害探测：

| 请求 | 结果 | 说明 |
|---|---|---|
| `POST https://defaultgw-.../runtimes/managed-weavetime-planner-v0/invocations` | **401** | 域名/path 可达，缺鉴权；不是 URL 拼错 |
| `GET/POST .../runtimes/.../ws` | **401** | WS 路径仍存在，但不能证明旧 CLI 兼容 |
| `GET .../ping` | 404 | 不是标准 AgentArts 健康端点 |
| 本机到 `1.95.90.149:80/8000` | 连接超时 | 诊断环境的网络/安全组问题，不能据此判断线上宕机 |

旧桥源码 `bridge/agentarts_client.py` 只支持：

```text
--url ws://.../ws --auth-type iam --ak ... --sk ... --session-id ... --message ...
```

没有 `/invocations`、`Authorization`、`X-Sdk-Content-Sha256`、`X-Invoke-Mode`、`x-hw-agentarts-session-id`。

## 2. 新桥实现

新增 `bridge/agentarts_http_client.py`：

- URL：`POST /runtimes/{runtime_name}/invocations`
- 鉴权：
  - `api_key`：`Authorization: Bearer ...`
  - `iam`：V11-HMAC-SHA256 + `X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD`（依赖 `apig_sdk`）
  - `none`：仅测试用
- 请求体可配置：
  - `input`（默认，按当前 ExecuteRuntime 示例）
  - `query`
  - `inputs_query`
  - `message`
  - `inputs_input`
- Header：
  - `x-hw-agentarts-session-id`
  - `X-Request-Id`
  - `X-Invoke-Mode` **只有显式配置才发送**，未确认不猜
- 响应：
  - 普通 JSON：`output`/`result`/`response`/契约对象
  - SSE：`data:` 多帧拼接，取最后一个契约 JSON
  - 2xx 但无契约 → `not_run`，不伪造
  - 401/5xx/空响应/坏 JSON → 抛错，桥返回 502

`/plan` 对外契约不变。

## 3. `/api/chat` proxy

`chat_flow.chat_turn` 在 `PLAN_UPSTREAM_MODE=proxy` 时：

- 调用 `plan_from_contract` → 桥 `/plan` → AgentArts `/invocations`；
- 用 AgentArts 返回的 `tasks/schedule_draft/validation_result` 建立 proposal；
- proposal 标记 `source=agentarts`；
- 确认时只校验并写入返回的计划，不再调用本地 Scheduler；
- local 模式保持不变。

## 4. 测试

```text
bridge:  17 tests OK
backend: 274 tests OK
```

新增：

- `bridge/tests/test_agentarts_http_client.py`
  - 本地真实 HTTP 成功（`{"output": contract}`）
  - SSE 成功
  - 401 脱敏
  - body mode query
  - 缺 API Key
  - 2xx 坏 JSON 不得产生假成功
- `backend/tests/test_proxy_chat.py`
  - proxy `/api/chat` 返回 proposal，确认后写入
  - 上游 500 时任务数为 0、无 proposal（失败回滚）

## 5. 运行方式（需要凭据，不能入库）

```text
AGENTARTS_HTTP_URL=https://<运行时访问域名>/runtimes/managed-weavetime-planner-v0/invocations
AGENTARTS_AUTH_MODE=api_key
AGENTARTS_API_KEY=<运行时 API Key>
AGENTARTS_BODY_MODE=input
```

或 IAM：

```text
AGENTARTS_AUTH_MODE=iam
AGENTARTS_AK=<AK>
AGENTARTS_SK=<SK>
AGENTARTS_REGION=cn-southwest-2
```

先跑一次短调用：

```bash
cd bridge
python probe_runtime.py
```

通过后启动桥：

```bash
set BRIDGE_CLIENT=agentarts_http_client:call
python server.py
```

后端：

```text
PLAN_UPSTREAM_MODE=proxy
PLAN_UPSTREAM_URL=http://127.0.0.1:8100/plan
```

**当前不切换线上 proxy。**

## 6. 仍阻塞

- 运行时实际入站认证方式（API Key / IAM）和凭据未提供；
- 无法执行一次真实 `/invocations` 短调用，因此不能确认实际请求体（`input`/`query`/`inputs.query`）和响应体（`output` / SSE）；
- 诊断环境到公网网站端口超时，无法完成网站真实模式端到端；
- 在这些确认前，不能标“AgentArts 与网站后端已联通”。
