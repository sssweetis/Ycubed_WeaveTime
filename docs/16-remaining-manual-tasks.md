# 李丹阳待办清单（截至 2026-11-03）

> 负责人：李丹阳
> 范围：**只列李丹阳负责或必须由李丹阳执行的事项**。队长（方可圆）与任俊瑶的任务不在本文，避免混在一起。
> 对照来源：《Ycubed 团队任务总表 1102》李丹阳列
> 当前代码状态：134 个测试全过；本地全链路 13/13 通过（`docs/19`）

---

## 0. 对照总表：已经完成的（不用再做）

| 总表日期 | 任务 | 状态 | 证据 |
|---|---|---|---|
| 11/2 | snake_case ↔ camelCase 适配层；复核 `/v1/schedule`、`/v1/validate`；提供环境变量需求 | ✅ | `backend/weavetime/adapter.py`；`docs/18` 环境变量矩阵；`tests/test_auth.py` 覆盖 401/200 |
| 11/3 | `POST /api/plan` 编排入口；跑适配层样例；保证测试通过 | ✅ | `docs/13`；134 个测试（总表写的 71 是旧数） |
| 11/4 | 复核部署环境变量；验证 fingerprint 一致；输出代理接口说明 | ✅ | `docs/17`（5×5 次、乱序、契约层全一致）；`docs/18` |
| 11/5 | 可部署后端；启动、健康检查、依赖说明 | ✅ | `deploy/`（systemd + env 模板 + 运维）；`backend/requirements.txt`（零依赖） |
| 11/6 | 本地完整适配链路；检查 `/healthz`、工具令牌、错误返回 | ✅ | `backend/tools/local_e2e.py`，13 项全过；`docs/19` |
| 11/10 | 日历读取 / 任务提交 MVP 接口 | ✅ 提前完成 | `docs/14`；21 个接口测试 |
| 11/4（临时任务） | 跑后端测试 + 本地跑 `/api/plan` 记录输出 | ✅ | 134 个测试；`docs/23` 第 1 节 |
| 11/4（临时任务） | proxy 桥 dry-run；401 / 400 / 超时 / 三态映射 | ✅ | `docs/23` 第 2 节；`docs/21` |
| 11/4（临时任务） | 令牌 401/200；同一请求 3 次 fingerprint 一致 | ✅ | `docs/23` 第 3 节 |
| 11/4（临时任务） | 15–20 条边界场景 | ✅ | `docs/22`，20/20 通过 |
| 11/4（临时任务） | `/api/plan/commit` 非法拒绝 + 幂等 | ✅ | `docs/23` 第 5 节 |
| 11/3（10/31 遗留） | 确认 MCP 托管 | ✅ 已确认 | **开发配置页面不支持导入 MCP**；MCP 在 AgentArts 平台侧。结论：用 HTTP 工具，不影响进度 |
| 11/8 | 核对 fingerprint / unscheduled / validation 映射；完成接口文档 | 🟡 映射与文档已完成，真实调用待桥 | `docs/19` 第 3 节；`docs/13`、`docs/14`、`docs/18` |

---

## 1. 现在就能做（不等 ECS）

- [x] **真实签名客户端适配器**：`bridge/agentarts_client.py` 已实现（子进程调用队长脚本，10 个测试通过，含密钥脱敏与超时）
- [ ] **拿到 `managed_agents_client.py`**：仓库/历史/本机都没有（`private/` 被 gitignore）。二选一：
  - 把文件放到 `private/tools/`（本地）或服务器同目录，设 `AGENTARTS_CLIENT_PATH` 指向它；
  - 或把文件内容（AK/SK 换成 `xxx`）发给李丹阳，改成直接 import。
- [ ] **配置真实调用参数**：`AGENTARTS_CLIENT_PATH`、`AGENTARTS_WS_URL`、`AGENTARTS_AK`、`AGENTARTS_SK`（只放环境变量），把 `BRIDGE_CLIENT` 设为 `agentarts_client:call`
- [ ] **跑一次真实调用**（等 ECS/桥就绪，见第 3 节）
- [x] **前端字段对照**：`docs/20-frontend-field-mapping.md`（可直接转给任俊瑶）
- [x] **11/9 异常测试清单**：`docs/21-exception-test-checklist.md`（19 项，含超时/502/字段缺失/令牌/unscheduled）
- [ ] **代码提交与推送**（本批改动尚未推送，等你说可以）

---

## 2. 11/7 ECS 到手后（当天完成）

前置：队长给 **公网 IP、SSH 账号、`WEAVETIME_TOOL_TOKEN`、桥地址**（AK/SK 不要）。

