import {
  BookOutlined,
  BulbOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  EditOutlined,
  ExclamationCircleFilled,
  WarningFilled,
} from '@ant-design/icons';
import { Button } from 'antd';
import type {
  PlanBlockView,
  Task,
  TaskStatus,
  UnscheduledTask,
  ValidationIssue,
  ValidationResult,
  ValidationStatus,
} from '../types';

interface ExplanationPanelProps {
  block: PlanBlockView | null;
  tasks: Task[];
  validation: ValidationResult;
  validationStatus: ValidationStatus;
  unscheduledTasks: UnscheduledTask[];
  needConfirmation: boolean;
  stale?: boolean;
  onEditTask?: (task: Task) => void;
  readOnly?: boolean;
}

const taskStatusText: Record<TaskStatus, string> = {
  todo: '待完成',
  doing: '进行中',
  done: '已完成',
  overdue: '已超时',
};

const issueLabel: Record<string, string> = {
  OVERLAP: '时间重叠',
  BLOCK_OVERLAP: '时间重叠',
  EVENT_CONFLICT: '和已有安排冲突',
  DEADLINE_MISS: '超过截止时间',
  DAILY_OVERLOAD: '当天任务太多',
  SLEEP_VIOLATION: '排到了休息时间',
  WORKWINDOW_VIOLATION: '超出可安排时段',
  BUFFER_VIOLATION: '两段安排之间休息不够',
  DEPENDENCY_ORDER: '前置任务顺序不对',
  MISSING_TASK: '有任务没有排下',
  PAST_TIME: '排到了过去的时间',
  TOTAL_DURATION_MISMATCH: '安排时长超过预计',
  TOTAL_DURATION_SHORT: '安排时长少于预计',
};

const evidenceLabels: Array<[RegExp, string]> = [
  [/系统估计|system|assumed/i, '根据你的空闲时间推荐'],
  [/用户输入|user[_ ]?input/i, '根据你提供的时间和要求'],
  [/可用学习时间|可用时间|available/i, '参考了你的空闲时间'],
  [/用户调整|manual|adjust/i, '根据你的手动调整'],
  [/Mock 重排|mock/i, '根据当前日程重新安排'],
  [/手动新增|created/i, '根据你新增的任务'],
];

function formatDate(date: string): string {
  const [year, month, day] = date.split('-').map(Number);
  const weekday = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][
    new Date(year, month - 1, day).getDay()
  ];
  return `${month}/${day} ${weekday}`;
}

function issueName(code: unknown): string {
  if (typeof code !== 'string' || !code) {
    return '需要调整';
  }
  return issueLabel[code] ?? '需要调整';
}

function issueText(issue: ValidationIssue): string {
  return issue.message
    ? String(issue.message)
    : '建议调整这一段安排或重新生成方案。';
}

function evidenceText(value: string): string {
  const match = evidenceLabels.find(([pattern]) => pattern.test(value));
  if (match) {
    return match[1];
  }
  if (/^[a-zA-Z0-9_\-\s]+$/.test(value)) {
    return '参考了你的日程与可用时间';
  }
  return value.replace(/[_-]+/g, ' ');
}

function naturalReason(value: string): string {
  const text = value
    .replace(/^锁定任务[：:]\s*/, '')
    .replace(/用户指定时间/g, '你指定的时间')
    .replace(/原样保留[，,]?\s*不参与重排/g, '因此优先安排在这段时间')
    .replace(/系统估计/g, '根据你的空闲时间推荐')
    .replace(/硬约束|软约束/g, '')
    .replace(
      /(\d{4})-(\d{2})-(\d{2})\s+(\d{2}:\d{2})\s*[–—~-]\s*(\d{2}:\d{2})/g,
      (_match: string, _year: string, month: string, day: string, start: string, end: string) =>
        `${formatDate(`${_year}-${month}-${day}`)} ${start}–${end}`,
    )
    .replace(/\s{2,}/g, ' ')
    .trim();
  return text || '结合你的空闲时间和任务截止时间，优先安排在这段可用时间。';
}

