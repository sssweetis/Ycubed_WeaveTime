"""确定性校验器：不依赖大模型，只做规则判断。

这一层是 WeaveTime 与"聊天框 + 日历"的核心区别：
模型负责理解与解释，代码负责保证约束不被突破。

所有检查都是纯函数：相同输入一定得到相同 issue 列表。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .models import Event, Issue, PlanBlock, ScheduleRequest, Task
from .timeutil import (
    DAY_MINUTES,
    at_minutes,
    day_str,
    duration_minutes,
    fmt_dt,
    fmt_hhmm,
    fmt_time,
    gap_minutes,
    merge_intervals,
    overlaps,
)

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def _sleep_intervals(constraints, day) -> list[tuple]:
    """某一天的睡眠区间（支持跨夜，如 23:30-07:30）。"""
    ss, se = constraints.sleep_start, constraints.sleep_end
    if ss < se:  # 同日午休类睡眠
        return [(at_minutes(day, ss), at_minutes(day, se))]
    return [
        (at_minutes(day, 0), at_minutes(day, se)),
        (at_minutes(day, ss), at_minutes(day, DAY_MINUTES)),
    ]


def _event_occurrences(events: list[Event], horizon_start, horizon_end) -> list[tuple]:
    spans: list[tuple] = []
    for event in events:
        spans.extend(event.occurrences(horizon_start, horizon_end))
    return merge_intervals(spans)


def validate(request: ScheduleRequest, blocks: list[PlanBlock], now: datetime | None = None) -> list[Issue]:
    constraints = request.constraints
    tasks = {t.id: t for t in request.tasks}
    issues: list[Issue] = []

    event_spans = _event_occurrences(request.events, constraints.horizon_start, constraints.horizon_end)

    # 0) 过去时间：只在调用方显式给出 now 时检查（历史快照/黄金测试不受影响）
    if now is not None:
        for block in blocks:
            if block.start < now:
                issues.append(
                    Issue(
                        code="PAST_TIME",
                        severity="error",
                        message=f"{block.task_title} 被安排在已经过去的 {fmt_dt(block.start)}",
                        task_ids=[block.task_id],
                        start=block.start,
                        end=block.end,
                    )
                )

    # 1) 与固定事件冲突
    for block in blocks:
        for start, end in event_spans:
            if overlaps((block.start, block.end), (start, end)):
                issues.append(
                    Issue(
                        code="EVENT_CONFLICT",
                        severity="error",
                        message=(
                            f"{block.task_title}（{fmt_dt(block.start)}–{fmt_time(block.end)}）"
                            f"与固定安排 {fmt_dt(start)}–{fmt_time(end)} 重叠"
                        ),
                        task_ids=[block.task_id],
                        start=start,
                        end=end,
                    )
                )

    # 2) 睡眠 / 工作时段 / 非工作日 / 偏好时段
    for block in blocks:
        day = block.start.date()
        for sleep_start, sleep_end in _sleep_intervals(constraints, day):
            if overlaps((block.start, block.end), (sleep_start, sleep_end)):
                issues.append(
                    Issue(
                        code="SLEEP_VIOLATION",
                        severity="error",
                        message=f"{block.task_title} 被安排在睡眠时段（{fmt_hhmm(constraints.sleep_start)}–{fmt_hhmm(constraints.sleep_end)}）",
                        task_ids=[block.task_id],
                        start=block.start,
                        end=block.end,
                    )
                )
        start_min = block.start.hour * 60 + block.start.minute
        end_min = block.end.hour * 60 + block.end.minute
        if start_min < constraints.work_window_start or end_min > constraints.work_window_end:
            issues.append(
                Issue(
                    code="WORKWINDOW_VIOLATION",
                    severity="error",
                    message=(
                        f"{block.task_title} 超出可工作时段 "
                        f"{fmt_hhmm(constraints.work_window_start)}–{fmt_hhmm(constraints.work_window_end)}"
                    ),
                    task_ids=[block.task_id],
                    start=block.start,
                    end=block.end,
                )
            )
        if block.start.isoweekday() in constraints.no_work_days:
            issues.append(
                Issue(
                    code="NO_WORKDAY_VIOLATION",
                    severity="error",
                    message=f"{block.task_title} 被安排在不排任务的星期{block.start.isoweekday()}",
                    task_ids=[block.task_id],
                    start=block.start,
                    end=block.end,
                )
            )
        if constraints.preferred_focus_windows:
            inside = any(
                w_start <= start_min and end_min <= w_end
                for w_start, w_end in constraints.preferred_focus_windows
            )
            if not inside:
                issues.append(
                    Issue(
                        code="PREF_WINDOW_VIOLATION",
                        severity="warning",
                        message=f"{block.task_title} 不在偏好专注时段内",
                        task_ids=[block.task_id],
                        start=block.start,
                        end=block.end,
                    )
                )

    # 3) 时间重叠
    ordered = sorted(blocks, key=lambda b: (b.start, b.end, b.task_id))
    for prev, nxt in zip(ordered, ordered[1:]):
        if overlaps((prev.start, prev.end), (nxt.start, nxt.end)):
            issues.append(
                Issue(
                    code="OVERLAP",
                    severity="error",
                    message=f"{prev.task_title} 与 {nxt.task_title} 时间重叠",
                    task_ids=sorted({prev.task_id, nxt.task_id}),
                    start=max(prev.start, nxt.start),
                    end=min(prev.end, nxt.end),
                )
            )

    # 4) 任务间隔不足（软约束）
    if constraints.buffer_minutes > 0:
        for prev, nxt in zip(ordered, ordered[1:]):
            if prev.task_id == nxt.task_id:
                continue
            gap = gap_minutes((prev.start, prev.end), (nxt.start, nxt.end))
            if 0 <= gap < constraints.buffer_minutes:
                issues.append(
                    Issue(
                        code="BUFFER_VIOLATION",
                        severity="warning",
                        message=f"{prev.task_title} 与 {nxt.task_title} 之间只隔 {gap} 分钟，少于 {constraints.buffer_minutes} 分钟休息",
                        task_ids=sorted({prev.task_id, nxt.task_id}),
                        start=prev.end,
                        end=nxt.start,
                    )
                )

    # 5) 依赖顺序
    blocks_by_task: dict[str, list[PlanBlock]] = {}
    for block in blocks:
        blocks_by_task.setdefault(block.task_id, []).append(block)
    for task in request.tasks:
        for dep in task.depends_on:
            dep_blocks = blocks_by_task.get(dep, [])
            own_blocks = blocks_by_task.get(task.id, [])
            if not dep_blocks or not own_blocks:
                continue
            dep_end = max(b.end for b in dep_blocks)
            own_start = min(b.start for b in own_blocks)
            if own_start < dep_end:
                issues.append(
                    Issue(
                        code="DEPENDENCY_ORDER",
                        severity="error",
                        message=f"{task.title} 开始于 {tasks[dep].title} 完成之前",
                        task_ids=[task.id, dep],
                        start=own_start,
                        end=dep_end,
                    )
                )

    # 6) 截止时间
    for task in request.tasks:
        own_blocks = blocks_by_task.get(task.id, [])
        if not own_blocks or task.deadline is None:
            continue
        last_end = max(b.end for b in own_blocks)
        if last_end > task.deadline:
            issues.append(
                Issue(
                    code="DEADLINE_MISS",
                    severity="error" if task.constraint_level == "hard" else "warning",
                    message=(
                        f"{task.title} 预计 {last_end.strftime('%m-%d %H:%M')} 完成，"
                        f"晚于截止 {task.deadline.strftime('%m-%d %H:%M')}"
                    ),
                    task_ids=[task.id],
                    start=last_end,
                    end=task.deadline,
                )
            )

    # 7) 每日负荷
    load: dict[str, int] = {}
    for block in blocks:
        load[day_str(block.start)] = load.get(day_str(block.start), 0) + block.chunk_minutes
    for day, minutes in sorted(load.items()):
        if minutes > constraints.daily_task_limit_minutes:
            issues.append(
                Issue(
                    code="DAILY_OVERLOAD",
                    severity="error",
                    message=(
                        f"{day} 任务总时长 {minutes} 分钟，超过每日上限 "
                        f"{constraints.daily_task_limit_minutes} 分钟"
                    ),
                    task_ids=sorted({b.task_id for b in blocks if day_str(b.start) == day}),
                    start=at_minutes(block_date(day), 0),
                    end=at_minutes(block_date(day), DAY_MINUTES),
                )
            )

    # 8) 单任务自身结构
    for task in request.tasks:
        own_blocks = sorted(blocks_by_task.get(task.id, []), key=lambda b: b.start)
        scheduled_minutes = sum(block.chunk_minutes for block in own_blocks)
        if own_blocks and scheduled_minutes > task.estimate_minutes:
            issues.append(
                Issue(
                    code="TOTAL_DURATION_MISMATCH",
                    severity="error",
                    message=(
                        f"{task.title} 已排 {scheduled_minutes} 分钟，"
                        f"超过预计 {task.estimate_minutes} 分钟"
                    ),
                    task_ids=[task.id],
                )
            )
        elif own_blocks and scheduled_minutes < task.estimate_minutes:
            issues.append(
                Issue(
                    code="TOTAL_DURATION_SHORT",
                    severity="warning",
                    message=(
                        f"{task.title} 只排了 {scheduled_minutes} 分钟，"
                        f"少于预计 {task.estimate_minutes} 分钟"
                    ),
                    task_ids=[task.id],
                )
            )
        if own_blocks and not task.splittable and len(own_blocks) > 1:
            issues.append(
                Issue(
                    code="UNSPLITTABLE_SPLIT",
                    severity="error",
                    message=f"{task.title} 不允许拆分，却被拆成 {len(own_blocks)} 段",
                    task_ids=[task.id],
                )
            )
        # 除最后一段外，每段都不应短于最小块（最后一段允许是余量）
        for block in own_blocks[:-1]:
            if block.chunk_minutes < task.min_chunk_minutes:
                issues.append(
                    Issue(
                        code="MIN_CHUNK_VIOLATION",
                        severity="error",
                        message=(
                            f"{task.title} 第 {block.chunk_index} 段仅 {block.chunk_minutes} 分钟，"
                            f"小于最小块 {task.min_chunk_minutes} 分钟"
                        ),
                        task_ids=[task.id],
                        start=block.start,
                        end=block.end,
                    )
                )
        if task.locked and task.start and task.end:
            expected = (task.start, task.end)
            actual = [(b.start, b.end) for b in own_blocks]
            if actual != [expected]:
                issues.append(
                    Issue(
                        code="LOCKED_TASK_MOVED",
                        severity="error",
                        message=f"{task.title} 是锁定任务，必须原样保留在 {task.start.strftime('%m-%d %H:%M')}",
                        task_ids=[task.id],
                    )
                )

    # 9) 完全没有被安排的任务
    for task in request.tasks:
        if task.id in blocks_by_task or task.locked:
            continue
        severity = "error" if task.constraint_level == "hard" else "warning"
        issues.append(
            Issue(
                code="MISSING_TASK",
                severity=severity,
                message=f"{task.title} 未进入计划（{task.constraint_level} 约束）",
                task_ids=[task.id],
            )
        )

    issues.sort(key=lambda i: (SEVERITY_ORDER.get(i.severity, 9), i.code, i.start or constraints.horizon_start, i.task_ids))
    return issues


def block_date(day: str):
    from datetime import date

    year, month, day_num = (int(x) for x in day.split("-"))
    return date(year, month, day_num)


def summary_of(blocks: list[PlanBlock], unscheduled, issues, constraints) -> dict:
    """汇总指标，直接用于评测表（11/15 的 30 条场景评测）。"""
    total_minutes = sum(b.chunk_minutes for b in blocks)
    per_day: dict[str, int] = {}
    for block in blocks:
        per_day[day_str(block.start)] = per_day.get(day_str(block.start), 0) + block.chunk_minutes
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]
    horizon_days = [
        day_str(constraints.horizon_start + timedelta(days=offset))
        for offset in range(constraints.horizon_days)
    ]
    return {
        "blockCount": len(blocks),
        "scheduledMinutes": total_minutes,
        "unscheduledCount": len(unscheduled),
        "errorCount": len(errors),
        "warningCount": len(warnings),
        "hardConstraintSatisfied": len(errors) == 0,
        "maxDailyLoadMinutes": max(per_day.values()) if per_day else 0,
        "dailyLoadMinutes": per_day,
        "activeDays": sorted(per_day),
        "horizonDays": horizon_days,
        "splitTaskCount": len({b.task_id for b in blocks}) - len(
            {b.task_id for b in blocks if sum(1 for x in blocks if x.task_id == b.task_id) == 1}
        ),
    }
