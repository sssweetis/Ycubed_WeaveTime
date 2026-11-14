# AgentArts 工具绑定、错误状态与真实调用证据

> 负责人：李丹阳　日期：2026-11-13
> 目的：把“工具怎么绑、失败怎么表现、证据怎么留、部署怎么记”整理成可复现材料，评审或换人接手都能照着走。
> 当前状态：本地全部可复现；真实调用等 ECS 公网地址。

---

## 1. 工具绑定清单

| 工具名 | 路径 | 鉴权 | 用途 | 状态 |
|---|---|---|---|---|
| `schedule_week` | `POST /v1/schedule` | `X-WeaveTime-Token` 或 `Authorization: Bearer` | 排程 + 校验 | 本地已验证，待注册 |
| `knowledge_search` | `POST /v1/knowledge/search` | 同上 | 知识库检索与引用 | 本地已验证，待注册 |
| （内部）`validate_plan` | `POST /api/validate` | 无（前端） | 手改后重验 | 本地已验证 |

参数结构：

- `schedule_week`：`backend/schemas/request.schema.json`
- `knowledge_search`：`{query, top_k?}`（见 `docs/32`）
- 返回值：`schedule_week` → `{blocks, unscheduled, issues, summary}`；`knowledge_search` → `{found, results[]}`

绑定步骤：`docs/15`（排程）、`docs/32`（知识库）。

---

## 2. 错误状态约定（前端/Agent 按这个处理）

| HTTP | code | 触发 | 前端表现 | Agent 应对 |
|---|---|---|---|---|
| 400 | `CONTRACT_ERROR` | 字段缺失/类型错误/非法日期 | 指出字段，禁止提交 | 按 `details[].path` 修正，**只重试一次** |
| 400 | `SCHEMA_ERROR` | 工具层结构错误 | 同上 | 同上 |
| 401 | `UNAUTHORIZED` | `/v1/*` 令牌缺失或错误 | 不应出现（前端不调 `/v1`） | 检查工具令牌配置 |
| 413 | `ATTACHMENT_TOO_LARGE` | 附件 > 64 KB | 提示压缩/拆分 | — |
| 415 | `ATTACHMENT_UNSUPPORTED` | 附件类型不支持 | 按能力列表隐藏入口 | — |
| 422 | `PLAN_INVALID` | 提交的计划未过校验 | 标红冲突块，禁止写入 | 让用户修改，不要自动改时间 |
| 502 | `UPSTREAM_BAD_RESPONSE` | 上游 4xx/5xx、非 JSON、缺契约字段 | “上游异常，稍后再试” | 最多重试一次 |
| 503 | `UPSTREAM_UNAVAILABLE` | 未配地址 / 连不上 / 超时 | “服务暂不可用” | 不重试或只重试一次 |
| 500 | `INTERNAL_ERROR` | 兜底 | 通用错误 | 上报 |

**边界**：本服务自己的 401 只代表“工具令牌不对”；上游 401/403/429 一律转 502，避免误导。

---

## 3. 真实调用证据清单（11/12–11/13 验收用）

按顺序留证，缺一项就不算“真实链路”：

- [ ] `GET /healthz` 输出（含 `week`、`store`、`knowledge`、`toolTokenEnabled`、`planApi.mode`）
- [ ] `check_remote.py` 三项 PASS 截图
- [ ] AgentArts 工具配置页（名称、URL、参数、鉴权头）截图
- [ ] 一次 `schedule_week` 成功调用的原始请求/响应（脱敏）
- [ ] 「观测」里的工具节点 / Trace 截图
- [ ] 一次 `knowledge_search` 调用，返回带 `source + snippet_id`
- [ ] `unscheduled` 非空场景的响应样本（证明不是“假装成功”）
- [ ] 记录 latency 与 token 用量（单次短调用）

建议文件：

