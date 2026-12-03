# AgentArts 签名桥（旧 WebSocket，仅回滚用）

> **2026-12-03 更新：本文件描述的是旧 WebSocket 桥，仅保留用于回滚。**
> 正式接入请使用 `bridge/HTTP.md` 和 `agentarts_http_client.py`（HTTPS Runtime Invocation）。

> 负责人：李丹阳　日期：2026-11-03
> 作用：把 AgentArts 运行时的 **WebSocket + IAM 签名**封装成普通 HTTP，供后端 `/api/plan` 的 proxy 模式调用。
> 现状：外壳与 mock 客户端已完成；真实客户端需接入队长已有的 `managed_agents_client.py`。

---

## 1. 为什么需要它

```
前端 → 后端 /api/plan ──proxy──▶ 桥（本目录）──签名──▶ AgentArts 运行时（WS + IAM）
```

- 后端**不持有 AK/SK**（评审要求、仓库安全要求）；
- 桥只做三件事：接 HTTP、调签名客户端、把结果整理成契约 v1；
- 桥挂了，`/api/plan` 返回 503；桥返回不对，返回 502。两者可区分。

---

## 2. 本地跑通（mock 模式，不花 token）

```bash
# 终端 A：启动桥
cd bridge
python server.py                 # 默认 127.0.0.1:8100

# 终端 B：启动后端并切 proxy
cd backend
$env:PLAN_UPSTREAM_MODE="proxy"
$env:PLAN_UPSTREAM_URL="http://127.0.0.1:8100/plan"
python -m weavetime.service

# 终端 C：验证
curl -s http://127.0.0.1:8000/healthz          # planApi.mode 应为 proxy
curl -s -X POST http://127.0.0.1:8000/api/plan -H "Content-Type: application/json" ^
  -d "{\"week_start\":\"2026-11-02\",\"tasks\":[{\"task_id\":\"T1\",\"title\":\"实验报告\",\"estimated_minutes\":120,\"priority\":\"high\"}]}"
```

mock 桥返回的 `validation_result.status` 固定为 `not_run`，并在 `bridge` 字段标注 `mock`——**不会假装校验通过**。

---

## 3. 真实客户端：已实现（子进程调用队长脚本）

`agentarts_client.py` 已写好：**不复制签名逻辑**，而是按 `docs/08` 记录的接口调用队长脚本：

```bash
python managed_agents_client.py \
  --url "ws://<runtime>/ws" \
  --auth-type iam \
  --ak <AK> --sk <SK> \
  --session-id <sid> \
  --message "<指令 + 契约 JSON>"
```

它做的事：

1. 把契约 v1 的 `payload` 加上一句"只输出契约 JSON"的指令；
2. 用 `subprocess` 调客户端，捕获 stdout/stderr，超时默认 60 秒；
3. 从输出里找**最后一个满足契约字段的 JSON**（兼容 ```json 代码块）；
4. 找不到 JSON 时，取最后一行 `回复:` 作为 `assistant_message`，并把
   `validation_result.status` 标记为 `not_run`、`schedule_draft` 置空——**不编造计划**；
5. 出错时抛出异常（桥返回 502），错误信息里的 AK/SK 会被替换成 `***`。

启动：

```bash
set BRIDGE_CLIENT=agentarts_client:call
python server.py
```

需要的环境变量见第 4 节。session id 由 `周次 + payload 哈希` 生成，同一请求落在同一会话，避免上下文串味。

> 如果客户端参数与上面不一致（例如没有 `--auth-type`），把 `python managed_agents_client.py --help` 的输出发我，我改适配器；**不需要把 AK/SK 发出来**。

---

## 4. 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `BRIDGE_HOST` | `127.0.0.1` | 建议只监听本机，由 Nginx 或后端访问 |
| `BRIDGE_PORT` | `8100` | |
| `BRIDGE_CLIENT` | `mock_client:call` | 真实调用设 `agentarts_client:call` |
| `BRIDGE_ACCESS_LOG` | 未设置 | 设 `1` 打印访问日志 |
| `AGENTARTS_CLIENT_PATH` | 空（必填） | `managed_agents_client.py` 的绝对路径 |
| `AGENTARTS_WS_URL` | 空（必填） | 运行时 WebSocket 地址 |
| `AGENTARTS_AK` / `AGENTARTS_SK` | 空（必填） | IAM 凭据；也兼容 `HW_AK` / `HW_SK` |
| `AGENTARTS_SESSION_PREFIX` | `bridge` | 会话前缀 |
| `AGENTARTS_TIMEOUT` | `60` | 秒 |
| `AGENTARTS_PYTHON` | 当前解释器 | 跑客户端用的 Python |

测试（不联网、不花钱）：

```bash
cd bridge
python -m unittest discover -s tests -t .
# 10 个用例：契约解析、代码块、纯文本兜底、非零退出、密钥脱敏、必填项校验
```

---

## 5. 安全

- 桥**不要直接暴露公网**；只允许后端所在主机访问（安全组/本机回环）；
- 桥不需要自己的令牌：调用方是后端，后端已有 `WEAVETIME_TOOL_TOKEN` 保护 `/v1/*`；
- 日志里不要打印 AK/SK、完整 Authorization。

---

## 6. 验收标准（11/8 用）

1. `GET http://<bridge>/healthz` 返回 `client=agentarts_client:call`；
2. 后端 `/healthz` 显示 `mode=proxy`、`upstreamConfigured=true`；
3. 一次真实 `/api/plan` 返回 `mode=proxy`，且 `assistant_message` 来自模型（不是 mock 文案）；
4. AgentArts「观测」里能看到这次调用；
5. 保存截图与请求/响应样本（不含密钥）。
