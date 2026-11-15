import type {
  BlockOverride,
  PlanBlockView,
  PlanDayView,
  PlanResponse,
  PlanView,
  ScheduleBlock,
  Task,
  TaskStatus,
  ValidationIssue,
  ValidationResult,
  ValidationStatus,
} from '../types';

const WEEKDAY_LABELS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];

const DEMO_TODAY = '2026-10-31';

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

function addDays(date: string, days: number): string {
  const value = new Date(`${date}T00:00:00`);
  value.setDate(value.getDate() + days);
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(
    value.getDate(),
  ).padStart(2, '0')}`;
}

function shortDate(date: string): string {
  const [, month, day] = date.split('-');
  return `${month}/${day}`;
}

function weekdayLabel(date: string): string {
  return WEEKDAY_LABELS[new Date(`${date}T00:00:00`).getDay()];
}

/** 契约规定的块级 key：${task_id}#${date}#${start_time} */
export function getBlockKey(
  block: Pick<ScheduleBlock, 'task_id' | 'date' | 'start_time'>,
): string {
  return `${block.task_id}#${block.date}#${block.start_time}`;
}

/** 契约状态值：pending 已统一为 todo；overdue 为派生值。 */
function normalizeTaskStatus(value: unknown): TaskStatus | undefined {
  if (value === 'pending') {
    return 'todo';
  }
  if (
    value === 'todo' ||
    value === 'doing' ||
    value === 'done' ||
    value === 'overdue'
  ) {
    return value;
  }
  return undefined;
}

/** overdue 是派生值：未完成且截止时间已过。 */
function deriveTaskStatus(
  status: TaskStatus | undefined,
  deadline?: string,
): TaskStatus {
  const value = status ?? 'todo';
  if (value !== 'todo' || !deadline) {
    return value;
  }
  const time = new Date(deadline).getTime();
  return Number.isFinite(time) && time < Date.now() ? 'overdue' : value;
}

function buildDays(blocks: PlanBlockView[], tasks: Task[]): PlanDayView[] {
  const start = blocks[0]?.date ?? DEMO_TODAY;
  const end = blocks[blocks.length - 1]?.date ?? start;
  const span = Math.max(
    7,
    Math.round(
      (new Date(`${end}T00:00:00`).getTime() -
        new Date(`${start}T00:00:00`).getTime()) /
        86400000,
    ) + 1,
  );

  return Array.from({ length: span }, (_, index) => {
    const date = addDays(start, index);
    const dayBlocks = blocks.filter((block) => block.date === date);
    const dayTask = tasks.find((task) => task.deadline.slice(0, 10) === date);

    return {
      date,
      label: weekdayLabel(date),
      shortDate: shortDate(date),
      blocks: dayBlocks,
      deadline: dayTask
        ? {
            time: dayTask.deadline.slice(11, 16),
            title: `${dayTask.title}截止`,
          }
        : undefined,
    };
  });
}

