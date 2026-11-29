import { useMemo } from 'react';
import { Button, Drawer, Spin } from 'antd';
import {
  CalendarOutlined,
  EditOutlined,
  EnvironmentOutlined,
  ReloadOutlined,
} from '@ant-design/icons';
import type { PlanBlockView, Task, UnscheduledTask } from '../types';

interface TaskListDrawerProps {
  open: boolean;
  onClose: () => void;
  tasks: Task[];
  unscheduledTasks: UnscheduledTask[];
  blocks: PlanBlockView[];
  pending?: boolean;
  lastSyncedAt?: number | null;
  onLocateTask: (taskId: string) => void;
  onOpenCalendarToday: () => void;
  onEditTask: (task: Task) => void;
  onRefresh: () => void;
}

const priorityText: Record<Task['priority'], string> = {
  low: '低',
  medium: '中',
  high: '高',
  urgent: '紧急',
};

function formatDeadline(deadline: string): string {
  return `${deadline.slice(0, 10)} ${deadline.slice(11, 16)}`;
}

function taskNumber(task: Task): number {
  const value = Number(task.task_id.replace(/^T/i, ''));
  return Number.isFinite(value) ? value : Number.MAX_SAFE_INTEGER;
}

function isOverdue(task: Task): boolean {
  if (task.status === 'done' || !task.deadline) {
    return false;
  }
  const time = new Date(task.deadline).getTime();
  return Number.isFinite(time) && time < Date.now();
}

/** 先按截止时间、再按 T 编号排序；已完成任务统一放到最后。 */
function sortTasks(tasks: Task[]): Task[] {
  return [...tasks].sort((left, right) => {
    const leftDone = left.status === 'done' ? 1 : 0;
    const rightDone = right.status === 'done' ? 1 : 0;
    if (leftDone !== rightDone) {
      return leftDone - rightDone;
    }
    const leftOverdue = isOverdue(left) ? 1 : 0;
    const rightOverdue = isOverdue(right) ? 1 : 0;
    if (leftOverdue !== rightOverdue) {
      return rightOverdue - leftOverdue;
    }
    const byDeadline = (left.deadline || '').localeCompare(right.deadline || '');
    if (byDeadline !== 0) {
      return byDeadline;
    }
    return taskNumber(left) - taskNumber(right);
  });
}

