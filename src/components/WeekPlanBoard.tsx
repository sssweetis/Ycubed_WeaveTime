import { useEffect, useRef, useState } from 'react';
import type {
  MouseEvent as ReactMouseEvent,
  PointerEvent as ReactPointerEvent,
} from 'react';
import {
  CalendarOutlined,
  CheckCircleOutlined,
  LeftOutlined,
  PlusOutlined,
  RightOutlined,
  WarningFilled,
} from '@ant-design/icons';
import { Button, DatePicker, Spin } from 'antd';
import dayjs from 'dayjs';
import DeadlineCountdown from './DeadlineCountdown';
import type { PlanBlockView, PlanDayView, TaskStatus } from '../types';

interface WeekPlanBoardProps {
  days: PlanDayView[];
  today: string;
  selectedKey: string | null;
  confirmedKeys: string[];
  isReal?: boolean;
  pending?: boolean;
  mutating?: boolean;
  lastSyncedAt?: number | null;
  jumpDate?: string | null;
  jumpKey?: string | null;
  jumpNonce?: number;
  emptyTitle?: string;
  emptyDescription?: string;
  onSelect: (block: PlanBlockView) => void;
  onAddTask: () => void;
  onToggleComplete: (block: PlanBlockView) => void;
  onDelete: (block: PlanBlockView) => void;
  onRegenerate?: () => void;
  onAdjustConflict?: (taskId: string) => void;
  readOnly?: boolean;
}

