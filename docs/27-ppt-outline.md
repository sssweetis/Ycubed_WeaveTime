# 比赛 PPT / 答辩材料大纲

> 用途：11/10 后组装材料，11/19 前定稿。
> 配色：白底 + 浅蓝 + 浅黄/浅绿，不使用深紫。

## 1. 封面

- WeaveTime（织时）
- 队名：Ycubed
- 学校：陕西师范大学
- 赛道：创新赛 Agent 赛道 / 赛题 2
- 指导教师：刘汉强老师
- 一句话：把课程、DDL、比赛和休息编织成可执行的一周计划。

## 2. 问题与用户

- 大学生面对的是课程、实验、比赛、社团和休息之间的冲突；
- 普通待办工具只记录任务，不检查“是否真的排得下”；
- 目标用户：大学生与课程项目小组。

画面建议：一个典型一周任务列表 + 冲突示意。

## 3. 产品方案

- 自然语言输入；
- 结构化任务抽取；
- 固定课程和 DDL 约束；
- 确定性排程与校验；
- 未排任务解释；
- 用户确认后写入计划。

## 4. 与普通日历/聊天助手的区别

- 会协商：信息不足时追问；
- 会守约束：硬约束由代码校验；
- 会承认排不下：`unscheduled` 非空时不硬塞；
- 会留下证据：reason、evidence、fingerprint、Trace。

## 5. 现场 Demo 路径

- 输入一个完整场景；
- 展示任务列表；
- 展示一周时间轴；
- 展示 validation 和未排项；
- 点击确认写入；
- 展示已提交计划。

画面建议：使用 `docs/25-demo-script-v2.md`，不要演示尚未验收的动态重规划。

## 6. 系统架构

- React 前端；
- Python 标准库后端；
- 契约适配层；
- 确定性排程/校验；
- AgentArts Managed Agents + GLM-5.3；
- 签名桥；
- `schedule_week` HTTP 工具。

画面建议：`docs/07-architecture-v1.svg` 或导出的 PNG。

## 7. AgentArts 编排证据

- 智能体 `weavetime-planner-v0`；
- Runtime v3；
- 主模型 GLM-5.3；
- 工具 `schedule_week`；
- 一次成功调用和 Trace；
- 未通过时明确展示错误，不伪造通过。

## 8. 确定性与可解释性

- 相同输入 fingerprint 一致；
- 5 个 golden 场景；
- 20 条边界场景；
- 134 个后端测试 + 10 个桥测试；
- reason / evidence / confidence 直接进入前端；
- 计划写回前先校验。

## 9. 安全与成本

- 前端不接触 AK/SK；
- AK/SK 只在可信桥或本机私有环境；
- 工具令牌保护 `/v1/*`；
- 开发期默认 local/Mock；
- 真实模型每天最多一次短调用；
- 不保存真实日历和无关个人信息。

## 10. 评测与用户反馈

- 20 条边界场景 + 5 个 golden；
- 重点展示“排不下”而不是只展示顺利场景；
- 收集同学试用反馈，记录 3 条最有价值的改进；
- 访问用户研究属于结果收尾，不阻塞当前主链路。

## 11. 下一步

- 11/11 第二次上传；
- 11/14 积分到账后部署 ECS；
- 注册 `schedule_week`，做一次真实 Trace；
- 11/20 形成最终候选版；
- 之后只修阻断级问题，不再扩大范围。

## 12. 结尾

> WeaveTime 不是生成更多待办，而是把真实约束、执行结果和变化重新编排成一份用户可以相信的计划。

## 13. 证据索引

| 证据 | 文件/位置 | 状态 |
|---|---|---|
| AgentArts 配置 | `docs/evidence/agentarts/20261103-a01-runtime-edit.png` | 已有 |
| GLM 冒烟 | `docs/evidence/agentarts/20261103-a05-glm-json.png` | 已有 |
| 本地 E2E | `docs/19-local-e2e-report.md` | 已有 |
| 20 条边界 | `docs/22-boundary-scenarios.md` | 已有 |
| 验证报告 | `docs/23-verification-report-1104.md` | 已有 |
| 前端构建 | 任俊瑶 Node 22+ 构建截图 | 需归档到 `docs/evidence/demo/` |
| ECS `/healthz` | ECS 公网地址 | 待部署 |
| 工具 Trace | AgentArts 观测 | 待注册/真实调用 |
| 最终上传记录 | 官方附件页截图 | 11/11 保存 |
