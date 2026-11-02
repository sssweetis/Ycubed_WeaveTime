# WeaveTime 架构图 v1

> 团队：Ycubed  
> 版本：v1.0  
> 日期：2026-10-31  
> 负责人：方可圆

## 1. 架构目标

本版本只描述 MVP 的系统边界：

- 用户在前端输入本周目标、固定安排和任务；
- 后端负责鉴权、缓存和 AgentArts 调用；
- AgentArts Managed Agents 负责理解、追问、规划和解释；
- 确定性工具负责排程校验；
- 知识库负责提供课程、校历和比赛材料依据；
- 所有真实密钥只保存在后端。

## 2. MVP 架构图

![WeaveTime 架构图 v1](07-architecture-v1.svg)

## 3. 组件说明

| 层 | 组件 | 当前状态 | 责任 |
|---|---|---|---|
| 用户层 | 大学生/项目小组 | 已验证场景 | 输入任务、约束和变更 |
| 前端 | React + TypeScript + Ant Design | Mock 已完成 | 对话、周计划、解释与校验展示 |
| 后端 | FastAPI 适配层 | 待开发 | 请求转发、缓存、会话、密钥管理 |
| Agent 平台 | AgentArts Managed Agents | 已真实调用 | Agent 编排、运行和观测 |
| 模型 | GLM-5.3 | 迁移中 | 理解、任务分解、计划和解释 |
| 工具 | validate_schedule | 待实现 | 冲突、依赖、负荷和截止校验 |
| 工具 | 日历适配器 | Mock | 读写固定安排和任务 |
| 知识 | 课程/校历/比赛规则 | 待接入 | RAG 检索与来源引用 |
| 数据 | JSON / SQLite | 待开发 | 演示数据、缓存和运行记录 |
| 观测 | AgentArts 日志/运行轨迹 | 可用 | 截图、调试和评测证据 |

## 4. 主流程

```text
用户输入
  ↓
前端校验必填项
  ↓
后端附加当前时间、时区、Mock 日历和用户约束
  ↓
AgentArts 理解 Agent
  ↓
信息不足 → 最多追问 3 个问题
  ↓
信息足够 → 任务分解 Agent
  ↓
生成 ScheduleBlock 草案
  ↓
调用 validate_schedule
  ↓
通过 → 返回计划并请求用户确认
失败 → 最多修正一次并复验
  ↓
用户确认 → 写入 Mock 日历/任务数据
  ↓
用户更新进度或发生中断 → 最小改动重规划
```

## 5. 当前已验证与待开发

### 已验证

- AgentArts Managed Agents 创建；
- openPangu-2.0-Pro 历史调用已完成；
- 2026-11-02 起主模型迁移为 GLM-5.3。
- IAM AK/SK + V11 签名；
- WebSocket 客户端调用；
- 缺少信息时主动追问；
- 结构化 JSON 返回；
- 没有校验工具时返回 `not_run`。

### 10 月 31 日待完成

- `validate_schedule` 第一版；
- 完整一周计划测试；
- 前端与服务端契约对齐；
- 架构评审和字段冻结。

### 后续

- 后端 FastAPI 适配；
- 知识库/RAG；
- 日历写入；
- 动态重规划；
- 30 条评测场景；
- 在线 Demo。

## 6. 数据边界

```text
Task
ScheduleBlock
ValidationResult
ClarifyingQuestion
CalendarEvent
UserConstraint
```

完整字段定义见 [数据契约 v1](05-data-contract.md) 和 `schemas/plan.schema.json`。

## 7. 安全边界

- React 前端不保存 AK/SK；
- AK/SK 只存在后端环境变量或本机 `private/`；
- 公开仓库不提交密钥、真实日历和手机号；
- 运行时 API Key/AK/SK 不打印到终端；
- GitHub 截图必须脱敏。

## 8. 成本边界

- 前端和校验器开发全部使用 Mock；
- 真实 AgentArts 每天最多一次短调用；
- 相同输入缓存；
- 校验失败最多重试一次；
- 关闭深度思考和无关日志；
- 演示只录一次真实成功流程。

## 9. 架构评审需要确认

- [ ] `Task`、`ScheduleBlock` 和 `ValidationResult` 字段是否冻结；
- [ ] `validate_schedule` 的输入输出；
- [ ] 前端是否直接连接后端 Mock API；
- [ ] 后端保存 AK/SK 的方式；
- [ ] AgentArts 主模型与备选模型；
- [ ] 是否允许在 11 月 15 日前新增字段；
- [ ] 动态重规划的变更集格式。
