<<<<<<< HEAD
# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```
=======
﻿# WeaveTime（织时）

> Ycubed 团队参加第十一届华为 ICT 大赛中国创新赛赛题2的作品仓库。

WeaveTime 是一款面向大学生与课程项目小组的日程规划 Agent。它把课程、DDL、比赛任务和个人约束编织成可执行的一周计划，并在计划被打断时进行最小改动的重规划。

## 解决的问题

大学生每天要同时处理课程、实验报告、竞赛项目、社团活动和考试安排。任务通常散落在聊天记录、日历和备忘录中，容易出现以下问题：

- 截止时间分散，容易漏项；
- 只知道要做什么，不知道每天具体做什么；
- 普通日历无法处理任务依赖、预计耗时和每日负荷；
- 临时开会或任务超时后，原计划难以继续执行；
- 大模型生成的计划可能存在时间冲突，且难以解释。

## 项目文档

- [参赛策略备忘：从 0 到国二](docs/00-strategy-and-award-path.md)
- [产品范围 v1.0](docs/01-product-scope.md)
- [华为云 / AgentArts / MaaS 开通与资源清单](docs/02-cloud-platform-checklist.md)
- [用户流程与典型日程场景](docs/03-user-flow-and-scenarios.md)
- [证据归档规范](docs/evidence/README.md)
- [工作日志](docs/logs/2026-10-28.md)
- [每日执行计划](docs/internal/daily-plan-Ycubed.docx)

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

## MVP 范围

完整范围见 [产品范围 v1.0](docs/01-product-scope.md)。

首版聚焦：

- 单用户、未来 7 天；
- 最多 20 个任务、10 个固定事件；
- 任务拆解、约束提取与主动追问；
- 时间冲突、依赖、截止风险和每日负荷校验；
- 可解释的一周计划与动态重规划；
- 知识库 / RAG 引用；
- 华为云 AgentArts 多 Agent 编排；
- 自定义 Skill 或 MCP 工具；
- 可交互 Demo、30 条测试场景和效果对比；
- 最终阶段进行同学试用与访谈，用于结果验证。

## 计划技术栈

| 层 | 技术 |
|---|---|
| Agent 平台 | 华为云 AgentArts |
| 模型服务 | 华为云 MaaS |
| 前端 | React / TypeScript |
| 工具与后端 | Python / FastAPI |
| 工具协议 | MCP / 自定义工具 |
| 数据 | 演示阶段使用 SQLite / 本地数据，后续按需迁移云服务 |

> 技术栈会根据 AgentArts 的实际能力和资源情况调整，最终以可运行、可复现为准。

## 仓库结构

```text
Ycubed/
├─ README.md
├─ LICENSE
├─ .env.example
├─ .gitignore
├─ docs/
│  ├─ 01-product-scope.md
│  └─ internal/
│     └─ daily-plan-Ycubed.docx
└─ private/             # 个人信息与报名材料，不进入 GitHub
```

## 团队与分工

| 成员 | 角色 | 主要职责 |
|---|---|---|
| 方可圆 | 队长 / 产品与 Agent 架构 | 产品范围、AgentArts 编排、系统集成、材料与答辩 |
| 李丹阳 | 算法与工具开发 | 约束模型、排程算法、MCP/工具、知识库与评测 |
| 任俊瑶 | 前端与用户体验 | 可视化 Demo、交互设计、用户测试、视频与展示 |
| 刘汉强老师 | 指导教师 | 报名信息中的指导教师 |

## 当前状态

- [x] 产品范围 v1.0
- [x] GitHub 私有仓库与首次提交
- [x] 团队信息、README、许可证与环境变量模板
- [ ] AgentArts 工作区与最小工作流
- [ ] 一周计划端到端闭环
- [ ] 动态重规划与评测
- [ ] 在线 Demo 与演示视频
- [ ] 初赛材料定稿

## 环境变量

复制 `.env.example` 为 `.env`，填入自己的配置：

```powershell
Copy-Item .env.example .env
```

真实密钥只保存在本地 `.env`，不得提交到 GitHub。AgentArts 和 MaaS 的实际变量名以官方 SDK / 控制台说明为准。

## 开发说明

项目处于初始化阶段。安装、运行、测试和部署命令会在首个可运行版本完成后补充。

## 比赛信息

- 赛事：第十一届华为 ICT 大赛中国创新赛
- 赛题：赛题2“基于华为云 AgentArts 智能体开发平台的 Agent 设计和应用”
- 团队：Ycubed
- 作品：织时 WeaveTime

## 数据与隐私

- 公开仓库只使用脱敏演示数据；
- 不提交个人日历、手机号、学号、团队合照或 API Key；
- 用户可清空演示数据；
- 涉及真实用户测试时，仅收集完成项目所必需的信息。

## 许可证

本项目采用 [MIT License](LICENSE)。
>>>>>>> 36b327f61ac9d1149dda2dd3d9b35c180f5fd97d
