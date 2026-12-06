# AgentArts 运行时真实接入诊断（2026-12-04）

> 分支：`feat/agentarts-http-bridge`
> 运行时：`managed-weavetime-planner-v0`（JiuwenClaw / OfficeClaw 镜像）
> 状态：**鉴权与运行时调用已打通；排程 Skill 调用仍需继续定位。**

## 1. 结论

当前运行时不是高代码 HTTP Runtime，而是 **JiuwenClaw/OfficeClaw WebSocket 服务**。

正确调用路径：

```text
WS  wss://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com
    /runtimes/managed-weavetime-planner-v0/ws

协议：E2A chat.send
文本：chat.delta 增量
```

HTTP `/invocations` 虽然存在，但镜像没有注册 entrypoint：

```text
GET  /invocations/ping  -> 200 {"status":"Healthy"}
POST /invocations       -> 404 {"error":"No entrypoint defined"}
POST /invocations/v1/chat/completions -> 404 Not Found
```

## 2. 关键坑一：签名 Header 必须最小集

IAM V11 签名时，握手只发送：

```text
x-hw-agentarts-session-id
X-Sdk-Date
Authorization
Host（WebSocket 客户端自动发送）
```

不要额外签名 `Accept`、`User-Agent`、`X-Request-Id`。

实测多加这些 Header 时：

```text
HTTP 401
x-policy-match-result: success
x-auth-result: failed
{"code":401,"data":null,"message":"Authentication failed!"}
```

去掉多余 Header 后，同一 AK/SK、同一 URL 立即通过鉴权并到达运行时。

## 3. 关键坑二：运行时模型配置缺失

WS 连接成功、发送 `{"message":"只回复 OK"}` 时，运行时返回：

```json
{
  "status": "failed",
  "body": {
    "code": "E2A.AGENT_ERROR",
    "message": "model client config api_base is required but empty (model_name='your-model-name'). Set API_BASE in sync/reload env or process environment."
  }
}
```

运行时版本环境变量里只有 `API_KEY`、`MODEL_PROVIDER=OpenAI`，没有 `API_BASE` / `MODEL_NAME`。

但 E2A `chat.send` 支持按请求传入模型配置：

```json
{
  "method": "chat.send",
  "params": {
    "query": "只回复 OK",
    "model_client_config": {
      "client_provider": "OpenAI",
      "api_base": "https://api.modelarts-maas.com/openai/v1",
      "api_key": "<运行时环境变量 API_KEY>",
      "model_name": "GLM-5.3"
    },
    "model_config": {"reasoning": {"mode": "disabled"}}
  }
}
```

加上后，短调用成功返回：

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

`model_config.reasoning.mode=disabled` 很关键：不关闭时，排程请求会持续输出
`chat.reasoning`（实测 300 秒 5941 帧）而不进入最终文本。

## 4. 当前实现

### 4.1 `bridge/agentarts_ws_client.py`

- 最小 Header V11 签名 + WebSocket 握手；
- E2A `chat.send`；
- 模型 Key 优先取 `AGENTARTS_MODEL_API_KEY`，否则用 AK/SK 从运行时版本环境变量 `API_KEY` 读取；
- 解析 `chat.delta` / `chat.final`，忽略 `chat.reasoning` / `tool_*`；
- `chat.error` / `e2a.error` 抛错；
- `chat.ask_user_question` 转澄清；
- 返回契约 v1，`bridge=agentarts-ws`。

### 4.2 `bridge/server.py`

默认客户端已改为 `agentarts_ws_client:call`，`/plan` 契约不变。

HTTP 客户端 `agentarts_http_client.py` 仍保留，供高代码运行时或后续切换。

### 4.3 后端

`chat_flow.chat_turn` 的 proxy 模式不变：

- 桥 `/plan` → AgentArts；
- 返回的 `tasks/schedule_draft/validation_result` 建立 proposal；
- 确认时校验并写入；
- local 模式保持不变。

## 5. 真实调用结果

### 5.1 短调用：2026-12-06 已恢复并返回 OK

2026-12-06 16:xx 使用队长提供的 AK/SK 与 MaaS Key 复查：