export default function TaskListDrawer({
  open,
  onClose,
  tasks,
  unscheduledTasks,
  blocks,
  pending = false,
  lastSyncedAt = null,
  onLocateTask,
  onOpenCalendarToday,
  onEditTask,
  onRefresh,
}: TaskListDrawerProps) {
  const unscheduledIds = new Set(unscheduledTasks.map((item) => item.task_id));
  const unscheduledById = new Map(
    unscheduledTasks.map((item) => [item.task_id, item]),
  );

  const blocksByTask = useMemo(() => {
    const map = new Map<string, PlanBlockView[]>();
    blocks.forEach((block) => {
      const list = map.get(block.task_id);
      if (list) {
        list.push(block);
      } else {
        map.set(block.task_id, [block]);
      }
    });
    return map;
  }, [blocks]);

  // 任务是否完成以日历块状态为准：全部计划块完成即视为已完成。
  const effectiveTasks = useMemo(
    () =>
      tasks.map((task) => {
        const taskBlocks = blocksByTask.get(task.task_id) ?? [];
        const allDone =
          taskBlocks.length > 0 && taskBlocks.every((block) => block.status === 'done');
        return allDone ? { ...task, status: 'done' as const } : task;
      }),
    [tasks, blocksByTask],
  );

  const sortedTasks = useMemo(() => sortTasks(effectiveTasks), [effectiveTasks]);
  const doneCount = effectiveTasks.filter((task) => task.status === 'done').length;

  return (
    <Drawer
      title={`任务列表 · ${tasks.length}`}
      placement="right"
      size="min(440px, 94vw)"
      open={open}
      onClose={onClose}
      className="task-drawer"
    >
      <div className="drawer-summary">
        <span>已排 {tasks.length - unscheduledTasks.length}</span>
        <span>未排 {unscheduledTasks.length}</span>
        <span>已完成 {doneCount}</span>
      </div>

      <Button
        block
        icon={<CalendarOutlined />}
        style={{ marginBottom: 14 }}
        onClick={onOpenCalendarToday}
      >
        打开日历并定位到今天
      </Button>

      <div className="drawer-toolbar">
        <span className="drawer-sync">
          {pending
            ? '正在重新生成日历…'
            : lastSyncedAt
              ? `最近刷新 ${new Date(lastSyncedAt).toLocaleTimeString('zh-CN', {
                  hour: '2-digit',
                  minute: '2-digit',
                })}`
              : '尚未生成计划'}
        </span>
        <Button
          size="small"
          icon={<ReloadOutlined />}
          loading={pending}
          onClick={onRefresh}
        >
          重新生成日历
        </Button>
      </div>

      <section className="drawer-section">
        <h3>任务（按截止时间排序）</h3>
        {sortedTasks.length === 0 ? (
          <div className="drawer-empty" role="status">
            <strong>还没有任务</strong>
            <span>在对话里描述安排，或点击周计划里的「新增任务」。</span>
          </div>
        ) : (
          <ul className="drawer-task-list">
            {sortedTasks.map((task) => {
              const taskBlocks = blocksByTask.get(task.task_id) ?? [];
              const block = taskBlocks[0];
              const overdue = isOverdue(task);
              const done = task.status === 'done';
              return (
                <li
                  className={`drawer-task${unscheduledIds.has(task.task_id) ? ' is-unscheduled' : ''}${
                    overdue ? ' is-overdue' : ''
                  }${done ? ' is-done' : ''}`}
                  key={task.task_id}
                >
                  <div className="drawer-task-head">
                    <strong>{task.title}</strong>
                    <span className={`priority-badge priority-${task.priority}`}>
                      {priorityText[task.priority]}
                    </span>
                  </div>
                  <p>
                    <b>{task.task_id}</b> · 截止 {formatDeadline(task.deadline)}
                    {done && <em className="task-state is-done">已完成</em>}
                    {overdue && <em className="task-state is-overdue">已超时</em>}
                  </p>
                  <p>
                    {block
                      ? taskBlocks.length > 1
                        ? `已排 ${taskBlocks.length} 段 · 首段 ${block.date
                            .slice(5)
                            .replace('-', '/')} ${block.start_time}–${block.end_time}`
                        : `已排 ${block.date.slice(5).replace('-', '/')} ${block.start_time}–${block.end_time}`
                      : unscheduledIds.has(task.task_id)
                        ? `未排 ${unscheduledById.get(task.task_id)?.remaining_minutes ?? 0} 分钟`
                        : `预计 ${task.estimated_minutes} 分钟`}
                    {' · '}约束 {task.constraint_type === 'hard' ? '硬' : '软'}
                    {task.assumed ? ' · 系统估计' : ''}
                  </p>
                  {task.dependencies.length > 0 && (
                    <p className="drawer-deps">
                      前置依赖：
                      {task.dependencies
                        .map(
                          (taskId) =>
                            tasks.find((item) => item.task_id === taskId)?.title ??
                            taskId,
                        )
                        .join('、')}
                    </p>
                  )}

                  <div className="drawer-task-actions">
                    <Button
                      size="small"
                      type="text"
                      icon={<EditOutlined />}
                      onClick={() => onEditTask(task)}
                    >
                      编辑
                    </Button>
                    <Button
                      size="small"
                      type="text"
                      icon={<EnvironmentOutlined />}
                      disabled={!block}
                      onClick={() => onLocateTask(task.task_id)}
                    >
                      {block ? '定位到日历' : '未排入日历'}
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="drawer-section">
        <h3>未排任务（unscheduled）</h3>
        {unscheduledTasks.length === 0 ? (
          <p className="drawer-empty">当前没有未排任务</p>
        ) : (
          <ul className="drawer-unscheduled-list">
            {unscheduledTasks.map((item) => (
              <li key={item.task_id}>
                <strong>
                  {tasks.find((task) => task.task_id === item.task_id)?.title ??
                    item.task_title ??
                    item.title ??
                    item.task_id}
                </strong>
                <span>{item.task_id}</span>
                {item.reason && <p>{item.reason}</p>}
                {item.options && item.options.length > 0 && (
                  <p>建议：{item.options.join(' / ')}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {pending && (
        <div className="drawer-pending" aria-live="polite">
          <Spin size="small" /> 正在重新生成计划，完成后会自动刷新列表。
        </div>
      )}
    </Drawer>
  );
}
