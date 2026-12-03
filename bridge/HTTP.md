# 新 HTTP 桥接（AgentArts Runtime Invocation）

> 日期：2026-12-03
> 替换对象：旧 `agentarts_client.py`（WebSocket + managed_agents_client.py CLI）
> 新客户端：`agentarts_http_client.call`

## 1. 接口

```text
POST {AGENTARTS_HTTP_URL}
```

`AGENTARTS_HTTP_URL` 应填写运行时详情里的完整调用路径，例如：

```text
https://<访问域名>/runtimes/managed-weavetime-planner-v0/invocations
```

如果只配置 `AGENTARTS_RUNTIME_HOST`，客户端会拼：

```text
https://<host>/runtimes/<AGENTARTS_RUNTIME_NAME>/invocations
```

## 2. 环境变量

```text
AGENTARTS_HTTP_URL=...
AGENTARTS_AUTH_MODE=api_key        # api_key / iam / none
AGENTARTS_API_KEY=...              # api_key 模式
AGENTARTS_AK=...                   # iam 模式
AGENTARTS_SK=...
AGENTARTS_REGION=cn-southwest-2
AGENTARTS_BODY_MODE=input          # input / query / inputs_query / message / inputs_input
AGENTARTS_HTTP_TIMEOUT=60
AGENTARTS_INVOKE_MODE=             # 非必填；确认后再填 debug/published
AGENTARTS_SESSION_PREFIX=bridge
```

- 默认按当前 ExecuteRuntime 示例使用 `{"input": "..."}`；
- 如果实际运行时要求 `{"query":...}` 或 `{"inputs":{"query":...}}`，只改 `AGENTARTS_BODY_MODE`，不改代码；
- `X-Invoke-Mode` 未确认前不发送；确认需要时再设置；
- IAM 模式需要 `apig_sdk`（V11-HMAC-SHA256 + `X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD`）。

## 3. 响应解析

支持：

- 普通 JSON：`{"output":"..."}` / `{"result":...}` / 契约对象；
- SSE：`data: {...}` 多帧，拼接文本后取最后一个契约 JSON；
- 契约 JSON 可以是字符串、对象或代码块；
- HTTP 2xx 但没有契约 JSON → `validation_result.status=not_run`，不伪造计划；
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

应显示：

```json
{"status":"ok","client":"agentarts_http_client:call"}
```

## 5. 一次真实短调用（先别切 proxy）

```bash
cd bridge
python probe_runtime.py
```

脚本只发送“只回复 OK”，打印脱敏后的状态/响应摘要；不会打印 API Key/AK/SK。
通过后再启动桥。

## 6. 后端切换

验证通过后：

```bash
PLAN_UPSTREAM_MODE=proxy
PLAN_UPSTREAM_URL=http://127.0.0.1:8100/plan
```

`/api/chat` 在 proxy 模式下会调用 AgentArts 生成 proposal，本地只负责会话、确认和写入；`/plan` 契约不变。
