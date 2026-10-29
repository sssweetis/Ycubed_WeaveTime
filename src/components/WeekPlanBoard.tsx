import { LockOutlined } from '@ant-design/icons';
import type { PlanBlock, PlanDay } from '../types';

interface WeekPlanBoardProps {
  days: PlanDay[];
  selectedId: string | null;
  onSelect: (block: PlanBlock) => void;
}

const kindLabel: Record<PlanBlock['kind'], string> = {
  hard: '固定安排',
  task: '可排任务',
  soft: '软偏好',
};

const confidenceLabel: Record<PlanBlock['confidence'], string> = {
  high: '高置信',
  medium: '中置信',
  low: '低置信',
};

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

function dayLoad(day: PlanDay): string {
  const minutes = day.blocks
    .filter((item) => item.kind !== 'hard')
    .reduce((total, item) => total + toMinutes(item.end) - toMinutes(item.start), 0);

  return minutes === 0 ? '无任务' : `任务 ${(minutes / 60).toFixed(1)}h`;
}

export default function WeekPlanBoard({
  days,
  selectedId,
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
            <i className="dot dot-hard" /> 固定
          </span>
          <span>
            <i className="dot dot-task" /> 任务
          </span>
          <span>
            <i className="dot dot-soft" /> 偏好
          </span>
        </div>
      </div>

      <div className="week-scroll">
        <div className="week-grid">
          {days.map((day) => (
            <div
              className={`week-day${day.date === '2026-10-29' ? ' is-today' : ''}`}
              key={day.date}
            >
              <div className="day-head">
                <div className="day-title">
                  <strong>{day.label}</strong>
                  <span>{day.shortDate}</span>
                  {day.date === '2026-10-29' && <em className="today-badge">今天</em>}
                </div>
                <span className="day-load">{dayLoad(day)}</span>
              </div>

              <div className="day-blocks">
                {day.blocks.length === 0 && (
                  <p className="day-empty">留白，留给休息或缓冲</p>
                )}

                {day.blocks.map((item) => (
                  <button
                    type="button"
                    key={item.id}
                    className={`plan-block kind-${item.kind}${
                      selectedId === item.id ? ' is-selected' : ''
                    }`}
                    onClick={() => onSelect(item)}
                    aria-pressed={selectedId === item.id}
                    title={`${item.title} ${item.start}–${item.end}`}
                  >
                    <span className="block-time">
                      {item.start} – {item.end}
                      {item.locked && <LockOutlined aria-label="锁定" />}
                    </span>
                    <span className="block-title">{item.title}</span>
                    <span className="block-meta">
                      {kindLabel[item.kind]} · {confidenceLabel[item.confidence]}
                      {item.estimated && ' · 系统估计'}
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
        点击任意时间块，右侧解释区会给出安排理由、依据来源与置信度。灰色锁定块代表硬约束。
      </p>
    </section>
  );
}
