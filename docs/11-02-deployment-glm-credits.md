# 11 月 2 日 AgentArts 直连部署、GLM 迁移与积分兑换

> 团队：Ycubed  
> 日期：2026-11-02  
> 已确定：不使用 cpolar；直接部署华为云稳定资源；主模型切换为 GLM-5.3；三人分别领取 350 积分。

## 1. 两项阻塞的最终方案

### 阻塞 1：公网方式

不再使用 cpolar。

1. 本地 Mock 和本地排程服务全部通过；
2. 11 月 4 日 17:00 前完成初赛材料上传；
3. 11 月 7 日 10:00 后领取和兑换积分；
4. 用积分在华为云西南-贵阳一创建稳定 ECS；
5. 部署后端服务，配置安全组、访问令牌和 systemd；
6. 使用固定公网 IP 或域名供 AgentArts 调用。

### 阻塞 2：AgentArts 地址与鉴权

```text
Runtime URL:
ws://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-weavetime-planner-v0/ws

Region:
cn-southwest-2

Authentication:
IAM AK/SK + V11-HMAC-SHA256
```

不使用 API Key 模式。真实 AK/SK 只写入本地 `.env` 或服务器环境变量，不发微信群、不截图、不提交 GitHub。

## 2. 直接部署架构

```text
React 前端
  ↓
后端 POST /api/plan
  ↓
AgentArts Managed Agents
  ↓
GLM-5.3
  ↓
schedule_week 工具
  ↓
华为云 ECS 上的 Python 排程服务
```

主 Agent 的输出继续使用 `docs/05-data-contract.md` 的 snake_case 对外契约。`backend/schemas/*` 只作为工具内部结构，由适配层转换。

## 3. ECS 部署规格

```text
区域：西南-贵阳一（cn-southwest-2）
系统：Ubuntu 22.04
规格：2 vCPU / 2–4 GB
系统盘：40 GB
公网：EIP，1–5 Mbps
安全组：22 仅本人 IP；8000 限制访问或通过 Nginx 转发
```

部署内容：

- `backend/weavetime` 服务；
- systemd 环境变量；
- `WEAVETIME_TOOL_TOKEN`；
- `WEAVETIME_HOST=0.0.0.0`；
- systemd 自动启动；
- `/healthz` 健康检查与日志轮转。

公网配置：

```text
WEAVETIME_PUBLIC_BASE_URL=http://<ECS公网IP>:8000
```

有域名和 HTTPS 后再替换为正式域名。

## 4. 工具安全

```text
X-WeaveTime-Token: <WEAVETIME_TOOL_TOKEN>
```

- `/v1/schedule`、`/v1/validate` 必须携带令牌；
- 无令牌或错误令牌返回 401；
- `/healthz`、`/v1/schema` 可公开检查；
- OpenAPI 已声明安全头；
- 已实测无令牌/错误令牌 401，正确令牌 200，71 个测试通过。

## 5. 环境变量

```dotenv
AGENTARTS_WS_URL=ws://defaultgw-gq2gknjsg5.cn-southwest-2.huaweicloud-agentarts.com/runtimes/managed-weavetime-planner-v0/ws
AGENTARTS_REGION=cn-southwest-2
AGENTARTS_AK=
AGENTARTS_SK=

WEAVETIME_PUBLIC_BASE_URL=http://<ECS公网IP>:8000
WEAVETIME_TOOL_TOKEN=

MAAS_BASE_URL=https://api.modelarts-maas.com/openai/v1
MAAS_MODEL=GLM-5.3
```

生成工具令牌：

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## 6. 主模型切换为 GLM-5.3

官方短信：

- openPangu-2.0-Flash/Pro 于 2026-11-06 00:00 停止销售；
- 2026-11-30 00:00 启动下线；
- 必须切换替代模型。

最终选择：

```text
主模型：GLM-5.3
运行平台：华为云 MaaS + AgentArts
开发期备选：DeepSeek-V4.1-Flash-1017
```

步骤：

1. 在 MaaS 模型广场确认 GLM-5.3 可用；
2. 更新 AgentArts 模型供应商和 Agent 模型；
3. 检查 Function Call、结构化输出和中文稳定性；
4. 关闭不需要的深度思考，限制输出长度；
5. 用一条短消息做一次冒烟测试；
6. 保存模型配置和成功输出截图；
7. 停止调用 openPangu；
8. 确认无误后停止或删除 `openPangu-2.0-Pro-Resident`；
9. 检查费用中心，防止常驻模型实例继续计费。

## 7. 350 积分领取

条件：

- 队伍报名并组队；
- 至少一名队员上传过一次有效初赛材料；
- 三人分别使用本人实名认证华为云账号领取。

时间：

- 11/4 17:00 前完成首次有效上传；
- 11/7 10:00 后检查白名单；
- 12/9 17:00 是最终资格数据导出时间。

每人 350 积分，合计 1050 积分。

初版材料包：

- 作品信息收集表；
- 项目介绍或设计文件；
- 架构图；
- AgentArts 配置截图；
- 前端页面截图；
- 71 个测试和 golden 样例摘要；
- 简短作品说明。

不要求完整作品，不需要 Demo 链接。

兑换：

1. 登录华为云开发者成长中心；
2. 授权 ICT 大赛报名账号；
3. 领取创新赛 350 积分；
4. 兑换云资源代金券；
5. 确认适用产品包含 MaaS、AgentArts、ECS/EIP 等；
6. 保存积分、兑换记录和有效期截图。

积分发到个人账号，不能默认转让。部署资源用哪个账号，就使用该账号的积分和代金券。

## 8. 给李丹阳的交接

```text
1. 公网方式：不再使用 cpolar，改为积分到账后直接部署华为云 ECS。
2. AgentArts：WS + IAM AK/SK，不使用 API Key。
3. 工具服务：已配置 X-WeaveTime-Token，401/200 已验证，71 个测试通过。
4. 对外契约：docs/05-data-contract.md。
5. backend/schemas 仅作为工具内部结构。
6. 请完成后端适配层和 /api/plan proxy；真实变量通过私聊/本地 .env 交接。
```

## 9. 给任俊瑶的交接

```text
1. 保持 Mock 为默认模式。
2. 真实模式只调用后端 /api/plan，不直接调用 /v1/schedule。
3. 展示 Agent 运行轨迹：理解→排程→校验→等待确认。
4. 展示 unscheduled 原因，不使用差值推算。
5. 状态只显示 not_run / pass / fail。
6. 前端不接触 AK/SK。
```

## 10. 今日验收

- [ ] 主模型配置为 GLM-5.3；
- [ ] openPangu 停止新增调用；
- [ ] 费用明细已检查；
- [ ] 初版材料包开始整理；
- [ ] 三人实名账号状态已确认；
- [ ] ECS 部署规格已确定；
- [ ] `X-WeaveTime-Token` 已生成；
- [ ] 71 个测试继续通过；
- [ ] 不与任何人共享 AK/SK；
- [ ] 11 月 4 日 17:00 前完成材料上传。
