# 团队待手动完成清单（截至 2026-11-27）

> 团队：Ycubed
> 说明：本文件只保留团队级待手动事项，不再记录个人专属任务。
> 当前代码：后端 266 个测试 + 桥 10 个测试全部通过；本地 E2E 13/13；20 条边界场景 20/20；commit 以 `git log` 为准。

## 1. 已完成的工程节点

| 日期 | 任务 | 状态 | 证据 |
|---|---|---|---|
| 11/2 | snake_case ↔ camelCase 适配层；复核 `/v1/schedule`、`/v1/validate` | 完成 | `backend/weavetime/adapter.py`、`docs/18` |
| 11/3 | `/api/plan` 编排入口和本地代理模式 | 完成 | `docs/13`、266 个测试 |
| 11/4 | fingerprint、部署环境变量和代理接口说明 | 完成 | `docs/17`、`docs/18`、`docs/logs/2026-11-04.md` |
| 11/4 | 20 条边界场景和回归测试 | 完成 | `docs/22-boundary-scenarios.md`、`docs/23-verification-report-1104.md` |
| 11/5 | 可部署后端、启动、健康检查和依赖说明 | 完成 | `deploy/`、`backend/requirements.txt` |
| 11/6 | 本地完整适配链路和错误返回 | 完成 | `backend/tools/local_e2e.py`，13/13 |
| 11/10 | 日历读取、任务状态和计划提交 | 提前完成 | `docs/14` |
| 11/17 | SessionStore、四种对话返回、proposal 版本/确认、错误码 | 完成 | `docs/34`、`docs/logs/2026-11-17-backend.md` |
| 11/18 | 队长 7 条验收 smoke test | 完成 | `backend/tools/smoke_chat.py`（24/24）、`docs/33` 第 7 节 |
| 11/18 | 新建对话保任务、重新生成、任务接口、解释、附件 | 完成 | `docs/40`–`docs/42`、`docs/logs/2026-11-18-backend.md` |
| 11/27 | 删除安全、会话消息、多任务/UPDATE_TASK、文档候选 | 完成（规则版） | `docs/44`、`docs/logs/2026-11-27-backend.md` |
| 11/3 | MCP 托管能力确认 | 完成 | 平台开发配置不支持导入 MCP；采用 HTTP 工具 |
| 11/4 | 本地 Git 提交和推送 | 完成 | `5b6271e` |
| 11/4 | Agent Trace 前端源码和依赖清理 | 完成 | `src/components/AgentTrace.tsx`、`package-lock.json` |
| 11/4 | Node 22+ 生产构建验证 | 任俊瑶环境完成 | `npm.cmd run build` 退出码 0 |

## 2. 现在可以继续做，不等 ECS

- [x] `bridge/agentarts_client.py` 真实签名客户端适配器；
- [x] `private/tools/managed_agents_client.py` 本机脚本已准备好（不入库）；
- [x] 本地 `.env` 已配置 AgentArts AK/SK、WS URL 和工具令牌；
- [x] 前端字段对照 `docs/20`；
- [x] 边界异常清单 `docs/21`；
- [x] 20 条用户场景报告 `docs/22`；
- [x] 2026-11-04 验证报告 `docs/23`；
- [x] 提交材料 v2 清单 `docs/24-submission-v2-checklist.md`；
- [x] 演示脚本 v2 `docs/25-demo-script-v2.md`；
- [x] AgentArts 系统提示词 v2 `docs/26-agent-system-prompt-v2.md`；
- [x] PPT / 答辩大纲 `docs/27-ppt-outline.md`；
- [x] 提交包安全审计脚本 `backend/tools/submission_audit.py`；
- [ ] 在本机 Node 22+ 环境重新执行安装和构建，消除本机 Node 20.18 与实际依赖不一致；
- [ ] 11/11 17:00 前第二次上传最新材料；
- [ ] 真实桥接只在 ECS/公网地址就绪后执行。

## 3. 11/11 第二次上传

必须在 **11/11 17:00 前**完成：

1. 拉取最新仓库并确认工作区干净；
2. 更新架构 v1.1、README、团队任务状态；
3. 打包 `赛题2-陕西师范大学-Ycubed-<队长姓名>-<手机号>.zip`（实际姓名、手机号按报名表填写，不写入仓库）；
4. 解压并检查 Word、团队合照、截图和文件名；
5. 上传后保存成功页面截图和上传时间。

详细清单见 `docs/24-submission-v2-checklist.md`。

## 4. 11/14 积分/ECS 到手后

