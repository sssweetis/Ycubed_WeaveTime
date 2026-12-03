# AgentArts Runtime Invocation HTTP 桥接

> 日期：2026-12-03
> 替换对象：旧 `agentarts_client.py`（WebSocket + managed_agents_client.py CLI）
> 新客户端：`agentarts_http_client.call`

## 1. 当前运行时是 Managed Agent

运行时名称：`managed-weavetime-planner-v0`

AgentArts 有两套数据面，不能混用：

| 类型 | 方法/路径 | 请求体 | 响应 |
|---|---|---|---|
| Managed Agent | `POST /runtimes/{runtime_name}/invocations/v1/chat/completions` | `{"query":"..."}` | SSE：`chat.delta` / `chat.final` / `chat.error` |
| 高代码运行时 | `POST /runtimes/{runtime_name}/invocations` | `{"input":"..."}` | JSON `{"output":"..."}` 或 SSE |

当前运行时是 **Managed Agent**，所以必须走第一套：

```text
POST https://<gateway_domain>/runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions
```

`gateway_domain` 来自运行时详情页的“访问域名”。旧 WS 地址里的
`defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com`
就是当前环境的 defaultgw，HTTPS 数据面同样可用。

## 2. 环境变量

```text
AGENTARTS_HTTP_URL=https://<gateway_domain>/runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions
AGENTARTS_API_STYLE=managed_chat      # managed_chat | runtime
AGENTARTS_AUTH_MODE=iam               # api_key | iam | none
AGENTARTS_AK=...
AGENTARTS_SK=...
AGENTARTS_REGION=cn-southwest-2
AGENTARTS_SIGN_ALGORITHM=V11-HMAC-SHA256
AGENTARTS_BODY_MODE=query             # managed_chat 默认 query
AGENTARTS_HTTP_TIMEOUT=180
```

- `managed_chat` 会自动补 `/v1/chat/completions`，不会重复拼接；
- 请求体默认 `query`；高代码运行时用 `runtime` + `input`；
- `X-Invoke-Mode` 未确认前不发送；
- IAM 模式需要 `apig_sdk`（V11-HMAC-SHA256 + `X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD`）。

## 3. 响应解析

- Managed Agent SSE：
  - `chat.delta.content` 逐段拼接；
  - `chat.final.content` 兜底；
  - `chat.reasoning` / `tool_*` / `keepalive` 不进入最终回复；
  - `chat.error` 直接抛错，不伪造成功；
  - `chat.ask_user_question` 转成 `clarifying_questions`，不生成 proposal。
- 普通 JSON：`output` / `result` / `response` / 契约对象；
- 契约 JSON 可以是字符串、对象或代码块；
- 2xx 但没有契约 JSON → `validation_result.status=not_run`，不伪造计划；
- 401/403/5xx、空响应、坏 JSON → 抛错，桥返回 502。

## 4. 启动

```bash
cd bridge
set BRIDGE_CLIENT=agentarts_http_client:call
python server.py
```

健康检查：

```bash
curl http://127.0.0.1:8100/healthz
```

## 5. 一次真实短调用

```bash
cd bridge
python probe_runtime.py --env-file D:\huawei-ict\agentarts.local.env
```

脚本只发送“只回复 OK”，打印脱敏后的状态/响应摘要，不打印 AK/SK。

`probe_identity.py` 可只读查询当前 AK/SK 对应的工作负载身份，不修改任何资源：

```bash
python probe_identity.py --env-file D:\huawei-ict\agentarts.local.env
```

## 6. 后端切换

验证通过后：

```text
PLAN_UPSTREAM_MODE=proxy
PLAN_UPSTREAM_URL=http://127.0.0.1:8100/plan
```

`/api/chat` 在 proxy 模式下调用 AgentArts 生成 proposal，本地只负责会话、确认和写入；`/plan` 契约不变。

**验证通过前不切换线上 proxy。**
