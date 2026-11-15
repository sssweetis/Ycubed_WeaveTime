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
}

const statusText: Record<ValidationStatus, string> = {
  not_run: '未校验',
  pass: '校验通过',
  fail: '校验未通过',
};

const priorityText: Record<Task['priority'], string> = {
  low: '低',
  medium: '中',
  high: '高',
  urgent: '紧急',
};

const confidenceText: Record<PlanBlockView['confidence'], string> = {
  high: '高置信',
  medium: '中置信',
  low: '低置信',
};

const taskStatusText: Record<TaskStatus, string> = {
  todo: '待办',
  doing: '进行中',
  done: '已完成',
  overdue: '已超时',
};

function formatDate(date: string): string {
  const [year, month, day] = date.split('-').map(Number);
  const weekday = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][
    new Date(year, month - 1, day).getDay()
  ];
  return `${month}/${day} ${weekday}`;
}

function issueText(issue: ValidationIssue): string {
  if (issue.message) {
    return String(issue.message);
  }
  if (issue.code) {
    return String(issue.code);
  }
  return '未提供说明';
}

export default function ExplanationPanel({
  block,
  tasks,
  validation,
  validationStatus,
  unscheduledTasks,
  needConfirmation,
  stale = false,
  onEditTask,
}: ExplanationPanelProps) {
  const task = block
    ? tasks.find((item) => item.task_id === block.task_id) ?? null
    : null;
  const displayStatus = stale ? 'not_run' : validationStatus;
  const displayStatusText = stale
    ? '计划已变化'
    : statusText[validationStatus];
  const displayReason = stale
    ? '计划已变化，请重新生成后再校验。'
    : validation.reason;

  return (
    <aside className="panel explain-panel" aria-labelledby="explain-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">EXPLAIN</p>
          <h2 id="explain-title">解释区</h2>
        </div>
        <BulbOutlined className="head-icon" aria-hidden="true" />
      </div>

      {block ? (
        <>
          <div className="explain-card">
            <div className="explain-tags">
              <span className={`kind-pill kind-${block.kind}`}>
                {block.constraintType === 'hard' ? '硬约束任务' : '软约束任务'}
              </span>
              <span className={`confidence confidence-${block.confidence}`}>
                {confidenceText[block.confidence]}
              </span>
              {block.assumed && <span className="confidence confidence-medium">系统估计</span>}
            </div>
            <h3>{block.taskTitle}</h3>
            <p className="explain-time">
              <ClockCircleOutlined /> {formatDate(block.date)} · {block.start_time}–
              {block.end_time}
            </p>
          </div>

          <div className="explain-section">
            <h4>为什么排在这里</h4>
            <p className="reason-text">
              {block.reason?.trim() ? block.reason : '未提供排程说明。'}
            </p>
          </div>

          {task?.deadline && block.date !== task.deadline.slice(0, 10) && (
            <p className="explain-note">
              任务截止 {formatDate(task.deadline.slice(0, 10))}，计划块安排在{' '}
              {formatDate(block.date)}。
            </p>
          )}

          <div className="explain-section">
            <h4>依据来源</h4>
            {(block.evidence ?? []).length > 0 ? (
              <ul className="evidence-list">
                {(block.evidence ?? []).map((item, index) => (
                  <li key={`${index}-${item}`}>
                    <span className="evidence-source">
                      <BookOutlined /> {item}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="evidence-empty">未提供依据来源。</p>
            )}
          </div>

          {block.hasConflict && (
            <div className="explain-section">
              <h4>冲突提示</h4>
              <div className="block-conflict">
                <WarningFilled />
                <span>
                  {block.conflictMessages.length > 0
                    ? block.conflictMessages.join('；')
                    : '数据标记该计划块存在时间冲突。'}
                </span>
              </div>
            </div>
          )}

          {task && (
            <div className="explain-section">
              <div className="explain-section-head">
                <h4>任务信息</h4>
                {onEditTask && (
                  <Button
                    size="small"
                    type="text"
                    icon={<EditOutlined />}
                    onClick={() => onEditTask(task)}
                  >
                    编辑任务
                  </Button>
                )}
              </div>
              <div className="meta-list">
                <div className="meta-row">
                  <span>task_id</span>
                  <strong>{task.task_id}</strong>
                </div>
                <div className="meta-row">
                  <span>block key</span>
                  <p>{block.key}</p>
                </div>
                <div className="meta-row">
                  <span>状态</span>
                  <strong>{taskStatusText[block.status]}</strong>
                </div>
                <div className="meta-row">
                  <span>优先级</span>
                  <strong>{priorityText[task.priority]}</strong>
                </div>
                <div className="meta-row">
                  <span>前置依赖</span>
                  <p>
                    {block.dependencyTitles.length > 0
                      ? block.dependencyTitles.join('、')
                      : '无'}
                  </p>
                </div>
                <div className="meta-row">
                  <span>预计时长</span>
                  <strong>{task.estimated_minutes} 分钟</strong>
                </div>
                <div className="meta-row">
                  <span>截止时间</span>
                  <p>{task.deadline}</p>
                </div>
                <div className="meta-row">
                  <span>约束类型</span>
                  <strong>{task.constraint_type === 'hard' ? '硬约束' : '软约束'}</strong>
                </div>
              </div>
            </div>
          )}

          <div className="explain-section">
            <h4>校验结果</h4>
            <div className={`validation-status status-${displayStatus}`}>
              {displayStatus === 'pass' && <CheckCircleFilled />}
              {displayStatus === 'fail' && <ExclamationCircleFilled />}
              {displayStatus === 'not_run' && <ClockCircleOutlined />}
              <strong>{displayStatusText}</strong>
            </div>
            <p className="validation-reason">{displayReason}</p>

            {!stale && validation.errors.length > 0 && (
              <ul className="issue-list">
                {validation.errors.map((issue, index) => (
                  <li className="issue-item is-error" key={`error-${index}`}>
                    <WarningFilled />
                    <div>
                      <strong>{String(issue.code ?? 'ERROR')}</strong>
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
                      <strong>{String(issue.code ?? 'WARNING')}</strong>
                      <p>{issueText(issue)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {unscheduledTasks.length > 0 && (
            <div className="explain-section">
              <h4>未排任务（unscheduled）</h4>
              <ul className="unscheduled-list">
                {unscheduledTasks.map((item) => {
                  const itemTask = tasks.find(
                    (task) => task.task_id === item.task_id,
                  );
                  return (
                    <li key={item.task_id}>
                      <strong>
                        {itemTask?.title ??
                          item.task_title ??
                          item.title ??
                          item.task_id}
                      </strong>
                      <span>
                        {item.task_id}
                        {itemTask ? ` · 预计 ${itemTask.estimated_minutes} 分钟` : ''}
                      </span>
                      {item.reason && <p>{item.reason}</p>}
                      {item.options && item.options.length > 0 && (
                        <p>建议：{item.options.join(' / ')}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
              <p className="validation-reason">
                unscheduled 非空，校验状态按 fail 处理，并强制 need_confirmation=true。
              </p>
            </div>
          )}

          <p className="explain-note">
            reason / evidence / confidence 直接来自契约字段，前端未改写；校验状态由
            validation_result 与未排任务共同判定。
          </p>

          {needConfirmation && (
            <p className="explain-note">need_confirmation = true，提交前需要用户确认。</p>
          )}
        </>
      ) : (
        <div className="explain-empty">
          <span className="empty-mark" aria-hidden="true">
            ✳
          </span>
          <h3>选一个计划块</h3>
          <p>点击周计划里的任意块，这里会直接渲染 reason、evidence、confidence 和校验状态。</p>
        </div>
      )}
    </aside>
  );
}