前置：队长提供公网 IP、SSH 账号、`WEAVETIME_TOOL_TOKEN` 和桥地址。AK/SK 不发群。

- [ ] 本机打包：`powershell -ExecutionPolicy Bypass -File deploy/package.ps1`
- [ ] 上传：`scp dist/weavetime-backend.tar.gz ubuntu@<IP>:/tmp/`
- [ ] 服务器解压：`sudo tar -xzf /tmp/weavetime-backend.tar.gz -C /opt/weavetime`
- [ ] 配置 `/etc/weavetime/weavetime.env`，先使用 `PLAN_UPSTREAM_MODE=local`
- [ ] 安装 systemd，确认 `/healthz` 公网可用
- [ ] 运行 `python backend/tools/check_remote.py --base http://<IP>:8000 --token <token>`
- [ ] 在 AgentArts 注册 `schedule_week`，地址使用 `/v1/schedule`
- [ ] 真实桥接只做一次短调用并保存 Trace

## 5. 真实链路验收

- [ ] 桥 `/healthz` 显示 `client=agentarts_client:call`
- [ ] 后端 `/healthz` 显示 `mode=proxy`、`upstreamConfigured=true`
- [ ] `/api/plan` 返回 `mode=proxy`，文案来自模型而不是 `[MOCK 桥]`
- [ ] `unscheduled` 非空时 `status=fail` 且 `need_confirmation=true`
- [ ] warnings-only 时 `status=pass`，warnings 正常展示
- [ ] 两次相同请求 fingerprint 一致，或记录上游差异原因
- [ ] 保存脱敏请求/响应样本和 Trace 截图

## 6. 仍需等待

| 依赖 | 谁提供 | 阻塞 |
|---|---|---|
| 积分 → ECS/EIP | 队长/团队 | 公网服务和真实工具地址 |
| 公网 IP + SSH | 队长 | 上传与部署 |
| 工具令牌 | 队长 | `/v1/*` 鉴权 |
| AgentArts 桥环境 | 队长/丹阳 | 真实 proxy 链路 |
| 知识库语料 | 队长 | RAG 最小闭环 |

## 7. 证据归档

- 后端测试和本地 E2E：`docs/logs/2026-11-04.md`
- 20 条边界场景：`docs/22-boundary-scenarios.md`
- 2026-11-04 验证报告：`docs/23-verification-report-1104.md`
- 提交清单：`docs/24-submission-v2-checklist.md`
- 演示脚本：`docs/25-demo-script-v2.md`

---

## 8. 11/9 更新（李丹阳）

| 事项 | 状态 | 证据 |
|---|---|---|
| 代理错误映射修复（上游 401/403/429 → 502，不透传） | ✅ | `docs/18` 第 5 节；`test_upstream_auth_and_rate_limit_errors_are_not_passed_through` |
| 日志脱敏（AK/SK、工具令牌、上游鉴权头不回显） | ✅ | `docs/18` 第 5.1 节；3 个脱敏测试 |
| 最小知识库（校历/课程规则/比赛规则 3 份，可引用） | ✅ | `backend/knowledge/`、`knowledge.py`、`POST /v1/knowledge/search`、`docs/28` |
| 最终回归脚本与报告（含备份包） | ✅ | `backend/tools/final_regression.py`、`docs/29-final-regression.md`、`dist/regression-*.tar.gz` |
| 最后一次稳定性/边界/fingerprint 测试 | ✅ | 回归报告：148 + 10 + 13 + 20/20 + 三项一致 |
| 代码冻结记录（候选） | ✅ 已生成，11/15 重跑覆盖 | `docs/29` 第 “冻结记录（候选）” 节 |
| 上传服务、systemd、check_remote、注册 `schedule_week` | ⏳ 仍等 ECS | 见第 4、5 节 |

**新增待办（李丹阳）**

- [ ] 替换知识库语料为学校官方校历与课程大纲（当前为示例数据）；
- [ ] 11/11 把 `source/snippet_id` 写入 `schedule_draft[].evidence`（引用进计划块）；
- [ ] 11/12 知识库接入 AgentArts 工具链（`/v1/knowledge/search` 已在本地可用）；
- [ ] 11/14 用 20 条问题测命中率与拒答率，写入评测表。

---

## 9. 11/11 更新（李丹阳）

