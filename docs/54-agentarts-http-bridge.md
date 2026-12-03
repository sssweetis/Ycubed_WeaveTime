# AgentArts HTTP Runtime 桥接实现与诊断（2026-12-03）

> 分支：`feat/agentarts-http-bridge`
> 状态：**桥接代码与本地测试完成；真实调用已确认到“IAM 授权”这一层，线上仍 local。**

## 1. 结论先说

当前运行时 `managed-weavetime-planner-v0` 是 **Managed Agent**，不是高代码运行时。

正确数据面是：

```text
POST /runtimes/managed-weavetime-planner-v0/invocations/v1/chat/completions
Body: {"query":"..."}
Response: SSE（chat.delta / chat.final / chat.error）
```

不是：

```text
POST /runtimes/.../invocations      # 高代码运行时
Body: {"input":"hello"}
```

当前真实调用返回 401，原因不是 URL、不是请求体、不是签名算法，而是：

**IAM 用户 `li-danyang` 没有被分配到 AgentArts 工作空间 / 缺少 AgentArts 权限。**

## 2. 直接证据

### 2.1 网关签名是有效的

同一个 V11 签名请求：

| 目标 | 结果 | 说明 |
|---|---|---|
| `managed-does-not-exist-zzz` 的 `/invocations/v1/chat/completions` | **404** `No matching policy found` | 签名已通过网关，失败在“找不到运行时策略” |
| `managed-weavetime-planner-v0` 的同一路径 | **401** `Authentication failed!` | 策略匹配成功，失败在运行时入站认证 |

如果签名错误，两个请求都应该在签名阶段失败；实际不存在的运行时返回 404，说明 V11 签名和 Header 格式正确。

### 2.2 运行时入站认证确实是 IAM

用 AK/SK 只读查询 AgentIdentity：

```text
GET https://agent-identity.cn-southwest-2.myhuaweicloud.com/v1/workload-identities
→ 200
```

返回：

```json
{
  "name": "agent-managed-weavetime-planner-v0",
  "urn": "agentIdentity:cn-southwest-2:01a18301aeb27e7fbe3e454b5fc69b6d:workloadIdentity:workloadIdentityDirectory/default/agent-managed-weavetime-planner-v0",
  "authorizer_type": "IAM",
  "api_key_secret": null
}
```

- `authorizer_type = IAM`，所以**不是 API Key 入站**；
- `api_key_secret = null`，工作负载身份没有入站 API Key；
- 只存在一个 `maas-key` API Key 提供者，是给模型出站用的，不是运行时入站。

另外尝试用工作负载访问令牌代替 AK/SK：

```text
POST https://agent-identity.cn-southwest-2.myhuaweicloud.com/v1/workload-access-token
→ 403 AgentIdentityDirectoryService.1003
{"error_msg":"workload identity is managed by a service and cannot retrieve an access token."}
```

说明这个工作负载身份由 AgentArts 服务托管，不能由用户侧换取访问令牌；只能走 IAM AK/SK。

### 2.3 AK/SK 与运行时在同一账号

IAM 只读查询：

```text
GET https://iam.cn-southwest-2.myhuaweicloud.com/v3.0/OS-CREDENTIAL/credentials
→ user_id = 01a1871eae0e7b2f9f1c3f573b1204b8
GET .../v3.0/OS-USER/users/{user_id}
→ name = li-danyang
→ domain_id = 01a18301aeb27e7fbe3e454b5fc69b6d
→ is_domain_owner = false
```

`domain_id` 与运行时工作负载身份 URN 中的账号 ID **完全一致**，排除“AK/SK 属于另一个账号”。

### 2.4 AgentArts 控制面明确说“未分配”

```text
GET https://agentarts.cn-southwest-2.myhuaweicloud.com/v1/core/runtimes
Authorization: SDK-HMAC-SHA256（控制面算法）
→ 403
{"error_code":"AgentArts.00000144","error_msg":"Current user is unassigned, access denied"}
```

注意：

- 控制面用 `SDK-HMAC-SHA256`；用 V11 会报 `APIGW.0301 Authorization format is incorrect`；
- 数据面（运行时）用 `V11-HMAC-SHA256` + `UNSIGNED-PAYLOAD`；
- 控制面能识别签名但返回“unassigned”，说明 IAM 身份有效，缺的是 AgentArts 工作空间/权限。

## 3. 因此需要主账号做两件事

当前 AK/SK 是 IAM 用户 `li-danyang`，不是账号根用户。请主账号（domain owner）完成：

1. **IAM 授权**：给 `li-danyang` 授予 `AgentArtsFullAccessPolicy`（或包含运行时调用权限的等价策略）。
2. **AgentArts 工作空间成员**：在 AgentArts 控制台把 `li-danyang` 加入运行时所在工作空间（URN 中是 `default`）。

或者，直接用**账号根用户的 AK/SK**（有全部权限）填入本地环境文件。

权限修好后，不需要改代码，直接重跑：

```powershell
cd D:\huawei-ict\Ycubed_WeaveTime
python bridge\probe_runtime.py --env-file D:\huawei-ict\agentarts.local.env
```

## 4. 新桥实现

新增 `bridge/agentarts_http_client.py`：

- 两种数据面：
  - `managed_chat`：`/invocations/v1/chat/completions` + `{"query":...}`；
  - `runtime`：`/invocations` + `{"input":...}`。
- 鉴权：
  - `api_key`：`Authorization: Bearer ...`
  - `iam`：V11-HMAC-SHA256 + `X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD`
  - `none`：仅测试
- 响应：
  - Managed Agent SSE：`chat.delta` 拼接、`chat.final` 兜底、`chat.error` 抛错、`chat.ask_user_question` 转澄清；
  - 普通 JSON：`output` / `result` / 契约对象；
  - 2xx 但无契约 → `not_run`，不伪造计划；
  - 401/5xx/空响应/坏 JSON → 抛错，桥返回 502。
- `/plan` 对外契约不变。

`chat_flow.chat_turn` 在 `PLAN_UPSTREAM_MODE=proxy` 时：

- 调用桥 `/plan` → AgentArts；
- 用返回的 `tasks/schedule_draft/validation_result` 建立 proposal；
- proposal 标记 `source=agentarts`；
- 确认时只校验并写入返回的计划，不再调用本地 Scheduler；
- local 模式保持不变。

## 5. 测试

```text
bridge:  23 tests OK
backend: 274 tests OK
```

新增/覆盖：

- 桥接端到端：`/plan` → `agentarts_http_client` → 本地 Managed Agent HTTP 桩，验证真实路径、`query` 请求体、SSE 契约解析；上游 401 → 桥 502。
- Managed Agent 路径、`query` 请求体；
- `chat.delta` 分片拼接成契约；
- `chat.error` 不得假成功；
- `chat.ask_user_question` 转澄清；
- 普通 JSON / 普通 SSE / 401 脱敏 / 缺 API Key / 坏 JSON；
- proxy `/api/chat` 成功确认写入；上游 500 回滚、任务数为 0。

## 6. 运行方式

见 `bridge/HTTP.md`。本地环境文件模板：

```text
D:\huawei-ict\agentarts.local.env.example
```

不要提交、不要发群、不要截图。

## 7. 仍阻塞

- IAM 用户 `li-danyang` 未分配 AgentArts 工作空间/权限，真实数据面 401；
- 网站 `1.95.90.149:80/8000` 从当前诊断环境不可达，网站端到端验证需要可达网络；
- 在这两项完成前，不切换线上 proxy，不标“AgentArts 与网站后端已联通”。