export function adaptPlanResponse(
  response: PlanResponse,
  overrides: Record<string, BlockOverride> = {},
): PlanView {
  const tasks: Task[] = response.tasks.map((task) => {
    const normalized = deriveTaskStatus(
      normalizeTaskStatus(task.status),
      task.deadline,
    );
    return normalized !== task.status ? { ...task, status: normalized } : task;
  });
  const tasksById = new Map(tasks.map((task) => [task.task_id, task]));

  const blocks: PlanBlockView[] = response.schedule_draft
    .map((block) => {
      const task = tasksById.get(block.task_id);
      const key = getBlockKey(block);
      const override = overrides[key] ?? {};
      const kind: PlanBlockView['kind'] =
        task?.constraint_type === 'soft' ? 'soft' : 'task';
      return {
        ...block,
        key,
        taskTitle: task?.title ?? block.task_id,
        kind,
        constraintType: task?.constraint_type ?? 'hard',
        priority: task?.priority ?? 'medium',
        assumed: task?.assumed ?? false,
        deadline: task?.deadline ?? '',
        status: deriveTaskStatus(
          normalizeTaskStatus(block.status) ??
            normalizeTaskStatus(task?.status) ??
            normalizeTaskStatus(override.status),
          task?.deadline,
        ),
        dependencyTitles: (task?.dependencies ?? []).map(
          (taskId) => tasksById.get(taskId)?.title ?? taskId,
        ),
        hasConflict:
          block.has_conflict ??
          task?.has_conflict ??
          override.has_conflict ??
          false,
        conflictMessages:
          block.conflicts ?? task?.conflicts ?? override.conflicts ?? [],
      };
    })
    .sort(
      (left, right) =>
        left.date.localeCompare(right.date) ||
        left.start_time.localeCompare(right.start_time),
    );

  // 前端独立做一次时间块重叠检测，不能只相信后端 status=pass。
  const overlapErrors: ValidationIssue[] = [];
  for (let i = 0; i < blocks.length; i += 1) {
    for (let j = i + 1; j < blocks.length; j += 1) {
      const left = blocks[i];
      const right = blocks[j];
      if (left.date !== right.date) {
        continue;
      }
      const leftStart = toMinutes(left.start_time);
      const leftEnd = toMinutes(left.end_time);
      const rightStart = toMinutes(right.start_time);
      const rightEnd = toMinutes(right.end_time);
      if (leftStart >= rightEnd || rightStart >= leftEnd) {
        continue;
      }

      const leftMessage = `与 ${right.start_time}–${right.end_time} 的「${right.taskTitle}」重叠`;
      const rightMessage = `与 ${left.start_time}–${left.end_time} 的「${left.taskTitle}」重叠`;
      left.hasConflict = true;
      right.hasConflict = true;
      left.conflictMessages = Array.from(
        new Set([...left.conflictMessages, leftMessage]),
      );
      right.conflictMessages = Array.from(
        new Set([...right.conflictMessages, rightMessage]),
      );
      overlapErrors.push({
        code: 'BLOCK_OVERLAP',
        message: `${left.date} ${left.start_time}–${left.end_time} 与 ${right.start_time}–${right.end_time} 重叠（${left.taskTitle} / ${right.taskTitle}）`,
        task_ids: [left.task_id, right.task_id],
      });
    }
  }

  const days = buildDays(blocks, tasks);

  const unscheduledTasks = response.unscheduled;
  const hasUnscheduled = unscheduledTasks.length > 0;
  const hasOverlap = overlapErrors.length > 0;
  const validationErrors = [
    ...response.validation_result.errors,
    ...overlapErrors,
  ];
  const validation: ValidationResult = {
    ...response.validation_result,
    status: hasOverlap ? 'fail' : response.validation_result.status,
    reason: hasOverlap
      ? '前端检测到时间块重叠，请调整时间或重新生成。'
      : response.validation_result.reason,
    errors: validationErrors,
  };

  const validationStatus: ValidationStatus =
    hasUnscheduled || hasOverlap || validationErrors.length > 0
      ? 'fail'
      : validation.status === 'not_run'
        ? 'not_run'
        : 'pass';

  const scheduledMinutes = blocks.reduce(
    (total, block) =>
      total + toMinutes(block.end_time) - toMinutes(block.start_time),
    0,
  );

  const rangeLabel =
    days.length > 0
      ? `${shortDate(days[0].date)} – ${shortDate(days[days.length - 1].date)}`
      : '';

  return {
    days,
    blocks,
    tasks,
    unscheduledTasks,
    selectedDefaultKey: blocks[0]?.key ?? null,
    rangeLabel,
    today: DEMO_TODAY,
    needConfirmation: response.need_confirmation || hasUnscheduled,
    validation,
    validationStatus,
    stats: {
      taskCount: response.tasks.length,
      blockCount: blocks.length,
      scheduledHours: (scheduledMinutes / 60).toFixed(1),
      unscheduledCount: unscheduledTasks.length,
    },
  };
}