```
docs/evidence/agentarts/
├── 2026111x-a09-tool-config.png
├── 2026111x-a10-tool-call.png
├── 2026111x-a11-tool-trace.png
├── 2026111x-a12-knowledge-call.png
├── 2026111x-schedule-response.json      # 脱敏
└── 2026111x-health.json
```

---

## 4. 健康检查

```bash
curl -s http://<IP>:8000/healthz | python -m json.tool
```

关注字段：

| 字段 | 期望 |
|---|---|
| `week.today` | 真实日期（东八区） |
| `week.currentWeekStart` | 本周一 |
| `toolTokenEnabled` | `true`（公网必须） |
| `planApi.mode` | `local` 或 `proxy` |
| `planApi.upstreamConfigured` | proxy 模式下必须 `true` |
| `knowledge.sources` | 3 份材料 |
| `store.exists` | `true` |

---

## 5. 复现步骤（换人也能跑）

```bash
# 1) 本地起服务
cd backend
$env:WEAVETIME_TOOL_TOKEN="<token>"
python -m weavetime.service

# 2) 健康检查
curl -s http://127.0.0.1:8000/healthz

# 3) 工具调用（带令牌）
curl -s -X POST http://127.0.0.1:8000/v1/schedule ^
  -H "Content-Type: application/json" -H "X-WeaveTime-Token: <token>" ^
  -d "{\"constraints\":{\"horizonStart\":\"2026-11-09T00:00:00+08:00\"},\"tasks\":[{\"id\":\"T1\",\"title\":\"实验报告\",\"deadline\":\"2026-11-13T18:00:00+08:00\",\"estimateMinutes\":180,\"priority\":\"high\"}]}"

# 4) 知识库
curl -s -X POST http://127.0.0.1:8000/v1/knowledge/search ^
  -H "Content-Type: application/json" -H "X-WeaveTime-Token: <token>" ^
  -d "{\"query\":\"期中考试周\"}"

# 5) 回归
python -m unittest discover -s tests -t .
python tools/local_e2e.py
```

环境变量只列名字（值不入库）：`WEAVETIME_HOST/PORT/TOOL_TOKEN/STORE_PATH`、`PLAN_UPSTREAM_MODE/URL/AUTH/TIMEOUT`。

---

## 6. 部署记录模板（每次部署复制一份）

| 项 | 内容 |
|---|---|
| 部署时间 | 2026-11-__ __:__ |
| 操作人 | 李丹阳 / 方可圆 |
| commit | `________` |
| 环境 | 华为云 ECS / 西南-贵阳一 / Ubuntu 22.04 / 2C4G |
| 公网地址 | `http://____________:8000`（**不记录完整 IP 到公开仓库**） |
| 服务状态 | `systemctl is-active weavetime` → active |
| 健康检查 | `/healthz` 截图编号：____ |
| 自检结果 | `check_remote.py` → 3/3 PASS |
| 工具注册 | `schedule_week` / `knowledge_search` 已发布 |
| 真实调用 | 1 次，latency ____ ms，token ____ |
| 回滚点 | 上一个 commit：`________` |
| 备注 | |

---

## 7. 当前缺口（截至 11/13 晚）

| 项 | 状态 | 卡点 |
|---|---|---|
| ECS 公网地址 | ✅ `http://1.95.90.149:8000` | — |
| 线上版本 | ⚠️ 旧构建（无 week/knowledge/capabilities 字段） | 需重新部署最新 commit |
| 工具令牌 | ❌ 未生效（错误令牌也返回 200） | 服务器未配 `WEAVETIME_TOOL_TOKEN` |
| 真实 `proxy` 调用 | ❌ | 桥环境 + 公网 |
| 工具注册 | ❌ | 需先重新部署 + 配令牌 |
| Trace 截图 | ❌ | 真实调用 |
| 知识库正式语料 | ✅ | 三份全部核验（校历、课程规则、赛题2官方说明），审计退出码 0 |
| 本地全部证据 | ✅ | `docs/29`、`docs/30`、`docs/31` |

> 详细核查记录与上线步骤见 `docs/36-remote-deployment-and-registration.md`。
