# WeaveTime（织时）

> Ycubed 团队参加第十一届华为 ICT 大赛中国创新赛赛题 2 的作品仓库。

WeaveTime 是一款面向大学生与课程项目小组的日程规划 Agent。它把课程、DDL、比赛任务和个人约束编织成可执行的一周计划，并在计划被打断时进行最小改动的重规划。

## 一句话价值

**把课程、DDL、会议、通知和个人目标编织成一份可执行的计划；遇到变化时，不是推倒重来，而是在不破坏硬约束的前提下做最小调整。**

区别于普通日历 / 聊天助手的三点：

- **会协商**：发现信息不足时主动追问，而不是擅自假设；
- **会守约束**：区分硬约束（上课、考试、截止时间）和软偏好（运动、休息、专注时段），由代码校验；
- **会复盘**：记录任务完成情况，利用真实执行数据改进下一次排程。

## 解决的问题

大学生每天要同时处理课程、实验报告、竞赛项目、社团活动和考试安排。任务通常散落在聊天记录、日历和备忘录中，容易出现以下问题：

- 截止时间分散，容易漏项；
- 只知道要做什么，不知道每天具体做什么；
- 普通日历无法处理任务依赖、预计耗时和每日负荷；
- 临时开会或任务超时后，原计划难以继续执行；
- 大模型生成的计划可能存在时间冲突，且难以解释。

## 当前进度（2026-10-29）

- [x] 产品范围 v1.0、团队信息、README、许可证与环境变量模板
- [x] 用户流程 S0–S7 + 3 个典型日程场景
- [x] 前端项目骨架：首页、对话区、周计划区、解释区（线框 + Mock 数据）
- [x] 任务/约束 JSON 结构与 5 条测试样例
- [x] 确定性排程工具与校验器（204 个单元测试通过）
- [x] 排程工具本地 HTTP 服务与 OpenAPI 描述
- [x] AgentArts 工作区与单 Agent（`weavetime-planner-v0` + 运行时）
- [x] 平台编排能力确认（支持工作流 / 多智能体）
- [x] AgentArts 单 Agent、运行时与 IAM 调用
- [ ] 自定义工具接入与首个工作流（10/31–11/3）
- [ ] 一周计划端到端闭环
- [ ] 动态重规划与评测
- [ ] 在线 Demo 与演示视频
- [ ] 初赛材料定稿

## 产品目标

把零散任务转化为一份：

- **可执行**：任务拆解到具体的日期和时间段；
- **可校验**：不冲突、不超负荷、依赖顺序正确；
- **可解释**：每个安排都有原因和来源依据；
- **可调整**：发生中断时尽量少改原有安排；
- **可复盘**：根据完成情况改进下一次规划。

## 核心流程

```text
任务与固定安排
      │
      ▼
理解约束与主动追问
      │
      ▼
任务分解与一周排程
      │
      ▼
冲突、依赖与负荷校验
      │
      ▼
用户确认并写入计划
      │
      ▼
进度更新 / 突发变化
      │
      ▼
最小改动重规划与周末复盘
```

## 仓库结构

```text
Ycubed_WeaveTime/
├─ README.md
├─ LICENSE
├─ .env.example
├─ .gitignore
├─ index.html                 # Vite 入口
├─ src/
│  ├─ App.tsx                 # 首页 / 工作台路由与对话状态
│  ├─ App.css                 # 布局与组件样式
│  ├─ index.css               # 全局设计变量与基础样式
│  ├─ types.ts                # 前端领域类型（PlanBlock / ChatMessage 等）
│  ├─ data/mockData.ts        # 脱敏演示计划、对话与校验结果
│  └─ components/
│     ├─ AppHeader.tsx        # 顶部导航
│     ├─ LandingPage.tsx      # 首页
│     ├─ ChatPanel.tsx        # 对话协商区
│     ├─ WeekPlanBoard.tsx    # 周计划可视化区
│     └─ ExplanationPanel.tsx # 解释区（理由 / 依据 / 置信度 / 校验）
├─ backend/                   # 排程工具与校验器（Python，零第三方依赖）
│  ├─ weavetime/              # 数据结构 / 排程 / 校验 / HTTP 服务
│  ├─ data/cases.json         # 5 条脱敏测试样例
│  ├─ schemas/                # 请求 / 响应的 JSON Schema（给工具注册与前端用）
│  ├─ tests/                  # 204 个单元测试（含黄金快照）
│  └─ openapi.yaml            # 工具注册用的 OpenAPI 描述
├─ docs/
│  ├─ 00-07 系列设计与操作文档
│  ├─ evidence/               # 截图与评测证据（脱敏）
│  ├─ internal/
│  └─ logs/                   # 每日工作日志
└─ private/                   # 个人信息与报名材料，不进入 GitHub
```

## 前端开发

要求 Node.js 20+。

```bash
npm install
npm run dev      # 本地开发，默认 http://localhost:5173
npm run build    # 类型检查 + 生产构建
npm run lint     # ESLint
```

技术栈：React 19 + TypeScript + Vite + Ant Design。

当前前端是 **10/29 线框版本**：交互与数据均为 Mock，用于确认首页、对话区、周计划区和解释区的信息架构。真实 AgentArts / 排程接口在 10/31 之后接入。

## 产品文档

