"""排程器 v1（确定性贪心）。

算法口径（与 docs/06 第 3 节一致，答辩时按这个讲）：
1. 先扣掉"不可动"的部分：固定事件、锁定任务、睡眠时段、非工作日、可工作时段之外；
2. 任务按 (截止时间, 优先级, 预计时长降序, id) 排序——完全确定，不引入随机；
3. 依序遍历可用空档，能放就放，块长不超过专注上限，块间保留 buffer；
4. 放不下的任务不硬塞：进入 unscheduled，并给出原因与可选动作；
5. 每个块都带 reason / evidence / confidence，供前端"为什么这样排"面板直接展示。

这一版刻意简单：可解释、可复现、可被单元测试钉死。11/8 之后在此之上做最小改动重规划。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .models import Plan, PlanBlock, ScheduleRequest, Task, UnscheduledTask
from .timeutil import (
    DAY_MINUTES,
    at_minutes,
    day_str,
    duration_minutes,
    fmt_hhmm,
    gap_minutes,
    merge_intervals,
    subtract,
    weekday_cn,
)

CHUNK_GRANULARITY_MINUTES = 15
EVIDENCE_CN = {"user": "用户输入", "model": "系统估计", "history": "历史记录"}


# ---------------------------------------------------------------- 可用时段


def allowed_intervals(constraints) -> list[tuple]:
    """规划周期内允许排任务的时间段（已扣除睡眠、非工作日、工作时段之外）。"""
    horizon_start = constraints.horizon_start
    horizon_end = constraints.horizon_end
    segments: list[tuple] = []

    for offset in range(constraints.horizon_days):
        day = horizon_start.date() + timedelta(days=offset)
        if day.isoweekday() in constraints.no_work_days:
            continue
        day_start = at_minutes(day, 0)
        day_end = at_minutes(day, DAY_MINUTES)

        base = (at_minutes(day, constraints.work_window_start), at_minutes(day, constraints.work_window_end))
        blocks: list[tuple] = []
        ss, se = constraints.sleep_start, constraints.sleep_end
        if ss < se:
            blocks.append((at_minutes(day, ss), at_minutes(day, se)))
        else:  # 跨夜睡眠
            blocks.append((day_start, at_minutes(day, se)))
            blocks.append((at_minutes(day, ss), day_end))

        for start, end in subtract(base, blocks):
            clipped_start = max(start, horizon_start)
            if constraints.not_before is not None:
                clipped_start = max(clipped_start, constraints.not_before)
            clipped_end = min(end, horizon_end)
            if clipped_end > clipped_start:
                segments.append((clipped_start, clipped_end))

    return merge_intervals(segments)


def busy_intervals(request: ScheduleRequest, locked_tasks: list[Task]) -> list[tuple]:
    """固定事件 + 锁定任务占据的时间。"""
    spans: list[tuple] = []
    for event in request.events:
        spans.extend(event.occurrences(request.constraints.horizon_start, request.constraints.horizon_end))
    for task in locked_tasks:
        if task.start and task.end:
            spans.append((task.start, task.end))
    return merge_intervals(spans)


# ---------------------------------------------------------------- 任务排序


def sort_key(task: Task, horizon_end):
    """确定性排序：截止早的优先，同截止看优先级，再同时长降序，最后用 id 兜底。"""
    deadline = task.deadline or horizon_end
    return (deadline, task.priority_rank, -task.estimate_minutes, task.id)


def _topological_order(tasks: list[Task], horizon_end) -> list[Task]:
    """依赖优先：被依赖的任务先处理；同层内仍按 sort_key，保证结果稳定。"""
    pending = sorted(tasks, key=lambda t: sort_key(t, horizon_end))
    resolved: set[str] = set()
    ordered: list[Task] = []
    while pending:
        progressed = False
        for task in list(pending):
            if all(dep in resolved for dep in task.depends_on):
                ordered.append(task)
                resolved.add(task.id)
                pending.remove(task)
                progressed = True
        if not progressed:  # 理论上 models.parse 已拦截环，这里只是兜底
            ordered.extend(pending)
            break
    return ordered


# ---------------------------------------------------------------- 单块放置


def _feasible_chunk(
    task: Task, constraints, start, max_len: int, placed: list[PlanBlock], daily_used: dict
) -> tuple[int | None, str | None]:
    """返回 (可放置的块长, 被什么挡下)。

    规则：
    - 可拆分任务：块长不超过专注上限（或任务自定义上限）；
    - 不可拆分任务：忽略专注上限，必须整块放入，由调用方判断块长是否等于剩余量；
    - 块长不短于最小块；剩余量本身小于最小块时，允许最后一段短一些（校验器只拦非末段）。
    """
    min_len = min(task.min_chunk_minutes, max_len)
    if min_len <= 0:
        return None, None
    limit = task.max_chunk_minutes or constraints.focus_block_minutes
    if not task.splittable:
        limit = max_len  # 不可拆分任务整块放入（用户明确要求不拆）
    else:
        # 90 分钟专注上限：即使任务自定义了更大的块，也不能超过它
        limit = min(limit, constraints.focus_block_minutes)
    chunk = min(limit, max_len)
    blocked: str | None = None

    while chunk >= min_len:
        end = start + timedelta(minutes=chunk)
        start_min = start.hour * 60 + start.minute
        end_min = end.hour * 60 + end.minute

        # 偏好专注时段
        if constraints.preferred_focus_windows:
            inside = any(w_s <= start_min and end_min <= w_e for w_s, w_e in constraints.preferred_focus_windows)
            if not inside:
                blocked = "pref_window"
                chunk -= CHUNK_GRANULARITY_MINUTES
                continue

        # 每日负荷
        if daily_used.get(day_str(start), 0) + chunk > constraints.daily_task_limit_minutes:
            blocked = "daily_limit"
            chunk -= CHUNK_GRANULARITY_MINUTES
            continue

        # 任何两个块之间都要留缓冲（同一任务的多段也一样，避免连续硬撑）
        conflict = any(
            gap_minutes((block.start, block.end), (start, end)) < constraints.buffer_minutes
            for block in placed
        )
        if conflict:
            return None, "buffer"
        return chunk, None
    return None, blocked


# ---------------------------------------------------------------- 主流程


def schedule(request: ScheduleRequest) -> Plan:
    constraints = request.constraints
    horizon_end = constraints.horizon_end
    # 当前周的计划不能把任务排到“现在”之前；历史周仍保持确定性快照行为。
    if constraints.not_before is None:
        now = datetime.now(constraints.horizon_start.tzinfo)
        current_monday = (now - timedelta(days=now.weekday())).date()
        if constraints.horizon_start.date() >= current_monday:
            constraints.not_before = now
    locked_tasks = [t for t in request.tasks if t.locked and t.start and t.end]

    allowed = allowed_intervals(constraints)
    free: list[tuple] = []
    for allowed_span in allowed:
        free.extend(subtract(allowed_span, busy_intervals(request, locked_tasks)))
    free = merge_intervals(free)

    placed: list[PlanBlock] = []
    for task in locked_tasks:
        placed.append(
            PlanBlock(
                task_id=task.id,
                task_title=task.title,
                start=task.start,
                end=task.end,
                chunk_index=1,
                chunk_minutes=duration_minutes((task.start, task.end)),
                reason="锁定任务：用户指定时间，原样保留，不参与重排",
                evidence=EVIDENCE_CN[task.estimate_source],
                confidence="high",
            )
        )

    daily_used: dict[str, int] = {}
    task_daily_used: dict[tuple[str, str], int] = {}
    for block in placed:
        daily_used[day_str(block.start)] = daily_used.get(day_str(block.start), 0) + block.chunk_minutes

    scheduled_chunks: dict[str, list[PlanBlock]] = {}
    unscheduled: list[UnscheduledTask] = []
    unresolved_deps: set[str] = set()

    ordered = _topological_order([t for t in request.tasks if not t.locked], horizon_end)

    for task in ordered:
        blocked_dep = next((dep for dep in task.depends_on if dep in unresolved_deps), None)
        if blocked_dep:
            unresolved_deps.add(task.id)
            unscheduled.append(
                UnscheduledTask(
                    task_id=task.id,
                    task_title=task.title,
                    reason_code="DEPENDENCY_BLOCKED",
                    reason=f"前置任务未排入计划，无法安排（依赖 {blocked_dep}）",
                    placed_minutes=0,
                    remaining_minutes=task.estimate_minutes,
                    options=["先解决前置任务", "取消该任务", "与前置任务一起延期"],
                )
            )
            continue

        need = task.estimate_minutes
        chunks: list[tuple] = []

        while need > 0:
            chosen = None
            daily_limit_hit = False
            spans = _free_spans(free, placed)
            allowed_dates = set(task.allowed_dates)
            for span_start, span_end in spans:
                if task.deadline and span_start >= task.deadline:
                    break
                day_value = span_start.date().isoformat()
                if allowed_dates and day_value not in allowed_dates:
                    continue
                day_start = at_minutes(span_start.date(), task.day_window_start_minutes) if task.day_window_start_minutes is not None else None
                day_end = at_minutes(span_start.date(), task.day_window_end_minutes) if task.day_window_end_minutes is not None else None
                if day_start and span_end <= day_start:
                    continue
                if day_end and span_start >= day_end:
                    continue
                if task.schedule_window_start and span_end <= task.schedule_window_start:
                    continue
                if task.schedule_window_end and span_start >= task.schedule_window_end:
                    continue
                cursor_candidates = [span_start]
                if task.schedule_window_start:
                    cursor_candidates.append(task.schedule_window_start)
                if day_start:
                    cursor_candidates.append(day_start)
                cursor = max(cursor_candidates)
                limit_end = min(
                    value for value in (
                        span_end,
                        task.deadline,
                        task.schedule_window_end,
                        day_end,
                    ) if value is not None
                )
                while cursor < limit_end:
                    available = duration_minutes((cursor, limit_end))
                    if available < min(task.min_chunk_minutes, need):
                        break
                    day_value = day_str(cursor)
                    cap_left = None
                    if task.daily_cap_minutes is not None:
                        cap_left = task.daily_cap_minutes - task_daily_used.get((task.id, day_value), 0)
                        if cap_left < min(task.min_chunk_minutes, need):
                            break
                    chunk_len, blocked = _feasible_chunk(
                        task, constraints, cursor, min(need, available), placed, daily_used
                    )
                    if chunk_len and cap_left is not None:
                        chunk_len = min(chunk_len, cap_left)
                        if chunk_len < min(task.min_chunk_minutes, need):
                            cursor += timedelta(minutes=CHUNK_GRANULARITY_MINUTES)
                            continue
                    if chunk_len:
                        if not task.splittable and chunk_len < need:
                            # 不可拆分任务：这一段装不下整个任务，继续找更长的空档
                            cursor += timedelta(minutes=CHUNK_GRANULARITY_MINUTES)
                            continue
                        chosen = (cursor, chunk_len)
                        break
                    if blocked == "daily_limit":
                        daily_limit_hit = True
                    cursor += timedelta(minutes=CHUNK_GRANULARITY_MINUTES)
                if chosen:
                    break
            if not chosen:
                # 硬约束任务不允许"部分塞入"：放不下就整个不进计划，把决定权交回用户
                rolled_back = False
                if chunks and task.constraint_level == "hard":
                    for start, end, chunk_len in chunks:
                        for block in [b for b in placed if b.task_id == task.id and b.start == start and b.end == end]:
                            placed.remove(block)
                            day_value = day_str(start)
                            daily_used[day_value] = daily_used.get(day_value, 0) - chunk_len
                            task_daily_used[(task.id, day_value)] = task_daily_used.get((task.id, day_value), 0) - chunk_len
                    chunks = []
                    rolled_back = True
                if not free:
                    reason_code = "NO_FREE_TIME"
                    reason = "规划周期内没有可用空档（固定安排、睡眠或非工作日占满）"
                elif daily_limit_hit:
                    reason_code = "DAILY_LIMIT"
                    reason = f"剩余空档会超过每日 {constraints.daily_task_limit_minutes} 分钟上限"
                else:
                    reason_code = "NO_SLOT_BEFORE_DEADLINE"
                    reason = "截止时间前的可用时间不足，放入会超时或被其他任务占满"
                if rolled_back:
                    reason += "；已尝试排入的部分已撤销，未把无法完成的任务写进计划"
                unresolved_deps.add(task.id)
                unscheduled.append(
                    UnscheduledTask(
                        task_id=task.id,
                        task_title=task.title,
                        reason_code=reason_code,
                        reason=reason,
                        placed_minutes=task.estimate_minutes - need if not rolled_back else 0,
                        remaining_minutes=task.estimate_minutes if rolled_back else need,
                        options=[
                            "延长截止时间",
                            "减少预计时长",
                            "把这件事的优先级调高",
                        ],
                    )
                )
                break

            start, chunk_len = chosen
            end = start + timedelta(minutes=chunk_len)
            chunks.append((start, end, chunk_len))
            placed.append(
                PlanBlock(
                    task_id=task.id,
                    task_title=task.title,
                    start=start,
                    end=end,
                    chunk_index=0,
                    chunk_minutes=chunk_len,
                    reason="",
                    evidence="",
                    confidence="",
                )
            )
            day_value = day_str(start)
            daily_used[day_value] = daily_used.get(day_value, 0) + chunk_len
            if task.daily_cap_minutes is not None:
                task_daily_used[(task.id, day_value)] = task_daily_used.get((task.id, day_value), 0) + chunk_len
            need -= chunk_len

        if chunks:
            scheduled_chunks[task.id] = chunks

    # 统一补 reason / evidence / confidence / chunk_index
    for task in request.tasks:
        chunks = scheduled_chunks.get(task.id, [])
        for index, (start, end, chunk_len) in enumerate(chunks, start=1):
            for block in placed:
                if block.task_id == task.id and block.start == start and block.end == end:
                    block.chunk_index = index
                    block.reason = _reason_for(task, start, end, chunk_len, index, len(chunks), constraints)
                    block.evidence = _evidence_for(task)
                    block.confidence = _confidence_for(task, chunks, constraints)

    placed.sort(key=lambda b: (b.start, b.end, b.task_id))

    from .validator import summary_of, validate

    issues = validate(request, placed)
    summary = summary_of(placed, unscheduled, issues, constraints)
    return Plan(blocks=placed, unscheduled=unscheduled, issues=issues, summary=summary)


def _free_spans(free: list[tuple], placed: list[PlanBlock]) -> list[tuple]:
    """已放置块从可用时段中剔除，避免同一时间段被重复占用。"""
    if not placed:
        return free
    result: list[tuple] = []
    for span in free:
        result.extend(subtract(span, [(b.start, b.end) for b in placed]))
    return merge_intervals(result)


def _reason_for(task: Task, start, end, chunk_len: int, index: int, total: int, constraints) -> str:
    parts: list[str] = []
    if task.deadline:
        slack = int((task.deadline - end).total_seconds() // 60)
        if slack >= 0:
            parts.append(f"距截止还有 {slack // 60} 小时 {slack % 60} 分钟")
        else:
            parts.append("已超过截止时间（软约束任务，需用户确认）")
    else:
        parts.append("无截止时间，按优先级插入")
    parts.append(f"周{weekday_cn(start)} {fmt_hhmm(start.hour * 60 + start.minute)}–{fmt_hhmm(end.hour * 60 + end.minute)} 是可用空档")
    if total > 1:
        parts.append(f"第 {index}/{total} 段，每段不超过 {constraints.focus_block_minutes} 分钟专注上限")
    return "；".join(parts)


def _evidence_for(task: Task) -> str:
    base = EVIDENCE_CN[task.estimate_source]
    if task.source_text:
        return f"{base}：「{task.source_text}」"
    if task.missing:
        return f"{base}；待确认字段：{'、'.join(task.missing)}"
    return base


def _confidence_for(task: Task, chunks, constraints) -> str:
    if not chunks:
        return "low"
    last_end = max(end for _, end, _ in chunks)
    total = sum(length for _, _, length in chunks)
    if task.deadline is None:
        return "medium"
    slack = int((task.deadline - last_end).total_seconds() // 60)
    if slack >= total * 0.3 and len(chunks) <= 2:
        return "high"
    if slack >= 0 and len(chunks) <= 3:
        return "medium"
    return "low"