- [ ] 本机打包：`powershell -ExecutionPolicy Bypass -File deploy/package.ps1`
- [ ] 上传：`scp dist/weavetime-backend.tar.gz ubuntu@<IP>:/tmp/`
- [ ] 服务器解压：`sudo tar -xzf /tmp/weavetime-backend.tar.gz -C /opt/weavetime`
- [ ] 配 `/etc/weavetime/weavetime.env`（`WEAVETIME_HOST=0.0.0.0`、端口、令牌、存储路径；先 `PLAN_UPSTREAM_MODE=local`）
- [ ] 装服务：`sudo cp deploy/weavetime.service /etc/systemd/system/ && sudo systemctl enable --now weavetime`
- [ ] 检查安全组：22 仅本人 IP；8000 对所需来源放行（不要全开）
- [ ] 本机 `curl http://<IP>:8000/healthz` 返回 200
- [ ] 本地跑 `python backend/tools/check_remote.py --base http://<IP>:8000 --token <token>`，三项 PASS
- [ ] 把真实工具地址交给队长注册：`http://<IP>:8000/v1/schedule`（**不是 `/api/plan`**）

**完成标准**：自检三项 PASS，且队长拿到可用地址。

---

## 3. 11/8 真实链路（我负责的部分）

- [ ] 桥配 `BRIDGE_CLIENT=agentarts_client:call`，`GET /healthz` 显示 `client=agentarts_client:call`
- [ ] 后端切 `PLAN_UPSTREAM_MODE=proxy`，`/healthz` 显示 `mode=proxy`、`upstreamConfigured=true`
- [ ] `POST /api/plan` 返回 `mode=proxy`，`assistant_message` 来自模型（不是「[MOCK 桥]」）
- [ ] 核对 `unscheduled` 非空 → `status=fail` + `need_confirmation=true`
- [ ] 核对只有 `warnings` 时 → `status=pass`，warnings 正常展示
- [ ] `plan_fingerprint` 两次调用一致；若上游导致不一致，记录差异并说明
- [ ] 保存请求/响应样本（脱敏）与一次 Trace 截图
- [ ] 若接口有变化，更新 `docs/13` / `docs/18`

---

## 4. 后续按总表（李丹阳列）

| 日期 | 任务 | 状态 |
|---|---|---|
| 11/9 | 补工具异常、超时、字段错误测试；稳定代理 | 待做 |
| 11/11 | 接入 `/v1/validate` 重验流程 | 待做（接口已有，缺前端联动） |
| 11/12 | 接入知识库 / RAG 工具 | 待做（等队长定语料，见第 5 节） |
| 11/14 | 扩充测试样例与评测统计 | 待做（目标 20 条） |
| 11/15 | 30 条场景评测与稳定性报告 | 待做 |
| 11/16 | 导出测试报告、golden、代码说明 | 待做 |
| 11/18 | 检查 README、部署、复现步骤 | 待做 |
| 11/19 | 打包数据/知识库/测试集；开源安全检查 | 待做 |
| 11/20 | 再跑完整回归 + fingerprint 检查 | 待做 |
| 11/25 | 密钥、隐私、许可证、依赖扫描 | 待做 |

---

## 5. 我这边等别人提供的（不是我的任务）

| 需要什么 | 谁提供 | 卡住什么 |
|---|---|---|
| 华为云积分 → ECS 部署 | 队长（11/7） | 上传部署包、公网自检、真实工具地址 |
| 公网 IP + SSH 账号 | 队长 | 同上传部署 |
| `WEAVETIME_TOOL_TOKEN` | 队长生成 | 工具鉴权、自检 |
| 签名桥地址或 `agentarts_client.py` 的签名逻辑 | 队长 | 真实 AgentArts 调用（`proxy` 模式） |
| 知识库语料（11/12 前） | 队长确定 | RAG 工具接入 |
| AgentArts 后端地址与模型配置 | 队长 | 已配置 GLM-5.3，无需我操作 |

---

## 6. 已完成事项留档：MCP 结论（11/3）

- 问：AgentArts 的「开发配置」能否导入 MCP？
- 答：**不能**。「开发配置」页面不支持导入 MCP；MCP 功能位于华为云 AgentArts 智能体开发平台。
- 结论：工具走 **HTTP 自定义工具**（`/v1/schedule` + 令牌），不阻塞 11/8 进度；MCP 可作为后续加分项在平台侧再确认。

---

## 7. 11/8 验收勾选（仅李丹阳负责项）

- [ ] 桥 /healthz 显示真实 client
- [ ] 后端 proxy 模式生效
- [ ] `/api/plan` 返回模型文案
- [ ] unscheduled → fail + need_confirmation
- [ ] warnings-only → pass
- [ ] fingerprint 两次一致（或记录差异）
- [ ] 样本与 Trace 截图归档到 `docs/evidence/agentarts/`
