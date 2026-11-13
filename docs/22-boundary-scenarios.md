# 边界场景验证（20 条）

> 生成日期：2026-11-13　工具：`backend/tools/boundary_report.py`
> 结果：**20/20 通过**

| # | 分类 | 场景 | 结果 | 关键结果 |
|---|---|---|---|---|
| 1 | 时间重叠 | 截止前唯一的空档被固定课程占住 | PASS | status=fail，blocks=0，未排=1（T1:NO_SLOT_BEFORE_DEADLINE） |
| 2 | 时间不足 | 截止前只有 1 小时，任务需要 3 小时 | PASS | status=fail，blocks=0，未排=1（T1:NO_SLOT_BEFORE_DEADLINE） |
| 3 | 依赖 | 前置任务排不下，后继任务不能硬排 | PASS | status=fail，blocks=0，未排=2（T1:NO_SLOT_BEFORE_DEADLINE, T2:DEPENDENCY_BLOCKED） |
| 4 | 无空档 | 整周 08:00–23:00 被固定安排占满 | PASS | status=fail，blocks=0，未排=1（T1:NO_FREE_TIME） |
| 5 | 截止冲突 | 三个 4 小时任务撞同一截止，容量不足 | PASS | status=fail，blocks=6，未排=1（T3:DAILY_LIMIT） |
| 6 | 每日上限 | 两个 4 小时任务不能压在同一天（上限 6 小时） | PASS | status=pass，blocks=7，未排=0 |
| 7 | 不可拆分 | 5 小时任务不可拆分，但每日上限只有 2 小时 | PASS | status=fail，blocks=0，未排=1（T1:NO_SLOT_BEFORE_DEADLINE） |
| 8 | 锁定任务 | 锁定任务必须原样保留 | PASS | status=pass，blocks=1，未排=0 |
| 9 | 软约束 | 软任务排不下时允许放弃，但必须提示确认 | PASS | status=fail，blocks=1，未排=1（T1:NO_SLOT_BEFORE_DEADLINE） |
| 10 | 睡眠保护 | 24 小时任务也不能排到 23:00–08:00 | PASS | status=pass，blocks=16，未排=0 |
| 11 | 最小块 | 20 分钟任务按最小块 15 分钟整块放入 | PASS | status=pass，blocks=1，未排=0 |
| 12 | 空输入 | 没有任何任务时返回空计划且不报错 | PASS | status=pass，blocks=0，未排=0 |
| 13 | 任务拆分 | 24 小时任务必须拆成多段 | PASS | status=pass，blocks=16，未排=0 |
| 14 | 非法字段 | 字段名拼错（estimateMintes）必须报错并指出字段 | PASS | CONTRACT_ERROR（$.tasks[0].estimateMintes） |
| 15 | 非法字段 | 缺 estimated_minutes 必须返回契约错误路径 | PASS | CONTRACT_ERROR（$.tasks[0].estimated_minutes） |
| 16 | 非法字段 | priority 只允许四档 | PASS | CONTRACT_ERROR（$.tasks[0].priority） |
| 17 | 非法字段 | task_id 重复必须拒绝 | PASS | SCHEMA_ERROR（$.id） |
| 18 | 非法字段 | 依赖不存在的任务必须拒绝 | PASS | SCHEMA_ERROR（$.tasks[T1].dependsOn） |
| 19 | 校验器 | 手工修改后出现重叠，校验必须拦下 | PASS | valid=False，errors=['OVERLAP'] |
| 20 | 计划提交 | 非法计划拒绝写入；重复提交同一计划幂等 | PASS | 非法提交=422，幂等=True，指纹=35870aa7e5dd2f5b |

说明：本表由脚本生成，数据源为 `backend/data/boundary_cases.json`；
同一份数据也由 `backend/tests/test_boundary_scenarios.py` 在单元测试中执行，防止回归。
