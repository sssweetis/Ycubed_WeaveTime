import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, DatePicker, Input, InputNumber, Modal, Segmented, Select } from 'antd';
import dayjs from 'dayjs';
import type { Dayjs } from 'dayjs';
import {
  CheckOutlined,
  CloseOutlined,
  ReloadOutlined,
  UnorderedListOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import AppHeader from './components/AppHeader';
import LandingPage from './components/LandingPage';
import ChatPanel from './components/ChatPanel';
import WeekPlanBoard from './components/WeekPlanBoard';
import ExplanationPanel from './components/ExplanationPanel';
import TaskListDrawer from './components/TaskListDrawer';
import AgentTrace from './components/AgentTrace';
import { MockApiError, generatePlan } from './api/mockPlanApi';
import { RealPlanApiError, requestRealPlan } from './api/realPlanApi';
import { adaptPlanResponse } from './api/contractAdapter';
import { demoPlanResponse, initialMessages } from './data/mockData';
import { mockBlockState } from './data/mockCardState';
import type {
  BlockOverride,
  ChatMessage,
  PlanBlockView,
  PlanMode,
  PlanResponse,
  Priority,
  ScheduleBlock,
  Task,
  UnscheduledTask,
  ValidationStatus,
  View,
} from './types';
import './App.css';

const validationLabel: Record<ValidationStatus, string> = {
  not_run: '未校验',
  pass: '校验通过',
  fail: '校验未通过',
};

function nextTaskId(tasks: Task[]): string {
  const numbers = tasks
    .map((task) => Number(task.task_id.replace(/^T/i, '')))
    .filter((value) => Number.isFinite(value));
  return `T${Math.max(0, ...numbers) + 1}`;
}

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

function toClock(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(
    minutes % 60,
  ).padStart(2, '0')}`;
}

function makeTimeRange(start: string): { start: string; end: string } {
  const startMinutes = Math.min(toMinutes(start), 22 * 60 + 59);
  return {
    start: toClock(startMinutes),
    end: toClock(startMinutes + 60),
  };
}

export default function App() {
  const [view, setView] = useState<View>(() =>
    window.location.hash === '#workspace' ? 'workspace' : 'home',
  );
  const [response, setResponse] = useState<PlanResponse>(demoPlanResponse);
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [selectedKey, setSelectedKey] = useState<string | null>(
    () => adaptPlanResponse(demoPlanResponse, mockBlockState).selectedDefaultKey,
  );
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);
  const [mode, setMode] = useState<PlanMode>('mock');
  const [taskListOpen, setTaskListOpen] = useState(false);
  const [blockOverrides, setBlockOverrides] = useState<Record<string, BlockOverride>>(
    () => ({ ...mockBlockState }),
  );
  const [addTaskOpen, setAddTaskOpen] = useState(false);
  const [taskName, setTaskName] = useState('');
  const [taskDateTime, setTaskDateTime] = useState<Dayjs>(() =>
    dayjs().add(1, 'hour').minute(0).second(0),
  );
  const [taskPriority, setTaskPriority] = useState<Priority>('medium');
  const [deleteTarget, setDeleteTarget] = useState<PlanBlockView | null>(null);
  const [adjustTarget, setAdjustTarget] = useState<UnscheduledTask | null>(null);
  const [adjustHours, setAdjustHours] = useState(5);
  const [traceStep, setTraceStep] = useState(-1);
  const [traceRunning, setTraceRunning] = useState(false);
  const [traceError, setTraceError] = useState(false);
  const traceTimers = useRef<number[]>([]);

  useEffect(() => {
    const timers = traceTimers.current;
    return () => {
      timers.forEach((timer) => window.clearTimeout(timer));
    };
  }, []);

  const plan = useMemo(
    () => adaptPlanResponse(response, blockOverrides),
    [response, blockOverrides],
  );
  const selected =
    plan.blocks.find((block) => block.key === selectedKey) ?? null;

  const navigate = (next: View) => {
    setView(next);
    window.history.replaceState(null, '', next === 'workspace' ? '#workspace' : '#');
  };

  const startTrace = () => {
    traceTimers.current.forEach((timer) => window.clearTimeout(timer));
    traceTimers.current = [];
    setTraceStep(0);
    setTraceRunning(true);
    setTraceError(false);

    [1, 2, 3, 4].forEach((step) => {
      const timer = window.setTimeout(() => {
        setTraceStep(step);
        if (step === 4) {
          setTraceRunning(false);
        }
      }, step * 1000);
      traceTimers.current.push(timer);
    });
  };

  const send = async (
    text: string,
    options?: { appendUser?: boolean; bypassError?: boolean },
  ) => {
    const trimmed = text.trim();
    if (!trimmed || pending) {
      return;
    }

    if (options?.appendUser !== false) {
      setMessages((previous) => [
        ...previous,
        { id: `u-${Date.now()}`, role: 'user', text: trimmed },
      ]);
    }

    startTrace();
    setPending(true);
    setApiError(null);

    try {
      const nextResponse =
        mode === 'real'
          ? await requestRealPlan(trimmed)
          : await generatePlan({
              text: trimmed,
              current: response,
              bypassError: options?.bypassError,
            });

      const previousKeys = new Set(plan.blocks.map((block) => block.key));
      const nextPlan = adaptPlanResponse(nextResponse, blockOverrides);
      const newBlock = nextPlan.blocks.find(
        (block) => !previousKeys.has(block.key),
      );

      setResponse(nextResponse);
      setMessages((previous) => [
        ...previous,
        {
          id: `a-${Date.now()}`,
          role: 'agent',
          text: nextResponse.assistant_message,
        },
      ]);
      if (newBlock) {
        setSelectedKey(newBlock.key);
      }
      setConfirmed(false);
      setNotice('');
      setLastFailedText(null);
      setTraceError(false);
    } catch (error) {
      traceTimers.current.forEach((timer) => window.clearTimeout(timer));
      traceTimers.current = [];
      setTraceRunning(false);
      setTraceError(true);
      setTraceStep((previous) => Math.max(previous, 3));
      const message =
        error instanceof MockApiError || error instanceof RealPlanApiError
          ? error.message
          : '网络开小差了：请求没有成功，请稍后重试。';
      setApiError(message);
      setLastFailedText(trimmed);
      setMessages((previous) => [
        ...previous,
        {
          id: `a-${Date.now()}`,
          role: 'agent',
          text: message,
          isError: true,
        },
      ]);
    } finally {
      setPending(false);
    }
  };

  const retryLastRequest = () => {
    if (lastFailedText) {
      void send(lastFailedText, { appendUser: false, bypassError: true });
    }
  };

  const handleSelect = (block: PlanBlockView) => {
    setSelectedKey(block.key);
  };

  const handleModeChange = (next: PlanMode) => {
    setMode(next);
    setApiError(null);
    setLastFailedText(null);
    setNotice(
      next === 'real'
        ? '已切换到真实模式：下次发送会请求后端适配层 /api/plan。'
        : '已切换到 Mock 模式：使用本地模拟响应。',
    );
  };

  const resetTaskForm = () => {
    setTaskName('');
    setTaskDateTime(dayjs().add(1, 'hour').minute(0).second(0));
    setTaskPriority('medium');
  };

  const handleAddTask = () => {
    const title = taskName.trim();
    if (!title) {
      return;
    }

    const date = taskDateTime.format('YYYY-MM-DD');
    const timeRange = makeTimeRange(taskDateTime.format('HH:mm'));
    const taskId = nextTaskId(response.tasks);
    const key = `${taskId}#${date}#${timeRange.start}`;
    const task: Task = {
      task_id: taskId,
      title,
      deadline: `${date}T${timeRange.end}:00+08:00`,
      priority: taskPriority,
      estimated_minutes: 60,
      constraint_type:
        taskPriority === 'high' || taskPriority === 'urgent' ? 'hard' : 'soft',
      dependencies: [],
      assumed: false,
    };
    const block: ScheduleBlock = {
      task_id: taskId,
      date,
      start_time: timeRange.start,
      end_time: timeRange.end,
      reason: '用户手动新增任务',
      evidence: ['手动新增'],
      confidence: 'high',
    };

    setResponse((previous) => ({
      ...previous,
      tasks: [...previous.tasks, task],
      schedule_draft: [...previous.schedule_draft, block],
      validation_result: {
        status: 'not_run',
        reason: '手动新增任务后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    }));
    setBlockOverrides((previous) => ({
      ...previous,
      [key]: { status: 'todo' },
    }));
    setSelectedKey(key);
    setAddTaskOpen(false);
    setConfirmed(false);
    setNotice(`已新增任务「${title}」：${date} ${timeRange.start}–${timeRange.end}`);
    resetTaskForm();
  };

  const handleToggleComplete = (block: PlanBlockView) => {
    const nextStatus = block.status === 'done' ? 'todo' : 'done';
    setBlockOverrides((previous) => ({
      ...previous,
      [block.key]: {
        ...previous[block.key],
        status: nextStatus,
      },
    }));
    setResponse((previous) => ({
      ...previous,
      validation_result: {
        status: 'not_run',
        reason: '任务状态变更后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    }));
    setConfirmed(false);
    setNotice(
      `已${nextStatus === 'done' ? '完成' : '恢复'}任务「${block.taskTitle}」`,
    );
  };

  const confirmDeleteTask = () => {
    if (!deleteTarget) {
      return;
    }

    const { task_id: taskId, taskTitle } = deleteTarget;
    const removedKeys = plan.blocks
      .filter((block) => block.task_id === taskId)
      .map((block) => block.key);
    const remainingBlocks = plan.blocks.filter(
      (block) => block.task_id !== taskId,
    );

    setResponse((previous) => ({
      ...previous,
      tasks: previous.tasks.filter((task) => task.task_id !== taskId),
      schedule_draft: previous.schedule_draft.filter(
        (block) => block.task_id !== taskId,
      ),
      unscheduled: previous.unscheduled.filter(
        (item) => item.task_id !== taskId,
      ),
      validation_result: {
        status: 'not_run',
        reason: '删除任务后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    }));
    setBlockOverrides((previous) => {
      const next = { ...previous };
      removedKeys.forEach((key) => {
        delete next[key];
      });
      return next;
    });
    if (selectedKey?.startsWith(`${taskId}#`)) {
      setSelectedKey(remainingBlocks[0]?.key ?? null);
    }
    setDeleteTarget(null);
    setConfirmed(false);
    setNotice(`已删除任务「${taskTitle}」及其全部计划块。`);
  };

  const handleOpenAdjust = (item?: UnscheduledTask) => {
    const target = item ?? plan.unscheduledTasks[0];
    if (!target) {
      return;
    }
    setAdjustTarget(target);
    const remainingHours = (target.remaining_minutes ?? 300) / 60;
    setAdjustHours(Math.min(5, Math.max(1, Number(remainingHours.toFixed(1)))));
  };

  const handleApplyAdjust = () => {
    if (!adjustTarget || adjustHours <= 0) {
      return;
    }

    const task = response.tasks.find(
      (item) => item.task_id === adjustTarget.task_id,
    );
    if (!task) {
      return;
    }

    const minutes = Math.max(30, Math.round(adjustHours * 60));
    const date = task.deadline.slice(0, 10) || plan.today;
    const start = '09:00';
    const end = toClock(Math.min(toMinutes(start) + minutes, 23 * 60 + 30));
    const key = `${task.task_id}#${date}#${start}`;
    const block: ScheduleBlock = {
      task_id: task.task_id,
      date,
      start_time: start,
      end_time: end,
      reason: `用户将未排任务缩短为 ${adjustHours} 小时，并重新排入 ${date}。`,
      evidence: ['用户调整', 'Mock 重排'],
      confidence: 'high',
    };

    setResponse((previous) => ({
      ...previous,
      tasks: previous.tasks.map((item) =>
        item.task_id === task.task_id
          ? { ...item, estimated_minutes: minutes }
          : item,
      ),
      schedule_draft: [
        ...previous.schedule_draft.filter(
          (item) => item.task_id !== task.task_id,
        ),
        block,
      ],
      unscheduled: previous.unscheduled.filter(
        (item) => item.task_id !== task.task_id,
      ),
      validation_result: {
        status: 'not_run',
        reason: '调整任务后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    }));
    setBlockOverrides((previous) => ({
      ...previous,
      [key]: { status: 'todo' },
    }));
    setSelectedKey(key);
    setAdjustTarget(null);
    setConfirmed(false);
    setNotice(
      `已调整「${task.title}」为 ${adjustHours} 小时，并重新排入 ${date} ${start}–${end}。`,
    );
  };

  const statusText = validationLabel[plan.validationStatus];
  const unplacedCount = plan.unscheduledTasks.length;
  const unplacedTitles = plan.unscheduledTasks
    .map(
      (item) =>
        plan.tasks.find((task) => task.task_id === item.task_id)?.title ??
        item.task_title ??
        item.title ??
        item.task_id,
    )
    .slice(0, 3)
    .join('、');

  return (
    <div className="app-shell">
      <AppHeader view={view} mode={mode} onNavigate={navigate} />

      {view === 'home' ? (
        <LandingPage
          onStart={() => navigate('workspace')}
          onPickPrompt={(prompt) => {
            navigate('workspace');
            void send(prompt);
          }}
        />
      ) : (
        <main className="workspace">
          <div className="workspace-top">
            <div className="workspace-title">
              <p className="eyebrow">WEEK · 2026</p>
              <h1>
                本周计划
                <span className="week-range">{plan.rangeLabel}</span>
              </h1>
              <p className="workspace-sub">
                {confirmed
                  ? `计划已确认 · ${statusText} · 所有理由来自契约字段`
                  : `待确认 · ${statusText} · 所有理由来自契约字段`}
              </p>
            </div>

            <div className="workspace-stats" aria-label="本周概览">
              <div className="stat">
                <strong>{plan.stats.taskCount}</strong>
                <span>任务</span>
              </div>
              <div className="stat">
                <strong>{plan.stats.blockCount}</strong>
                <span>计划块</span>
              </div>
              <div className="stat">
                <strong>{plan.stats.scheduledHours}h</strong>
                <span>已排时长</span>
              </div>
              <div className={`stat ${unplacedCount > 0 ? 'is-warn' : 'is-ok'}`}>
                <strong>{unplacedCount}</strong>
                <span>未排任务</span>
              </div>
            </div>

            <div className="workspace-actions">
              <Segmented
                className="mode-switch"
                size="small"
                value={mode}
                options={[
                  { label: 'Mock', value: 'mock' },
                  { label: '真实', value: 'real' },
                ]}
                onChange={(value) => handleModeChange(value as PlanMode)}
              />
              <Button
                icon={<UnorderedListOutlined />}
                onClick={() => setTaskListOpen(true)}
              >
                任务列表 ({plan.tasks.length})
              </Button>
              <Button
                icon={<ReloadOutlined />}
                onClick={() =>
                  setNotice(
                    mode === 'mock'
                      ? 'Mock 模式：重新生成应由后端适配层触发，前端不伪造新计划或校验结果。'
                      : '真实模式：请重新发送需求，由后端适配层重新生成计划。',
                  )
                }
              >
                重新生成
              </Button>
              <Button
                type="primary"
                icon={<CheckOutlined />}
                disabled={confirmed}
                onClick={() => {
                  setConfirmed(true);
                  traceTimers.current.forEach((timer) =>
                    window.clearTimeout(timer),
                  );
                  traceTimers.current = [];
                  setTraceStep(4);
                  setTraceRunning(false);
                  setNotice(
                    `已确认计划：${plan.stats.taskCount} 个任务 / ${plan.stats.blockCount} 个计划块${
                      unplacedCount > 0 ? `，仍有 ${unplacedCount} 个未排任务` : ''
                    }。前端未写入真实日历。`,
                  );
                }}
              >
                {confirmed ? '已确认' : '确认写入'}
              </Button>
            </div>
          </div>

          {notice && (
            <div className="notice-bar" role="status">
              <CheckOutlined />
              <span className="notice-text">{notice}</span>
              <button
                type="button"
                className="notice-close"
                onClick={() => setNotice('')}
                aria-label="关闭提示"
              >
                <CloseOutlined />
              </button>
            </div>
          )}

          {apiError && (
            <div className="api-error-bar" role="alert">
              <WarningOutlined />
              <span className="api-error-text">{apiError}</span>
              {lastFailedText && (
                <Button size="small" onClick={retryLastRequest}>
                  重试
                </Button>
              )}
              <button
                type="button"
                className="notice-close"
                onClick={() => {
                  setApiError(null);
                  setLastFailedText(null);
                }}
                aria-label="关闭错误提示"
              >
                <CloseOutlined />
              </button>
            </div>
          )}

          {unplacedCount > 0 && !confirmed && (
            <div className="confirm-bar" role="status">
              <WarningOutlined />
              <span>
                计划中有 {unplacedCount} 个未排任务（{unplacedTitles}）。请调整计划解决未排项，
                或在顶部点击“确认写入”保留未排任务后继续。
              </span>
              <div className="confirm-actions">
                <Button
                  size="small"
                  onClick={() => handleOpenAdjust(plan.unscheduledTasks[0])}
                >
                  调整计划
                </Button>
              </div>
            </div>
          )}

          <AgentTrace
            activeStep={traceStep}
            running={traceRunning}
            validationStatus={plan.validationStatus}
            needConfirmation={plan.needConfirmation}
            hasError={traceError}
            confirmed={confirmed}
          />

          {plan.unscheduledTasks.length > 0 && (
            <section className="unscheduled-inline" aria-label="未排任务">
              <div className="unscheduled-inline-head">
                <span>未排任务（unscheduled）</span>
                <div className="unscheduled-inline-head-right">
                  <strong>{plan.unscheduledTasks.length}</strong>
                  <Button
                    size="small"
                    onClick={() => handleOpenAdjust(plan.unscheduledTasks[0])}
                  >
                    调整计划
                  </Button>
                </div>
              </div>
              <ul>
                {plan.unscheduledTasks.map((item) => {
                  const itemTask = plan.tasks.find(
                    (task) => task.task_id === item.task_id,
                  );
                  return (
                    <li key={item.task_id}>
                      <div className="unscheduled-inline-title">
                        <strong>
                          {itemTask?.title ??
                            item.task_title ??
                            item.title ??
                            item.task_id}
                        </strong>
                        <span>{item.reason_code ?? 'UNSCHEDULED'}</span>
                      </div>
                      {item.reason && <p>{item.reason}</p>}
                      {item.options && item.options.length > 0 && (
                        <p>建议：{item.options.join(' / ')}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          <div className="workspace-grid">
            <ChatPanel
              messages={messages}
              questions={response.clarifying_questions}
              pending={pending}
              onSend={(text) => void send(text)}
              onRetry={lastFailedText ? retryLastRequest : undefined}
            />
            <WeekPlanBoard
              days={plan.days}
              today={plan.today}
              selectedKey={selectedKey}
              onSelect={handleSelect}
              onAddTask={() => setAddTaskOpen(true)}
              onToggleComplete={handleToggleComplete}
              onDelete={setDeleteTarget}
            />
            <ExplanationPanel
              block={selected}
              tasks={plan.tasks}
              validation={plan.validation}
              validationStatus={plan.validationStatus}
              unscheduledTasks={plan.unscheduledTasks}
              needConfirmation={plan.needConfirmation}
            />
          </div>

          <TaskListDrawer
            open={taskListOpen}
            onClose={() => setTaskListOpen(false)}
            tasks={plan.tasks}
            unscheduledTasks={plan.unscheduledTasks}
          />

          <p className="workspace-foot">
            织时 WeaveTime · 契约 v1（snake_case）· 当前模式：{mode === 'mock' ? 'Mock' : '真实（/api/plan）'} ·
            前端不直接调用 /v1/schedule 或 /v1/validate。
          </p>
        </main>
      )}

      <Modal
        title="新增任务"
        open={addTaskOpen}
        onCancel={() => {
          setAddTaskOpen(false);
          resetTaskForm();
        }}
        onOk={handleAddTask}
        okText="添加任务"
        cancelText="取消"
        okButtonProps={{ disabled: !taskName.trim() }}
      >
        <div className="task-form">
          <label>
            <span>任务名</span>
            <Input
              value={taskName}
              onChange={(event) => setTaskName(event.target.value)}
              placeholder="例：整理比赛材料"
              maxLength={30}
            />
          </label>
          <label>
            <span>日期时间</span>
            <DatePicker
              value={taskDateTime}
              onChange={(value) => {
                if (value) {
                  setTaskDateTime(value);
                }
              }}
              showTime={{ format: 'HH:mm' }}
              format="YYYY-MM-DD HH:mm"
              allowClear={false}
              style={{ width: '100%' }}
            />
          </label>
          <label>
            <span>优先级</span>
            <Select
              value={taskPriority}
              onChange={(value: Priority) => setTaskPriority(value)}
              options={[
                { value: 'low', label: '低' },
                { value: 'medium', label: '中' },
                { value: 'high', label: '高' },
                { value: 'urgent', label: '紧急' },
              ]}
              style={{ width: '100%' }}
            />
          </label>
        </div>
      </Modal>

      <Modal
        title="删除任务"
        open={Boolean(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
        onOk={confirmDeleteTask}
        okText="确认删除"
        cancelText="取消"
        okButtonProps={{ danger: true }}
      >
        <p className="delete-confirm-text">
          确定删除任务「{deleteTarget?.taskTitle}」吗？该任务的全部计划块会一起移除。
        </p>
      </Modal>

      <Modal
        title="调整计划"
        open={Boolean(adjustTarget)}
        onCancel={() => setAdjustTarget(null)}
        onOk={handleApplyAdjust}
        okText="应用并重新排入"
        cancelText="取消"
        okButtonProps={{ disabled: adjustHours <= 0 }}
      >
        <div className="task-form">
          <p className="adjust-summary">
            未排任务：
            {plan.tasks.find((task) => task.task_id === adjustTarget?.task_id)
              ?.title ??
              adjustTarget?.task_title ??
              adjustTarget?.task_id}
          </p>
          <p className="adjust-summary">
            当前剩余：{adjustTarget?.remaining_minutes ?? 0} 分钟
          </p>
          <label>
            <span>调整为（小时）</span>
            <InputNumber
              min={0.5}
              max={20}
              step={0.5}
              value={adjustHours}
              onChange={(value) => setAdjustHours(value ?? 0)}
              style={{ width: '100%' }}
            />
          </label>
          <p className="adjust-hint">
            点击“应用并重新排入”后，该任务会按新时长生成一个计划块，并从 unscheduled 中移除。
          </p>
        </div>
      </Modal>
    </div>
  );
}
