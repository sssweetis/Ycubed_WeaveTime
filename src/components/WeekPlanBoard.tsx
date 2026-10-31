import { WarningFilled } from '@ant-design/icons';
import DeadlineCountdown from './DeadlineCountdown';
import type { PlanBlockView, PlanDayView, Priority, TaskStatus } from '../types';

interface WeekPlanBoardProps {
  days: PlanDayView[];
  today: string;
  selectedKey: string | null;
  onSelect: (block: PlanBlockView) => void;
}

const confidenceLabel: Record<PlanBlockView['confidence'], string> = {
  high: '高置信',
  medium: '中置信',
  low: '低置信',
};

const statusLabel: Record<TaskStatus, string> = {
  todo: '待办',
  doing: '进行中',
  done: '已完成',
  overdue: '已超时',
};

const priorityLabel: Record<Priority, string> = {
  low: '低优先级',
  medium: '中优先级',
  high: '高优先级',
  urgent: '紧急',
};

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

function dayLoad(day: PlanDayView): string {
  const minutes = day.blocks.reduce(
    (total, item) => total + toMinutes(item.end_time) - toMinutes(item.start_time),
    0,
  );
  return minutes === 0 ? '无安排' : `${(minutes / 60).toFixed(1)}h`;
}

export default function WeekPlanBoard({
  days,
  today,
  selectedKey,
  onSelect,
}: WeekPlanBoardProps) {
  const conflictBlocks = days
    .flatMap((day) => day.blocks)
    .filter((block) => block.hasConflict);

  return (
    <section className="panel plan-panel" aria-labelledby="plan-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">WEEK VIEW</p>
          <h2 id="plan-title">周计划区</h2>
        </div>
        <div className="legend" aria-label="图例">
          <span>
            <i className="dot dot-task" /> 硬约束任务
          </span>
          <span>
            <i className="dot dot-soft" /> 软约束任务
          </span>
        </div>
      </div>

      {conflictBlocks.length > 0 && (
        <div className="plan-conflict-banner" role="alert">
          <WarningFilled />
          <span>
            检测到 {conflictBlocks.length} 个计划块冲突：
            {conflictBlocks
              .map((block) => block.taskTitle)
              .slice(0, 3)
              .join('、')}
          </span>
        </div>
      )}

      <div className="week-scroll">
        <div className="week-grid">
          {days.map((day) => (
            <div
              className={`week-day${day.date === today ? ' is-today' : ''}`}
              key={day.date}
            >
              <div className="day-head">
                <div className="day-title">
                  <strong>{day.label}</strong>
                  <span>{day.shortDate}</span>
                  {day.date === today && <em className="today-badge">今天</em>}
                </div>
                <span className="day-load">{dayLoad(day)}</span>
              </div>

              <div className="day-blocks">
                {day.blocks.length === 0 && (
                  <p className="day-empty">无排程，留给休息或缓冲</p>
                )}

                {day.blocks.map((item) => (
                  <button
                    type="button"
                    key={item.key}
                    className={`plan-block kind-${item.kind} status-${item.status}${
                      item.hasConflict ? ' has-conflict' : ''
                    }${selectedKey === item.key ? ' is-selected' : ''}`}
                    data-block-key={item.key}
                    onClick={() => onSelect(item)}
                    aria-pressed={selectedKey === item.key}
                    title={`${item.taskTitle} ${item.start_time}–${item.end_time}`}
                  >
                    <span className="block-time">
                      {item.start_time} – {item.end_time}
                    </span>
                    <span className="block-title">{item.taskTitle}</span>

                    <span className="block-badges">
                      <span className={`block-status status-${item.status}`}>
                        {statusLabel[item.status]}
                      </span>
                      <span className={`priority-badge priority-${item.priority}`}>
                        {priorityLabel[item.priority]}
                      </span>
                    </span>

                    <span className="block-meta">
                      {item.constraintType === 'hard' ? '硬约束' : '软约束'} ·{' '}
                      {confidenceLabel[item.confidence]}
                      {item.assumed && ' · 系统估计'}
                    </span>

                    {item.status !== 'done' && (
                      <DeadlineCountdown
                        deadline={item.deadline}
                        status={item.status}
                      />
                    )}

                    {item.dependencyTitles.length > 0 && (
                      <span className="block-deps">
                        前置依赖：{item.dependencyTitles.join('、')}
                      </span>
                    )}

                    {item.hasConflict && (
                      <span className="block-conflict">
                        <WarningFilled />
                        {item.conflictMessages[0] ?? '时间冲突'}
                      </span>
                    )}
                  </button>
                ))}
              </div>

              {day.deadline && (
                <div className="deadline-chip" aria-label={day.deadline.title}>
                  <span>{day.deadline.time}</span>
                  {day.deadline.title}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <p className="plan-footnote">
        状态、依赖和冲突均直接读取 Mock 数据；前端不做重叠检测或依赖计算。块 key 为
        {' '}
        <code>{'${task_id}#${date}#${start_time}'}</code>。
      </p>
    </section>
  );
}