| 事项 | 状态 | 证据 |
|---|---|---|
| 30 条场景评测集（5 基线 + 20 边界 + 5 用户） | ✅ | `backend/data/user_cases.json`、`backend/tools/eval_report.py`、`docs/30-eval-report.md` |
| 评测统计（断言/可行/不可行/截止/过载/耗时） | ✅ | 30/30、12/12、11/11、17/17、0/22、1.2ms |
| 重验流程后端与测试 | ✅ | `POST /api/validate`、`tests/test_revalidate_flow.py`、`docs/31` |
| 知识库工具注册包 | ✅ | `docs/32-knowledge-tool-registration.md` |
| 语料替换模板 | ✅ | `docs/33-knowledge-corpus-template.md`、`backend/knowledge/README.md` |
| 后端测试 | ✅ 156 个 | 全过 |

**仍然等外部条件**

- ECS 公网地址与 SSH → 上传、systemd、`check_remote`、注册 `schedule_week` / `knowledge_search`；
- 官方语料 → 替换示例校历与课程规则；
- 前端联动 → 手改后调 `/api/validate`、引用面板展示 `source/snippet_id`。

---

## 10. 11/13 更新（李丹阳）

| 事项 | 状态 | 证据 |
|---|---|---|
| 周规则：默认真实本周、显式周归一 | ✅ | `week.py`、`docs/34` 第 1 节 |
| 任务状态四态（todo/doing/done/overdue） | ✅ | `docs/34` 第 2 节 |
| 任务编辑 / 删除 / 改截止 / 合并 | ✅ | 新接口见 `docs/34` 第 3 节 |
| 重新生成 / 重新排程 / 确认写入 | ✅ | `/api/plan/regenerate`、`/reschedule`、`/commit` |
| 对话先澄清、不提前建任务 | ✅ | `/api/chat`、`docs/34` 第 4 节 |
| 90 分钟上限 + 休息缓冲 | ✅ | 可拆分任务单块 ≤90，任意相邻块 ≥15 分钟 |
| 附件解析与能力声明 | ✅ | `/api/attachments/parse`、`/api/capabilities` |
| 坏请求不落库 | ✅ | 事务边界测试（`test_chat_attachment.py`、`test_task_lifecycle.py`） |
| AgentArts 绑定 / 错误 / 证据 / 健康检查 | ✅ | `docs/35`、`/healthz` 扩展 |
| 后端测试 | ✅ 194 个 | 全过 |

**新增待办（李丹阳 / 任俊瑶）**

- [ ] 前端按 `/api/capabilities` 显示或隐藏附件入口（不支持时标注“待接入”）；
- [ ] 任务编辑后根据 `plan_stale` 提示“计划已过期，请重新生成”；
- [ ] ECS 到位后按 `docs/35` 第 3 节留真实调用证据（6 项）。

---

## 11. 11/13 晚：ECS 核查结果（重要）

| 检查 | 结果 |
|---|---|
| `http://1.95.90.149:8000/healthz` | ✅ 200，`mode=local` |
| `/v1/schedule`、`/v1/validate`（带令牌） | ✅ 可用 |
| `/api/capabilities`、`/api/chat` | ❌ 404（线上是旧构建） |
| `POST /v1/knowledge/search` | ⚠️ 可调用，但知识库为空（旧构建/未部署语料） |
| 错误令牌调用 `/v1/schedule` | ⚠️ **200（令牌未生效）** |

**结论：注册可以保留，但短调用前必须先重新部署**，否则 Trace 证据对应的是未鉴权 + 旧行为的服务。

上线前两步（需 SSH）：

1. `git pull --ff-only` 到最新 commit；
2. 在 `/etc/weavetime/weavetime.env` 配置**现有** `WEAVETIME_TOOL_TOKEN`（队长决定不轮换），重启并确认无令牌/错误令牌都返回 401。

详细步骤、两个工具的注册参数、短调用输入见 `docs/36-remote-deployment-and-registration.md`。

**语料收口**：已强制“来源/更新时间/状态/核验人”字段，新增 `backend/tools/knowledge_audit.py`；**三份语料全部替换为官方材料并核验**（陕师大校历、学籍管理细则、赛题2官方截图），审计退出码 0。

**已备好、等服务器/材料就能跑**：

- `sudo bash deploy/redeploy.sh`：服务器上一键拉代码、保留现有令牌、重启、验“无令牌/错误令牌 401”；
- `python backend/tools/check_remote.py --base ...`：五项公网自检；
- `python backend/tools/capture_tool_call.py --base ...`：一次短调用取证（不写令牌）；
- `python backend/tools/import_corpus.py ...`：官方语料导入并强制来源字段。




