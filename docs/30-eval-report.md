# 30 条场景评测报告

> 生成日期：2026-11-13　工具：`backend/tools/eval_report.py`
> 评测集：5 条基线 + 20 条边界 + 5 条用户场景 = **30 条**

## 汇总指标

| 指标 | 数值 | 说明 |
|---|---|---|
| 断言通过率 | 30/30（100%） | 有明确期望的场景 |
| 可行场景成功率 | 12/12（100%） | 应排出计划的场景 |
| 不可行场景正确说明率 | 11/11（100%） | 应报告「排不下」的场景 |
| 截止达成率 | 17/17（100%） | 有截止时间的任务在截止前完成 |
| 日过载率 | 0/22（0%） | 当日任务时长超上限的天数 |
| 未排任务总数 | 13 | 全部场景累计 |
| 平均规划耗时 | 1.2 ms | 本地排程（不含模型） |

## 逐条结果

| # | 场景 | 分类 | 状态 | 块数 | 未排 | 耗时(ms) | 断言 |
|---|---|---|---|---|---|---|---|
| 1 | case_a | 基线场景 | pass | 13 | 0 | 3.4 | PASS |
| 2 | case_b | 基线场景 | pass | 13 | 0 | 1.7 | PASS |
| 3 | case_c | 基线场景 | fail | 10 | 1 | 4.8 | PASS |
| 4 | case_d | 基线场景 | pass | 4 | 0 | 0.3 | PASS |
| 5 | case_e | 基线场景 | fail | 1 | 2 | 0.2 | PASS |
| 6 | b01_event_conflict | 时间重叠 | fail | 0 | 1 | 0.2 | PASS |
| 7 | b02_time_shortage | 时间不足 | fail | 0 | 1 | 0.2 | PASS |
| 8 | b03_dependency_blocked | 依赖 | fail | 0 | 2 | 0.2 | PASS |
| 9 | b04_no_free_time | 无空档 | fail | 0 | 1 | 0.2 | PASS |
| 10 | b05_deadline_clash | 截止冲突 | fail | 6 | 1 | 1.3 | PASS |
| 11 | b06_daily_limit | 每日上限 | pass | 7 | 0 | 0.6 | PASS |
| 12 | b07_unsplittable | 不可拆分 | fail | 0 | 1 | 3.7 | PASS |
| 13 | b08_locked_task | 锁定任务 | pass | 1 | 0 | 0.2 | PASS |
| 14 | b09_soft_drop | 软约束 | fail | 1 | 1 | 0.2 | PASS |
| 15 | b10_sleep_protection | 睡眠保护 | pass | 16 | 0 | 3.5 | PASS |
| 16 | b11_min_chunk | 最小块 | pass | 1 | 0 | 0.2 | PASS |
| 17 | b12_empty_tasks | 空输入 | pass | 0 | 0 | 0.1 | PASS |
| 18 | b13_long_task_split | 任务拆分 | pass | 16 | 0 | 5.1 | PASS |
| 19 | b14_unknown_field | 非法字段 | - | 0 | 0 | 0.0 | PASS |
| 20 | b15_missing_estimate | 非法字段 | - | 0 | 0 | 0.0 | PASS |
| 21 | b16_bad_priority | 非法字段 | - | 0 | 0 | 0.0 | PASS |
| 22 | b17_duplicate_id | 非法字段 | - | 0 | 0 | 0.1 | PASS |
| 23 | b18_unknown_dependency | 非法字段 | - | 0 | 0 | 0.0 | PASS |
| 24 | b19_validate_overlap | 校验器 | - | 0 | 0 | 0.1 | PASS |
| 25 | b20_commit_guard | 计划提交 | - | 0 | 0 | 19.9 | PASS |
| 26 | u01_soft_drop_keep_hard | 软硬混合 | fail | 5 | 1 | 1.5 | PASS |
| 27 | u02_priority_preempt | 优先级 | fail | 3 | 1 | 0.4 | PASS |
| 28 | u03_deadline_beyond_horizon | 跨周截止 | pass | 2 | 0 | 0.2 | PASS |
| 29 | u04_event_squeeze | 临时占用 | pass | 3 | 0 | 0.3 | PASS |
| 30 | u05_daily_limit_exact | 上限边界 | pass | 4 | 0 | 0.3 | PASS |

## 说明

- 「可行场景成功率」只统计期望为 `pass` 的场景；不可行场景单独看「正确说明率」，避免用失败场景拉低指标。
- 截止达成率以计划块结束时间与任务截止时间比较；未排入的硬任务视为未达成。
- 耗时是本地排程耗时，不含 AgentArts / 模型延迟；真实链路延迟需在 ECS 上另测。
