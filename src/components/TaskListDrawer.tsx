import { Drawer } from 'antd';
import type { Task, UnscheduledTask } from '../types';

interface TaskListDrawerProps {
  open: boolean;
  onClose: () => void;
  tasks: Task[];
  unscheduledTasks: UnscheduledTask[];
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

export default function TaskListDrawer({
  open,
  onClose,
  tasks,
  unscheduledTasks,
}: TaskListDrawerProps) {
  const unscheduledIds = new Set(unscheduledTasks.map((item) => item.task_id));
  const unscheduledById = new Map(
    unscheduledTasks.map((item) => [item.task_id, item]),
  );

  return (
    <Drawer
      title={`任务列表 · ${tasks.length}`}
      placement="right"
      size="min(420px, 92vw)"
      open={open}
      onClose={onClose}
      className="task-drawer"
    >
      <div className="drawer-summary">
        <span>已排 {tasks.length - unscheduledTasks.length}</span>
        <span>未排 {unscheduledTasks.length}</span>
      </div>

      <section className="drawer-section">
        <h3>任务（tasks）</h3>
        {tasks.length === 0 ? (
          <p className="drawer-empty">当前没有任务</p>
        ) : (
          <ul className="drawer-task-list">
            {tasks.map((task) => (
              <li
                className={`drawer-task${unscheduledIds.has(task.task_id) ? ' is-unscheduled' : ''}`}
                key={task.task_id}
              >
                <div className="drawer-task-head">
                  <strong>{task.title}</strong>
                  <span className={`priority-badge priority-${task.priority}`}>
                    {priorityText[task.priority]}
                  </span>
                </div>
                <p>
                  {task.task_id} · 截止 {formatDeadline(task.deadline)}
                </p>
                <p>
                  {unscheduledIds.has(task.task_id)
                    ? `未排 ${unscheduledById.get(task.task_id)?.remaining_minutes ?? 0} 分钟`
                    : `预计 ${task.estimated_minutes} 分钟`}{' '}
                  · 约束 {task.constraint_type}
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
                {unscheduledIds.has(task.task_id) && (
                  <p className="drawer-unscheduled-mark">未排入计划</p>
                )}
              </li>
            ))}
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
    </Drawer>
  );
}