const statusLabel: Record<TaskStatus, string> = {
  todo: '待办',
  doing: '进行中',
  done: '已完成',
  overdue: '已超时',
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

function shortDate(date: string): string {
  const [, month, day] = date.split('-');
  return `${month}/${day}`;
}

function weekdayLabel(date: string): string {
  return WEEKDAY_LABELS[new Date(`${date}T00:00:00`).getDay()];
}

function sortBlocks(blocks: PlanBlockView[]): PlanBlockView[] {
  return [...blocks].sort((left, right) => {
    const leftDone = left.status === 'done' ? 1 : 0;
    const rightDone = right.status === 'done' ? 1 : 0;
    if (leftDone !== rightDone) {
      return leftDone - rightDone;
    }
    return left.start_time.localeCompare(right.start_time);
  });
}

export default function WeekPlanBoard({
  days,
  today,
  selectedKey,
  confirmedKeys,
  isReal = false,
  pending = false,
  mutating = false,
  lastSyncedAt = null,
  jumpDate = null,
  jumpKey = null,
  jumpNonce = 0,
  emptyTitle = '还没有生成计划',
  emptyDescription = '在对话里描述你的安排，计划会自动出现在这里；也可以先手动新增一个任务。',
  onSelect,
  onAddTask,
  onToggleComplete,
  onDelete,
  onRegenerate,
  onAdjustConflict,
  readOnly = false,
}: WeekPlanBoardProps) {
  const confirmedSet = new Set(confirmedKeys);
  const allBlocks = days.flatMap((day) => day.blocks);
  const deadlineByDate = new Map(
    days
      .filter((day) => day.deadline)
      .map((day) => [day.date, day.deadline] as const),
  );

  // Mock 演示沿用演示数据的“今天”，真实模式使用真实当天。
  const realToday = today || dayjs().format('YYYY-MM-DD');
  const [weekStart, setWeekStart] = useState(() =>
    addDays(jumpDate ?? realToday, -3),
  );

  useEffect(() => {
    if (!jumpDate) {
      return;
    }
    // 定位前先切到任务所在周，确保目标块会被渲染出来。
    const timer = window.setTimeout(
      () => setWeekStart(addDays(jumpDate, -3)),
      0,
    );
    return () => window.clearTimeout(timer);
  }, [jumpDate, jumpNonce]);

  useEffect(() => {
    if (!jumpKey) {
      return;
    }
    const scrollToTarget = () => {
      const node = document.querySelector(
        `[data-block-key="${jumpKey}"]`,
      ) as HTMLElement | null;
      node?.scrollIntoView({
        block: 'center',
        inline: 'center',
        behavior: 'smooth',
      });
    };
    // Drawer 打开动画结束后再滚动一次，避免首次查询时目标块还未挂载。
    const timers = [120, 360, 700].map((delay) =>
      window.setTimeout(scrollToTarget, delay),
    );
    return () => timers.forEach((timer) => window.clearTimeout(timer));
  }, [jumpKey, jumpNonce, weekStart]);

  const weekDrag = useRef<{
    pointerId: number;
    startX: number;
    startLeft: number;
    moved: boolean;
  } | null>(null);
  const suppressWeekClick = useRef(false);

  const handleWeekPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType !== 'mouse' || event.button !== 0) {
      return;
    }
    const target = event.target as HTMLElement;
    if (target.closest('button, a, input, textarea, select')) {
      return;
    }
    const node = event.currentTarget;
    weekDrag.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startLeft: node.scrollLeft,
      moved: false,
    };
  };

  const handleWeekPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = weekDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) {
      return;
    }
    const dx = event.clientX - drag.startX;
    if (!drag.moved && Math.abs(dx) < 5) {
      return;
    }
    drag.moved = true;
    event.preventDefault();
    event.currentTarget.classList.add('is-dragging');
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // 某些浏览器在指针已释放时会抛错，忽略即可。
    }
    event.currentTarget.scrollLeft = drag.startLeft - dx;
  };

  const finishWeekDrag = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = weekDrag.current;
    if (!drag || drag.pointerId !== event.pointerId) {
      return;
    }
    const node = event.currentTarget;
    node.classList.remove('is-dragging');
    if (drag.moved) {
      suppressWeekClick.current = true;
      window.setTimeout(() => {
        suppressWeekClick.current = false;
      }, 0);
    }
    weekDrag.current = null;
    if (node.hasPointerCapture(event.pointerId)) {
      node.releasePointerCapture(event.pointerId);
    }
  };

  const handleWeekClickCapture = (event: ReactMouseEvent<HTMLDivElement>) => {
    if (!suppressWeekClick.current) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
  };

  const weekDays: PlanDayView[] = Array.from({ length: 7 }, (_, index) => {
    const date = addDays(weekStart, index);
    return {
      date,
      label: weekdayLabel(date),
      shortDate: shortDate(date),
      blocks: sortBlocks(allBlocks.filter((block) => block.date === date)),
      deadline: deadlineByDate.get(date),
    };
  });

  const conflictBlocks = weekDays
    .flatMap((day) => day.blocks)
    .filter((block) => block.hasConflict);

  const outsideBlocks = allBlocks.filter(
    (block) => block.date < weekDays[0].date || block.date > weekDays[6].date,
  );
  const nearestOutside = outsideBlocks.reduce<PlanBlockView | null>(
    (nearest, block) =>
      !nearest || block.date < nearest.date ? block : nearest,
    null,
  );

  const syncLabel = pending
    ? '正在刷新计划…'
    : lastSyncedAt
      ? `已同步 · ${dayjs(lastSyncedAt).format('HH:mm')}`
      : '尚未生成';

  return (
    <section className="panel plan-panel" aria-labelledby="plan-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">WEEK VIEW</p>
          <h2 id="plan-title">周计划区</h2>
        </div>
        <div className="plan-head-actions">
          <span className={`week-sync${pending ? ' is-pending' : ''}`}>
            {pending && <Spin size="small" />}
            {syncLabel}
          </span>
          {!readOnly && (
            <Button
              size="small"
              type="primary"
              icon={<PlusOutlined />}
              onClick={onAddTask}
            >
              新增任务
            </Button>
          )}
        </div>
      </div>

      <div className="week-toolbar">
        <div className="week-nav">
          <Button
            size="small"
            icon={<LeftOutlined />}
            onClick={() => setWeekStart((previous) => addDays(previous, -7))}
            aria-label="上一周"
            title="上一周"
          />
          <span className="week-range-label">
            <CalendarOutlined />
            {shortDate(weekDays[0].date)} – {shortDate(weekDays[6].date)}
            {weekStart <= realToday && realToday <= weekDays[6].date && (
              <em className="week-current">今天在本周内</em>
            )}
          </span>
          <Button
            size="small"
            icon={<RightOutlined />}
            onClick={() => setWeekStart((previous) => addDays(previous, 7))}
            aria-label="下一周"
            title="下一周"
          />
          <Button
            size="small"
            className="week-today-btn"
            onClick={() => setWeekStart(addDays(realToday, -3))}
          >
            回到今天
          </Button>
        </div>
        <DatePicker
          size="small"
          value={dayjs(addDays(weekStart, 3))}
          onChange={(value) => {
            if (value) {
              setWeekStart(addDays(value.format('YYYY-MM-DD'), -3));
            }
          }}
          allowClear={false}
          format="YYYY-MM-DD"
          className="week-picker"
          aria-label="选择日期并跳转到该日期所在的一周"
        />
      </div>

      {outsideBlocks.length > 0 && nearestOutside && (
        <div className="week-outside-hint" role="status">
          <span>
            另有 {outsideBlocks.length} 段安排在显示范围外（最近{' '}
            {shortDate(nearestOutside.date)}）
          </span>
          <Button
            size="small"
            type="link"
            onClick={() => setWeekStart(addDays(nearestOutside.date, -3))}
          >
            跳过去
          </Button>
        </div>
      )}

      {conflictBlocks.length > 0 && (
        <div className="plan-conflict-banner" role="alert">
          <WarningFilled />
          <span>
            有 {conflictBlocks.length} 段时间撞在一起了：
            {conflictBlocks
              .map(
                (block) =>
                  `${block.taskTitle} ${block.start_time}–${block.end_time}`,
              )
              .slice(0, 3)
              .join('、')}
          </span>
          {onAdjustConflict && (
            <Button
              size="small"
              onClick={() => onAdjustConflict(conflictBlocks[0].task_id)}
            >
              调整时间
            </Button>
          )}
          {onRegenerate && (
            <Button
              size="small"
              loading={pending}
              disabled={pending}
              onClick={onRegenerate}
            >
              重新生成
            </Button>
          )}
        </div>
      )}

      {allBlocks.length === 0 ? (
        <div className="week-empty-state" role="status">
          <span className="week-empty-icon" aria-hidden="true">
            <CheckCircleOutlined />
          </span>
          <h3>{emptyTitle}</h3>
          <p>{emptyDescription}</p>
          <Button type="primary" icon={<PlusOutlined />} onClick={onAddTask}>
            新增任务
          </Button>
        </div>
      ) : (
        <div
          className="week-scroll"
          onPointerDown={handleWeekPointerDown}
          onPointerMove={handleWeekPointerMove}
          onPointerUp={finishWeekDrag}
          onPointerCancel={finishWeekDrag}
          onClickCapture={handleWeekClickCapture}
        >
          <div className="week-grid">
            {weekDays.map((day) => (
              <div
                className={`week-day${day.date === realToday ? ' is-today' : ''}`}
                key={day.date}
              >
                <div className="day-head">
                  <div className="day-title">
                    <strong>{day.label}</strong>
                    <span>{day.shortDate}</span>
                    {day.date === realToday && <em className="today-badge">今天</em>}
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
                        {confirmedSet.has(item.key) && (
                          <span className="block-confirmed">已确认</span>
                        )}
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

                      {!readOnly && (
                        <span className="block-actions">
                        <button
                          type="button"
                          className="block-action is-complete"
                          disabled={mutating}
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
                          disabled={mutating}
                          onClick={(event) => {
                            event.stopPropagation();
                            onDelete(item);
                          }}
                          onKeyDown={(event) => event.stopPropagation()}
                        >
                          删除
                        </button>
                        </span>
                      )}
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
      )}

      <p className="plan-footnote">
        {isReal
          ? '时间安排有冲突时会在卡片上标出来，点一下就能调整。'
          : '这是演示数据，时间冲突同样会标在卡片上，点一下就能调整。'}
      </p>
    </section>
  );
}
