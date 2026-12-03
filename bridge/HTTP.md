# AgentArts Runtime 数据面桥接（WebSocket E2A）

> 日期：2026-12-03
> 当前运行时：`managed-weavetime-planner-v0`（JiuwenClaw / OfficeClaw 镜像）
> 客户端：`agentarts_ws_client.call`

## 1. 为什么不是 HTTP `/invocations`

实测当前镜像：

```text
GET  /runtimes/managed-weavetime-planner-v0/invocations/ping
→ 200 {"status":"Healthy",...}

POST /runtimes/managed-weavetime-planner-v0/invocations
→ 404 {"error":"No entrypoint defined"}

POST /runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions
→ 404 Not Found
```

`/invocations` 路由存在，但镜像没有注册 entrypoint；Managed Agent 的
`/invocations/v1/chat/completions` 也没有实现。

真正可用的是：

```text
WS wss://<gateway_domain>/runtimes/managed-weavetime-planner-v0/ws
```

协议为 E2A `chat.send`，文本在 `chat.delta` 增量中返回。

## 2. 鉴权：Header 必须最小集

IAM V11 签名时，握手只发送：

```text
x-hw-agentarts-session-id: <session>
X-Sdk-Date: <SDK 自动>
Authorization: V11-HMAC-SHA256 Credential=..., SignedHeaders=..., Signature=...
Host: <由 WebSocket 客户端自动发送>
```

**不要**额外签名 `Accept`、`User-Agent`、`X-Request-Id`。
实测多加这些 Header 会让网关返回：

```text
HTTP 401
x-policy-match-result: success
x-auth-result: failed
{"code":401,"data":null,"message":"Authentication failed!"}
```

去掉多余 Header 后，网关鉴权通过，请求到达运行时。

## 3. 请求体（E2A chat.send）

```json
{
  "request_id": "<uuid>",
  "channel_id": "web",
  "session_id": "<session>",
  "method": "chat.send",
  "is_stream": true,
  "params": {
    "query": "用户请求...",
    "model_client_config": {
      "client_provider": "OpenAI",
      "api_base": "https://api.modelarts-maas.com/openai/v1",
      "api_key": "<模型 API Key>",
      "model_name": "GLM-5.3"
    }
  }
}
```

运行时版本环境变量里没有 `API_BASE` / `MODEL_NAME`，但 `chat.send` 的
`params.model_client_config` 可以按请求传入，实测可以正常调用模型。

模型 Key 获取顺序：

1. `AGENTARTS_MODEL_API_KEY`（本地环境变量）；
2. 否则用 AK/SK 调 AgentArts 控制面读取运行时版本环境变量 `API_KEY`
   （该值只放内存，不写日志）。

## 4. 环境变量

```text
AGENTARTS_WS_URL=wss://<gateway_domain>/runtimes/managed-weavetime-planner-v0/ws
AGENTARTS_WS_TIMEOUT=300

AGENTARTS_AK=...
AGENTARTS_SK=...
AGENTARTS_REGION=cn-southwest-2

AGENTARTS_MODEL_API_KEY=              # 可空；空则从运行时 API_KEY 读取
AGENTARTS_MODEL_BASE_URL=https://api.modelarts-maas.com/openai/v1
AGENTARTS_MODEL_NAME=GLM-5.3
AGENTARTS_MODEL_REASONING=disabled    # 可选；降低长推理
AGENTARTS_MODEL_CONFIG_JSON=          # 可选；合并到 params.model_config
```

HTTP 客户端 `agentarts_http_client.py` 仍保留，供高代码运行时或后续切换使用。

## 5. 响应解析

WS 事件：

- `chat.delta`：最终文本增量，按顺序拼接；
- `chat.final`：兜底文本；
- `chat.reasoning`：模型思考，忽略；
- `chat.tool_call` / `chat.tool_result`：工具调用，忽略文本；
- `chat.ask_user_question`：转 `clarifying_questions`；
- `chat.error` / `e2a.error`：抛错，不伪造成功；
- `e2a.complete`（`is_final=true`）：结束。

最终文本中提取契约 JSON；没有契约时返回 `validation_result.status=not_run`。

## 6. 启动

```bash
cd bridge
set BRIDGE_CLIENT=agentarts_ws_client:call
python server.py
```

健康检查：

```bash
curl http://127.0.0.1:8100/healthz
```

## 7. 一次真实短调用

```bash
cd bridge
python probe_runtime.py --env-file D:\huawei-ict\agentarts.local.env
```

当前 `probe_runtime.py` 仍走 HTTP 客户端；WebSocket 短调用使用：

```bash
python -c "import sys;sys.path.insert(0,'bridge');from probe_runtime import load_env_file;load_env_file(r'D:\huawei-ict\agentarts.local.env');import agentarts_ws_client as c;print(c.call({'message':'只回复 OK'}))"
```

成功时返回类似：

```json
{
  "assistant_message": "OK",
  "tasks": [],
  "schedule_draft": [],
  "validation_result": {"status": "not_run", "reason": "非排程请求，无需调用工具"},
  "need_confirmation": false,
  "bridge": "agentarts-ws"
}
```

## 8. 后端切换

验证通过后：

```text
PLAN_UPSTREAM_MODE=proxy
PLAN_UPSTREAM_URL=http://127.0.0.1:8100/plan
```

`/api/chat` 在 proxy 模式下调用 AgentArts 生成 proposal；本地只负责会话、确认和写入。
`/plan` 契约不变。

**验证通过前不切换线上 proxy。**