```text
只回复 OK
→ assistant_message = OK
→ bridge=agentarts-ws，upstream_transport=websocket
```

说明 IAM 签名、WebSocket 鉴权、模型配置与 E2A 解析均有效。此前 2026-12-04 的 401 是 `maas-key` CSMS 凭据处于 FROZEN：

```text
GET /v1/{project_id}/secrets/{secret_name}
→ state = FROZEN

GET /v1/{project_id}/secrets/{secret_name}/versions/latest
→ 403 CSMS.0111 凭据处于冻结状态
```

2026-12-06 复查时该凭据已为 `ENABLED`，MaaS 直连 200。

### 5.2 排程请求：Agent 已运行，Skill 未找到

请求：

```text
周五前交实验报告，预计4小时
```

运行时 LTS 日志（2026-12-03 23:59:56）给出明确错误：

```text
[StatusPropagation] Tool error recorded: success=False
error='Skill not found: weavetime-schedule-v2'
[AfterToolCallPatch] result type=ToolOutput, is_error=True,
result_preview=success=False data=None error='Skill not found: weavetime-schedule-v2'
```

Agent 最终返回（节选）：

```json
{
  "assistant_message": "抱歉，本次排程未能完成：排程服务调用失败...",
  "tasks": [],
  "schedule_draft": [],
  "validation_result": {
    "status": "not_run",
    "reason": "排程服务本次调用未成功，未能生成排程结果",
    "errors": ["排程服务调用失败，无法生成「实验报告」的日程草稿"]
  }
}
```

说明：

- 模型、WebSocket、Agent 循环都正常；
- 已进入排程意图；
- 运行时沙箱里**没有 `weavetime-schedule-v2` 这个 Skill**；
- Agent 配置里仍然列着它：

```json
"skills": [
  {
    "skill_id": "d90a8ea0-ff43-4adc-a276-2987ad91ce4f",
    "skill_name": "weavetime-schedule-v2"
  }
]
```

这不是桥接代码能修的：需要在 AgentArts 控制台确认该 Skill 已发布/可用，
并重新绑定到当前运行时版本，让沙箱把 Skill 包挂载/下载进去。

2026-12-06 16:xx 用同一 AK/SK 复测：

```text
chat.tool_call=1, chat.tool_result=1, chat.tool_update=1
tool_name=skill_tool
success=False error='Skill not found: weavetime-schedule-v2'
```

控制面 `latest_version` 仍为 **v13**，版本列表只有 v1–v13，没有 v14；
因此队长同步的 “Latest -> v14 / Skill 已确认” 尚未在本运行时生效，需要先确认工作空间与版本绑定。

## 6. 测试

```text
bridge:  32 tests OK
backend: 292 tests OK
```

新增：

- `bridge/tests/test_agentarts_ws_client.py`：文本增量、reasoning 忽略、final 兜底、
  ask_user_question、E2A error、WS URL、模型配置、密钥不泄露；
- `bridge/tests/test_bridge_managed_integration.py`：`/plan` → HTTP 客户端 → 本地 SSE 桩；
- 原有 HTTP 客户端测试继续保留。

## 7. 运行

```bash
cd bridge
set BRIDGE_CLIENT=agentarts_ws_client:call
python server.py
```

短调用：

```bash
python -c "import sys;sys.path.insert(0,'bridge');from probe_runtime import load_env_file;load_env_file(r'D:\huawei-ict\agentarts.local.env');import agentarts_ws_client as c;print(c.call({'message':'只回复 OK'}))"
```

## 8. 仍阻塞

- `maas-key` 已恢复为 `ENABLED`，MaaS 直连 200；短调用已返回 `OK`。
- 运行时沙箱仍缺少 `weavetime-schedule-v2` Skill（`Skill not found`）；需要在 AgentArts 控制台重新发布/绑定到 Skill，并确认 v14 是否真正生效。
- 控制面 `latest_version` 仍为 v13，版本列表没有 v14；需要队长确认工作空间/区域并补 v14 与 Latest 截图。
- 网站 `1.95.90.149:80/8000` 从当前诊断机不可达，网站端到端仍需可达网络。
- 未切换线上 proxy，未删除任何现有 Agent/运行时/Skill/线上配置。