- [产品范围 v1.0](docs/01-product-scope.md)
- [华为云 / AgentArts / MaaS 开通与资源清单](docs/02-cloud-platform-checklist.md)
- [用户流程与典型日程场景](docs/03-user-flow-and-scenarios.md)
- [前端线框说明](docs/04-frontend-wireframe.md)
- [AgentArts 工作区开通与能力整理（手动操作手册）](docs/05-agentarts-workspace-checklist.md)
- [排程工具设计与 AgentArts 接入说明](docs/06-scheduler-tool-and-agentarts.md)
- [成本控制规则](docs/07-cost-control.md)
- [统一编排入口 /api/plan（契约 v1）](docs/13-plan-api.md)
- [日历读取与计划提交接口](docs/14-calendar-and-plan-api.md)
- [AgentArts 工具注册包](docs/15-agentarts-tool-registration.md)
- [李丹阳待办清单](docs/16-remaining-manual-tasks.md)
- [Fingerprint 一致性报告](docs/17-fingerprint-report.md)
- [代理接口说明与环境变量矩阵](docs/18-proxy-interface.md)
- [本地完整链路报告](docs/19-local-e2e-report.md)
- [前端字段对照](docs/20-frontend-field-mapping.md)
- [异常与边界测试清单](docs/21-exception-test-checklist.md)
- [边界场景验证（20 条）](docs/22-boundary-scenarios.md)
- [2026-11-04 验证报告](docs/23-verification-report-1104.md)
- [11/11 第二次上传材料包 v2 清单](docs/24-submission-v2-checklist.md)
- [WeaveTime 演示脚本 v2](docs/25-demo-script-v2.md)
- [AgentArts 系统提示词 v2](docs/26-agent-system-prompt-v2.md)
- [比赛 PPT / 答辩大纲](docs/27-ppt-outline.md)
- [最小知识库（RAG）说明](docs/28-knowledge-base.md)
- [最终回归报告](docs/29-final-regression.md)
- [30 条场景评测报告](docs/30-eval-report.md)
- [重验流程说明](docs/31-revalidate-flow.md)
- [知识库工具注册包](docs/32-knowledge-tool-registration.md)
- [知识库语料模板](docs/33-knowledge-corpus-template.md)
- [后端规则与接口（11/13）](docs/34-backend-rules-and-apis.md)
- [AgentArts 证据与部署记录](docs/35-agentarts-evidence.md)
- [ECS 核查与工具注册状态](docs/36-remote-deployment-and-registration.md)
- [一次短调用与 Trace 取证](docs/37-one-short-call-and-trace.md)
- [ECS 部署包](deploy/README.md)
- [AgentArts 签名桥](bridge/README.md)
- [AgentArts 控制台实测记录（10/29）](docs/evidence/agentarts/20261029-platform-notes.md)
- [后端运行说明](backend/README.md)
- [数据契约 v1](docs/05-data-contract.md)
- [架构图 v1.1](docs/07-architecture-v1.md)
- [10/31 完整演示脚本](docs/08-demo-script-1031.md)
- [11/02 直连部署、GLM 迁移与积分兑换](docs/11-02-deployment-glm-credits.md)
- [Ycubed 团队任务总表（11/02 更新）](docs/12-team-task-plan-1102.md)
- [Ycubed 团队任务总表 Word](docs/internal/Ycubed-team-plan-1102.docx)
- [初版演示脚本 v0](docs/10-demo-script-v0.md)
- [2026-10-31 架构评审](docs/reviews/2026-10-31-review.md)
- [证据归档规范](docs/evidence/README.md)
- [工作日志 10-28](docs/logs/2026-10-28.md)、[10-29 前端](docs/logs/2026-10-29.md)、[10-29 后端](docs/logs/2026-10-29-backend.md)、[10-30](docs/logs/2026-10-30.md)、[10-30 后端](docs/logs/2026-10-30-backend.md)、[11-02 前端](docs/logs/2026-11-02.md)、[11-02 后端](docs/logs/2026-11-02-backend.md)、[11-03 后端](docs/logs/2026-11-03-backend.md)、[11-04](docs/logs/2026-11-04.md)、[11-04 后端](docs/logs/2026-11-04-backend.md)、[11-09 后端](docs/logs/2026-11-09-backend.md)、[11-11 后端](docs/logs/2026-11-11-backend.md)、[11-13 后端](docs/logs/2026-11-13-backend.md)

## 团队与分工

| 成员 | 角色 | 主要职责 |
|---|---|---|
| 方可圆 | 队长 / 产品与 Agent 架构 | 产品范围、AgentArts 编排、系统集成、材料与答辩 |
| 李丹阳 | 算法与工具开发 | 约束模型、排程算法、MCP/工具、知识库与评测 |
| 任俊瑶 | 前端与用户体验 | 可视化 Demo、交互设计、用户测试、视频与展示 |
| 刘汉强老师 | 指导教师 | 指导学生完成选题、技术路线设计和答辩准备 |

## 环境变量

复制 `.env.example` 为 `.env`，填入自己的配置：

```powershell
Copy-Item .env.example .env
```

真实密钥只保存在本地 `.env`，不得提交到 GitHub。AgentArts 和 MaaS 的实际变量名以官方 SDK / 控制台说明为准。

## 本地运行（排程工具）

```bash
cd backend
python -m unittest discover -s tests -t .   # 204 个测试
python -m weavetime.cli data/cases.json     # 跑 5 条样例
python -m weavetime.service                 # 启动 HTTP 服务（127.0.0.1:8000）
```

只依赖 Python 3.10 标准库，无需安装第三方包。接口与设计见 [backend/README.md](backend/README.md) 与 [docs/06](docs/06-scheduler-tool-and-agentarts.md)。

## 开发说明

后端排程核心已可运行；AgentArts 编排与前端 Demo 开发中。

## 比赛信息

- 赛事：第十一届华为 ICT 大赛中国创新赛
- 赛题：赛题 2“基于华为云 AgentArts 智能体开发平台的 Agent 设计和应用”
- 团队：Ycubed
- 作品：织时 WeaveTime

## 数据安全

公开仓库仅使用脱敏演示数据，API Key 等敏感信息不得提交。
## 许可证

本项目采用 [MIT License](LICENSE)。
