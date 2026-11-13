import { useState } from 'react';
import { CalendarOutlined, LeftOutlined, PlusOutlined, RightOutlined, WarningFilled } from '@ant-design/icons';
import { Button, DatePicker } from 'antd';
import dayjs from 'dayjs';
import DeadlineCountdown from './DeadlineCountdown';
import type { PlanBlockView, PlanDayView, Priority, TaskStatus } from '../types';

interface WeekPlanBoardProps {
  days: PlanDayView[];
  today: string;
  selectedKey: string | null;
  confirmedKeys: string[];
  isReal?: boolean;
  onSelect: (block: PlanBlockView) => void;
  onAddTask: () => void;
  onToggleComplete: (block: PlanBlockView) => void;
  onDelete: (block: PlanBlockView) => void;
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

const WEEKDAY_LABELS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];

function addDays(date: string, days: number): string {
  const value = new Date(`${date}T00:00:00`);
  value.setDate(value.getDate() + days);
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(
    value.getDate(),
  ).padStart(2, '0')}`;
}

/** 把任意日期归一到所在周的周一。 */
function mondayOf(date: string): string {
  const value = new Date(`${date}T00:00:00`);
  const weekday = value.getDay();
  const offset = weekday === 0 ? -6 : 1 - weekday;
  return addDays(date, offset);
}

function shortDate(date: string): string {
  const [, month, day] = date.split('-');
  return `${month}/${day}`;
}

function weekdayLabel(date: string): string {
  return WEEKDAY_LABELS[new Date(`${date}T00:00:00`).getDay()];
}

export default function WeekPlanBoard({
  days,
  today,
  selectedKey,
  confirmedKeys,
  isReal = false,
  onSelect,
  onAddTask,
  onToggleComplete,
  onDelete,
}: WeekPlanBoardProps) {
  const confirmedSet = new Set(confirmedKeys);
  const allBlocks = days.flatMap((day) => day.blocks);
  const deadlineByDate = new Map(
    days
      .filter((day) => day.deadline)
      .map((day) => [day.date, day.deadline] as const),
  );

  const [weekStart, setWeekStart] = useState(() => {
    const selected = days
      .flatMap((day) => day.blocks)
      .find((block) => block.key === selectedKey);
    return mondayOf(selected?.date ?? today);
  });

  const weekDays: PlanDayView[] = Array.from({ length: 7 }, (_, index) => {
    const date = addDays(weekStart, index);
    return {
      date,
      label: weekdayLabel(date),
      shortDate: shortDate(date),
      blocks: allBlocks.filter((block) => block.date === date),
      deadline: deadlineByDate.get(date),
    };
  });

  const conflictBlocks = weekDays
    .flatMap((day) => day.blocks)
    .filter((block) => block.hasConflict);

  return (
    <section className="panel plan-panel" aria-labelledby="plan-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">WEEK VIEW</p>
          <h2 id="plan-title">周计划区</h2>
        </div>
        <div className="plan-head-actions">
          <div className="legend" aria-label="图例">
            <span>
              <i className="dot dot-task" /> 硬约束任务
            </span>
            <span>
              <i className="dot dot-soft" /> 软约束任务
            </span>
          </div>
          <Button
            size="small"
            type="primary"
            icon={<PlusOutlined />}
            onClick={onAddTask}
          >
            新增任务
          </Button>
        </div>
      </div>

      <div className="week-toolbar">
        <div className="week-nav">
          <Button
            size="small"
            icon={<LeftOutlined />}
            onClick={() => setWeekStart((previous) => addDays(previous, -7))}
            aria-label="上一周"
          />
          <span className="week-range-label">
            <CalendarOutlined />
            {shortDate(weekDays[0].date)} – {shortDate(weekDays[6].date)}
          </span>
          <Button
            size="small"
            icon={<RightOutlined />}
            onClick={() => setWeekStart((previous) => addDays(previous, 7))}
            aria-label="下一周"
          />
        </div>
        <DatePicker
          size="small"
          value={dayjs(weekStart)}
          onChange={(value) => {
            if (value) {
              setWeekStart(mondayOf(value.format('YYYY-MM-DD')));
            }
          }}
          allowClear={false}
          format="YYYY-MM-DD"
          className="week-picker"
          aria-label="选择日期并跳转到所在周"
        />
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
          {weekDays.map((day) => (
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
                  <div
                    role="button"
                    tabIndex={0}
                    key={item.key}
                    className={`plan-block kind-${item.kind} status-${item.status}${
                      item.hasConflict ? ' has-conflict' : ''
                    }${selectedKey === item.key ? ' is-selected' : ''}${
                      confirmedSet.has(item.key) ? ' is-confirmed' : ''
                    }`}
                    data-block-key={item.key}
                    onClick={() => onSelect(item)}
                    onKeyDown={(event) => {
                      if (event.target !== event.currentTarget) {
                        return;
                      }
                      if (event.key === 'Enter' || event.key === ' ') {
                        event.preventDefault();
                        onSelect(item);
                      }
                    }}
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
                      {confirmedSet.has(item.key) && (
                        <span className="block-confirmed">已确认</span>
                      )}
                    </span>

                    <span className="block-meta">
                      {item.constraintType === 'hard' ? '硬约束' : '软约束'} ·{' '}
                      {confidenceLabel[item.confidence]}
                      {item.assumed && ' · 系统估计'}
                      {item.deadline &&
                        ` · 截止 ${shortDate(item.deadline.slice(0, 10))}`}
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

                    <span className="block-actions">
                      <button
                        type="button"
                        className="block-action is-complete"
                        onClick={(event) => {
                          event.stopPropagation();
                          onToggleComplete(item);
                        }}
                        onKeyDown={(event) => event.stopPropagation()}
                      >
                        {item.status === 'done' ? '恢复' : '完成'}
                      </button>
                      <button
                        type="button"
                        className="block-action is-delete"
                        onClick={(event) => {
                          event.stopPropagation();
                          onDelete(item);
                        }}
                        onKeyDown={(event) => event.stopPropagation()}
                      >
                        删除
                      </button>
                    </span>
                  </div>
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
        {isReal
          ? '状态、依赖和冲突均来自后端返回字段，前端不重复计算。'
          : '状态、依赖和冲突均来自 Mock 数据，前端不重复计算。'}
      </p>
    </section>
  );
}
