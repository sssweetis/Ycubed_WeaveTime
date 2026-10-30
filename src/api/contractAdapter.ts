import type {
  PlanBlockView,
  PlanDayView,
  PlanResponse,
  PlanView,
  ScheduleBlock,
  Task,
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

export function adaptPlanResponse(response: PlanResponse): PlanView {
  const tasksById = new Map(response.tasks.map((task) => [task.task_id, task]));

  const blocks: PlanBlockView[] = response.schedule_draft
    .map((block) => {
      const task = tasksById.get(block.task_id);
      const kind: PlanBlockView['kind'] =
        task?.constraint_type === 'soft' ? 'soft' : 'task';
      return {
        ...block,
        key: getBlockKey(block),
        taskTitle: task?.title ?? block.task_id,
        kind,
        constraintType: task?.constraint_type ?? 'hard',
        priority: task?.priority ?? 'medium',
        assumed: task?.assumed ?? false,
      };
    })
    .sort(
      (left, right) =>
        left.date.localeCompare(right.date) ||
        left.start_time.localeCompare(right.start_time),
    );

  const days = buildDays(blocks, response.tasks);

  const scheduledMinutesByTask = new Map<string, number>();
  blocks.forEach((block) => {
    const minutes =
      toMinutes(block.end_time) - toMinutes(block.start_time);
    scheduledMinutesByTask.set(
      block.task_id,
      (scheduledMinutesByTask.get(block.task_id) ?? 0) + minutes,
    );
  });

  const unscheduledTasks = response.tasks.filter(
    (task) =>
      (scheduledMinutesByTask.get(task.task_id) ?? 0) <
      task.estimated_minutes,
  );

  const validationStatus: ValidationStatus =
    response.validation_result.status === 'not_run'
      ? 'not_run'
      : response.validation_result.status === 'fail' ||
          response.validation_result.errors.length > 0 ||
          unscheduledTasks.length > 0
        ? 'fail'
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
    tasks: response.tasks,
    unscheduledTasks,
    selectedDefaultKey: blocks[0]?.key ?? null,
    rangeLabel,
    today: DEMO_TODAY,
    needConfirmation: response.need_confirmation || unscheduledTasks.length > 0,
    validation: response.validation_result,
    validationStatus,
    stats: {
      taskCount: response.tasks.length,
      blockCount: blocks.length,
      scheduledHours: (scheduledMinutes / 60).toFixed(1),
      unscheduledCount: unscheduledTasks.length,
    },
  };
}
