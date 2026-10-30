import type { PlanBlockView, PlanDayView } from '../types';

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
                    className={`plan-block kind-${item.kind}${
                      selectedKey === item.key ? ' is-selected' : ''
                    }`}
                    data-block-key={item.key}
                    onClick={() => onSelect(item)}
                    aria-pressed={selectedKey === item.key}
                    title={`${item.taskTitle} ${item.start_time}–${item.end_time}`}
                  >
                    <span className="block-time">
                      {item.start_time} – {item.end_time}
                    </span>
                    <span className="block-title">{item.taskTitle}</span>
                    <span className="block-meta">
                      {item.constraintType === 'hard' ? '硬约束' : '软约束'} ·{' '}
                      {confidenceLabel[item.confidence]}
                      {item.assumed && ' · 系统估计'}
                    </span>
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
        点击任意计划块，右侧解释区直接渲染 reason / evidence / confidence 字段；块 key 为
        {' '}
        <code>{'${task_id}#${date}#${start_time}'}</code>。
      </p>
    </section>
  );
}