export default function ExplanationPanel({
  block,
  tasks,
  validation,
  validationStatus,
  unscheduledTasks,
  stale = false,
  onEditTask,
  readOnly = false,
}: ExplanationPanelProps) {
  const task = block
    ? tasks.find((item) => item.task_id === block.task_id) ?? null
    : null;
  const displayStatusText = stale
    ? '计划已过期'
    : validationStatus === 'pass'
      ? '时间安排没有明显冲突'
      : validationStatus === 'fail'
        ? '还有安排需要调整'
        : '还没有检查这版安排';
  const displayReason = stale
    ? '计划已过期，请重新生成后再检查。'
    : validationStatus === 'pass'
      ? '这版安排没有发现明显的时间冲突。'
      : validationStatus === 'fail'
        ? '部分安排还有冲突或没有排下，建议调整后再确认。'
        : '修改或生成后还没有重新检查，确认前建议再检查一次。';

  return (
    <aside className="panel explain-panel" aria-labelledby="explain-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">WHY THIS TIME</p>
          <h2 id="explain-title">为什么这样安排</h2>
        </div>
        <BulbOutlined className="head-icon" aria-hidden="true" />
      </div>

      {block ? (
        <>
          <div className="explain-card">
            <div className="explain-summary">
              <span className="explain-stat">{taskStatusText[block.status]}</span>
              {task && (
                <span className="explain-stat">{task.estimated_minutes} 分钟</span>
              )}
              {task?.deadline && (
                <span className="explain-stat">
                  截止 {formatDate(task.deadline.slice(0, 10))}
                </span>
              )}
            </div>
            <h3>{block.taskTitle}</h3>
            <p className="explain-time">
              <ClockCircleOutlined /> {formatDate(block.date)} · {block.start_time}–
              {block.end_time}
            </p>
            {task && onEditTask && !readOnly && (
              <div className="explain-actions">
                <Button
                  size="small"
                  icon={<EditOutlined />}
                  onClick={() => onEditTask(task)}
                >
                  调整任务时间
                </Button>
              </div>
            )}
          </div>

          <div className="explain-section">
            <h4>为什么排在这里</h4>
            <p className="reason-text">
              {block.reason?.trim()
                ? naturalReason(block.reason)
                : '结合你的空闲时间和任务截止时间，优先安排在这段可用时间。'}
            </p>
          </div>

          {task?.deadline && block.date !== task.deadline.slice(0, 10) && (
            <p className="explain-note">
              任务截止时间是 {formatDate(task.deadline.slice(0, 10))}，
              提前安排在 {formatDate(block.date)}，给你留出调整和缓冲时间。
            </p>
          )}

          <div className="explain-section">
            <h4>参考了什么</h4>
            {(block.evidence ?? []).length > 0 ? (
              <ul className="evidence-list">
                {(block.evidence ?? []).map((item, index) => (
                  <li key={`${index}-${item}`}>
                    <span className="evidence-source">
                      <BookOutlined /> {evidenceText(item)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="evidence-empty">
                参考了你的日程空档和任务截止时间。
              </p>
            )}
          </div>

          {block.hasConflict && (
            <div className="explain-section">
              <h4>需要留意的冲突</h4>
              <div className="block-conflict">
                <WarningFilled />
                <span>
                  {block.conflictMessages.length > 0
                    ? block.conflictMessages.join('；')
                    : '这段时间和另一项安排有重叠。'}
                </span>
              </div>
            </div>
          )}

          <div className="explain-section">
            <h4>安排检查</h4>
            <div
              className={`validation-status status-${
                stale ? 'not_run' : validationStatus
              }`}
            >
              {!stale && validationStatus === 'pass' && <CheckCircleFilled />}
              {!stale && validationStatus === 'fail' && (
                <ExclamationCircleFilled />
              )}
              {(stale || validationStatus === 'not_run') && (
                <ClockCircleOutlined />
              )}
              <strong>{displayStatusText}</strong>
            </div>
            <p className="validation-reason">{displayReason}</p>

            {!stale && validation.errors.length > 0 && (
              <ul className="issue-list">
                {validation.errors.map((issue, index) => (
                  <li className="issue-item is-error" key={`error-${index}`}>
                    <WarningFilled />
                    <div>
                      <strong>{issueName(issue.code)}</strong>
                      <p>{issueText(issue)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}

            {!stale && validation.warnings.length > 0 && (
              <ul className="issue-list">
                {validation.warnings.map((issue, index) => (
                  <li className="issue-item is-warning" key={`warning-${index}`}>
                    <WarningFilled />
                    <div>
                      <strong>{issueName(issue.code)}</strong>
                      <p>{issueText(issue)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {unscheduledTasks.length > 0 && (
            <div className="explain-section">
              <h4>还没排下的任务</h4>
              <ul className="unscheduled-list">
                {unscheduledTasks.map((item) => {
                  const itemTask = tasks.find(
                    (taskItem) => taskItem.task_id === item.task_id,
                  );
                  return (
                    <li key={item.task_id}>
                      <strong>
                        {itemTask?.title ??
                          item.task_title ??
                          item.title ??
                          '未命名任务'}
                      </strong>
                      {itemTask && (
                        <span>预计需要 {itemTask.estimated_minutes} 分钟</span>
                      )}
                      {item.reason && <p>{item.reason}</p>}
                      {item.options && item.options.length > 0 && (
                        <p>可以试试：{item.options.join(' / ')}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
              <p className="validation-reason">
                有任务没排下时，这版方案还不能直接确认。可以延长截止时间、减少工作量，或拆到更多天。
              </p>
            </div>
          )}
        </>
      ) : (
        <div className="explain-empty">
          <span className="empty-mark" aria-hidden="true">
            ✳
          </span>
          <h3>选一段安排</h3>
          <p>
            点击周计划里的任意一项，这里会用简单的话说明为什么安排在这段时间，以及可以怎么调整。
          </p>
        </div>
      )}
    </aside>
  );
}
