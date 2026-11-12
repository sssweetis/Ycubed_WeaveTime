import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, DatePicker, Drawer, Input, InputNumber, Modal, Select } from 'antd';
import dayjs from 'dayjs';
import type { Dayjs } from 'dayjs';
import {
  CalendarOutlined,
  CheckOutlined,
  CloseOutlined,
  MenuOutlined,
  ReloadOutlined,
  UnorderedListOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import ChatSidebar from './components/ChatSidebar';
import WelcomeScreen from './components/WelcomeScreen';
import ChatPanel from './components/ChatPanel';
import WeekPlanBoard from './components/WeekPlanBoard';
import ExplanationPanel from './components/ExplanationPanel';
import TaskListDrawer from './components/TaskListDrawer';
import AgentTrace from './components/AgentTrace';
import { MockApiError, generatePlan } from './api/mockPlanApi';
import { RealPlanApiError, requestRealPlan } from './api/realPlanApi';
import { adaptPlanResponse } from './api/contractAdapter';
import {
  demoPlanResponse,
  mockConversations,
} from './data/mockData';
import type { MockConversation } from './data/mockData';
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

/** 与 Mock API 的模拟错误触发词保持一致，用于区分“真实请求”和“模拟报错”。 */
const simulatedErrorPattern = /模拟报错|网络错误|断网|error|fail|超时|timeout/i;

const STORAGE_KEYS = {
  plan: 'weavetime.plan.v1',
  conversations: 'weavetime.conversations.v1',
  mode: 'weavetime.mode.v1',
};

const emptyPlanResponse: PlanResponse = {
  ...demoPlanResponse,
  assistant_message: '',
  clarifying_questions: [],
  tasks: [],
  schedule_draft: [],
  unscheduled: [],
  validation_result: {
    status: 'not_run',
    reason: '尚未生成计划',
    errors: [],
    warnings: [],
  },
  need_confirmation: false,
};

function readStoredPlan(): PlanResponse | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEYS.plan);
    if (!raw) return null;
    const value = JSON.parse(raw) as PlanResponse;
    if (!Array.isArray(value.tasks) || !Array.isArray(value.schedule_draft)) return null;
    return {
      ...value,
      tasks: value.tasks.map((task) =>
        typeof task.title === 'string' && (task.title.length > 16 || /\*/.test(task.title))
          ? { ...task, title: conversationTitle(task.title) }
          : task,
      ),
    };
  } catch {
    return null;
  }
}

function readStoredConversations(): MockConversation[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEYS.conversations);
    if (!raw) return mockConversations;
    const value = JSON.parse(raw) as MockConversation[];
    if (!Array.isArray(value) || value.length === 0) return mockConversations;
    return value.map((conversation) =>
      conversation.title.length > 16
        ? { ...conversation, title: conversationTitle(conversation.title) }
        : conversation,
    );
  } catch {
    return mockConversations;
  }
}

function conversationTitle(text: string): string {
  let value = text.replace(/\*+/g, '').replace(/\s+/g, ' ').trim();
  value = value.replace(/^(?:可以|好的|行|嗯|下面|以下|再给|给我|请|帮我|一份|一个|[。，,：:\s])+/, '').trim();
  value = value.replace(/20\d{2}\s*[年./-]\s*\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?/g, '');
  value = value.replace(/\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?/g, '');
  value = value.replace(/(?:下)?(?:周|星期)[一二三四五六日天]/g, '');
  value = value.replace(/\d{1,2}\s*[:：]\s*\d{2}|\d{1,2}\s*[点時时](?:\d{1,2}分?)?/g, '');
  value = value.replace(/\d+(?:\.\d+)?\s*个?\s*小时|\d+\s*分钟|半小时|预计|大概/g, '');
  if (/虚构示例/.test(value)) return '虚构示例';
  value = value.replace(/^(以下信息均为|信息均为)/, '').trim();
  const first = value.split(/[。！？!?；;，,\n]/)[0].trim().replace(/^去/, '');
  const keywords = ['西安交通大学观光', '比赛材料', '竞赛申报', '正式公文', '公文', '模板', '会议', '开会', '报告', '作业', '复习', '观光', '旅行', '项目', '计划', '活动'];
  const keyword = keywords.find((item) => value.includes(item));
  const result = keyword ?? first;
  return result.length > 12 ? `${result.slice(0, 12)}…` : result || '新的日程对话';
}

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
  const [view, setView] = useState<View>('home');
  const [response, setResponse] = useState<PlanResponse>(() => readStoredPlan() ?? demoPlanResponse);
  const [hasUserPlan, setHasUserPlan] = useState<boolean>(() => readStoredPlan() !== null);
  const [conversations, setConversations] = useState<MockConversation[]>(() => readStoredConversations());
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    null,
  );
  const [selectedKey, setSelectedKey] = useState<string | null>(
    () => adaptPlanResponse(demoPlanResponse, mockBlockState).selectedDefaultKey,
  );
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);
  const [mode, setMode] = useState<PlanMode>(() =>
    window.localStorage.getItem(STORAGE_KEYS.mode) === 'real' ? 'real' : 'mock',
  );
  const [taskListOpen, setTaskListOpen] = useState(false);
  const [planDrawerOpen, setPlanDrawerOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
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

  useEffect(() => {
    window.localStorage.setItem(STORAGE_KEYS.conversations, JSON.stringify(conversations));
  }, [conversations]);

  useEffect(() => {
    window.localStorage.setItem(STORAGE_KEYS.mode, mode);
  }, [mode]);

  useEffect(() => {
    if (!hasUserPlan) return;
    window.localStorage.setItem(STORAGE_KEYS.plan, JSON.stringify(response));
  }, [response, hasUserPlan]);

  useEffect(() => {
    if (!activeConversationId) return;
    setConversations((previous) =>
      previous.map((conversation) =>
        conversation.id === activeConversationId
          ? {
              ...conversation,
              messages,
              preview: messages[messages.length - 1]?.text.slice(0, 42) ?? conversation.preview,
            }
          : conversation,
      ),
    );
  }, [messages, activeConversationId]);

  const createConversation = (seed: string): string => {
    const id = `c-${Date.now()}`;
    const conversation: MockConversation = {
      id,
      title: conversationTitle(seed),
      preview: '',
      time: '今天',
      messages: [],
    };
    setConversations((previous) => [conversation, ...previous]);
    setActiveConversationId(id);
    return id;
  };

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

  const startTrace = (requestDriven = false) => {
    traceTimers.current.forEach((timer) => window.clearTimeout(timer));
    traceTimers.current = [];
    setTraceStep(0);
    setTraceRunning(true);
    setTraceError(false);

    // 真实模式由请求生命周期驱动：等待期间最多停在“校验”，返回后再进入“等待确认”。
    const steps = requestDriven ? [1, 2, 3] : [1, 2, 3, 4];
    steps.forEach((step) => {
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
    options?: {
      appendUser?: boolean;
      bypassError?: boolean;
      baseResponse?: PlanResponse;
    },
  ) => {
    const trimmed = text.trim();
    if (!trimmed || pending) {
      return;
    }

    if (!activeConversationId) {
      createConversation(trimmed);
    }

    if (options?.appendUser !== false) {
      setMessages((previous) => [
        ...previous,
        { id: `u-${Date.now()}`, role: 'user', text: trimmed },
      ]);
    }

    startTrace(mode === 'real');
    setPending(true);
    setApiError(null);

    // 新一轮请求开始后，上一轮的追问立即失效，避免错误态下旧问题再次弹出。
    setResponse((previous) =>
      previous.clarifying_questions.length > 0
        ? { ...previous, clarifying_questions: [] }
        : previous,
    );

    const currentResponse = options?.baseResponse ?? response;
    const currentPlan = adaptPlanResponse(currentResponse, blockOverrides);

    try {
      const nextResponse =
        mode === 'real'
          ? await requestRealPlan(trimmed, currentResponse.tasks ?? [])
          : await generatePlan({
              text: trimmed,
              current: currentResponse,
              bypassError: options?.bypassError,
            });

      const previousKeys = new Set(
        currentPlan.blocks.map((block) => block.key),
      );
      const nextPlan = adaptPlanResponse(nextResponse, blockOverrides);
      const newBlock = nextPlan.blocks.find(
        (block) => !previousKeys.has(block.key),
      );

      setResponse(nextResponse);
      setHasUserPlan(true);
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
      if (nextPlan.validationStatus === 'fail') {
        traceTimers.current.forEach((timer) => window.clearTimeout(timer));
        traceTimers.current = [];
        setTraceStep(3);
        setTraceRunning(false);
      } else if (mode === 'real') {
        traceTimers.current.forEach((timer) => window.clearTimeout(timer));
        traceTimers.current = [];
        setTraceStep(4);
        setTraceRunning(false);
      }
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
      // 错误态只展示错误本身，不保留上一轮追问。
      setResponse((previous) => ({
        ...previous,
        clarifying_questions: [],
      }));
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
    if (!lastFailedText) {
      return;
    }

    // 模拟错误不是真实需求：重试时只恢复页面，不拿“模拟报错”去生成计划或追问。
    if (simulatedErrorPattern.test(lastFailedText)) {
      setApiError(null);
      setLastFailedText(null);
      setTraceError(false);
      setTraceStep(-1);
      setTraceRunning(false);
      setResponse((previous) => ({
        ...previous,
        clarifying_questions: [],
      }));
      setMessages((previous) => {
        const next = [...previous];
        if (next[next.length - 1]?.isError) {
          next.pop();
          const lastUser = next[next.length - 1];
          if (lastUser?.role === 'user' && lastUser.text === lastFailedText) {
            next.pop();
          }
        }
        return next;
      });
      setNotice('已清除模拟错误，请继续输入真实需求。');
      return;
    }

    void send(lastFailedText, { appendUser: false, bypassError: true });
  };

  const handleSelect = (block: PlanBlockView) => {
    setSelectedKey(block.key);
  };

  const resetConversationState = () => {
    traceTimers.current.forEach((timer) => window.clearTimeout(timer));
    traceTimers.current = [];
    setSelectedKey(plan.blocks[0]?.key ?? null);
    setConfirmed(false);
    setTraceStep(-1);
    setTraceRunning(false);
    setTraceError(false);
    setApiError(null);
    setLastFailedText(null);
    setNotice('');
    setTaskListOpen(false);
    setAddTaskOpen(false);
    setDeleteTarget(null);
    setAdjustTarget(null);
    setPlanDrawerOpen(false);
    setMobileNavOpen(false);
  };

  const handleNewChat = () => {
    resetConversationState();
    setMessages([]);
    setActiveConversationId(null);
    navigate('home');
  };

  const handleSelectConversation = (conversation: MockConversation) => {
    resetConversationState();
    setMessages(conversation.messages);
    setActiveConversationId(conversation.id);
    navigate('workspace');
    setNotice(`已载入 Mock 历史对话：${conversation.title}`);
  };

  const handleWelcomeSend = (text: string) => {
    resetConversationState();
    setMessages([]);
    setActiveConversationId(null);
    navigate('workspace');
    void send(text, { baseResponse: hasUserPlan ? response : emptyPlanResponse });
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

  const chatStarted = view === 'workspace';
  const activeConversation = conversations.find(
    (item) => item.id === activeConversationId,
  );

  const confirmPlan = () => {
    setConfirmed(true);
    traceTimers.current.forEach((timer) => window.clearTimeout(timer));
    traceTimers.current = [];
    setTraceStep(4);
    setTraceRunning(false);
    setNotice(
      `已确认计划：${plan.stats.taskCount} 个任务 / ${plan.stats.blockCount} 个计划块${
        unplacedCount > 0 ? `，仍有 ${unplacedCount} 个未排任务` : ''
      }。前端未写入真实日历。`,
    );
  };

  return (
    <div className="app-shell">
      <ChatSidebar
        conversations={conversations}
        activeId={activeConversationId}
        mode={mode}
        onModeChange={handleModeChange}
        onNewChat={handleNewChat}
        onSelect={handleSelectConversation}
      />

      <div className="app-main">
        <header className={`chat-topbar${chatStarted ? '' : ' is-welcome'}`}>
          <div className="chat-topbar-title">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileNavOpen(true)}
              aria-label="打开导航"
            >
              <MenuOutlined />
            </button>
            {chatStarted && <span className="chat-topbar-dot" />}
            <strong>
              {chatStarted ? activeConversation?.title ?? '新的日程对话' : '织时 WeaveTime'}
            </strong>
            {chatStarted && (
              <span className="chat-topbar-tag">
                {mode === 'mock' ? 'Mock 演示' : '真实后端 /api/plan'}
              </span>
            )}
          </div>

          {chatStarted && (
            <div className="chat-topbar-actions">
              <Button
                icon={<CalendarOutlined />}
                className="plan-toggle"
                onClick={() => setPlanDrawerOpen(true)}
                aria-label="查看本周计划"
              >
                本周计划
                <span className="plan-toggle-badge">{plan.stats.blockCount}</span>
              </Button>
              <Button
                icon={<UnorderedListOutlined />}
                onClick={() => setTaskListOpen(true)}
                aria-label="查看任务列表"
              >
                任务 ({plan.tasks.length})
              </Button>
            </div>
          )}
        </header>

        <div className={`chat-stage ${chatStarted ? 'is-chat' : 'is-welcome'}`}>
          {!chatStarted ? (
            <WelcomeScreen onSend={handleWelcomeSend} />
          ) : (
            <div className="chat-stage-inner">
              <AgentTrace
                activeStep={traceStep}
                running={traceRunning}
                validationStatus={plan.validationStatus}
                needConfirmation={plan.needConfirmation}
                hasError={traceError}
                confirmed={confirmed}
              />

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
                    计划中有 {unplacedCount} 个未排任务（{unplacedTitles}）。
                    可以调整任务时长重新排入，或先保留未排项继续。
                  </span>
                  <div className="confirm-actions">
                    <Button
                      size="small"
                      onClick={() => handleOpenAdjust(plan.unscheduledTasks[0])}
                    >
                      调整计划
                    </Button>
                    <Button size="small" onClick={() => setPlanDrawerOpen(true)}>
                      查看计划
                    </Button>
                  </div>
                </div>
              )}

              <ChatPanel
                messages={messages}
                questions={response.clarifying_questions}
                pending={pending}
                planSummary={{
                  rangeLabel: plan.rangeLabel,
                  taskCount: plan.stats.taskCount,
                  blockCount: plan.stats.blockCount,
                  unscheduledCount: unplacedCount,
                  validationText: statusText,
                  confirmed,
                }}
                onOpenPlan={() => setPlanDrawerOpen(true)}
                onSend={(text) => void send(text)}
                onRetry={lastFailedText ? retryLastRequest : undefined}
              />

              <p className="chat-stage-foot">
                织时 WeaveTime · 契约 v1（snake_case）· 当前模式：
                {mode === 'mock' ? 'Mock' : '真实（/api/plan）'} ·
                前端不直接调用 /v1/schedule 或 /v1/validate。
              </p>
            </div>
          )}
        </div>
      </div>

      <Drawer
        placement="right"
        size="min(1240px, 94vw)"
        open={planDrawerOpen}
        onClose={() => setPlanDrawerOpen(false)}
        className="plan-drawer"
        rootClassName="plan-drawer-root"
        title={
          <div className="plan-drawer-title">
            <span>本周计划</span>
            <em>{plan.rangeLabel}</em>
            <span className={`plan-drawer-state${unplacedCount > 0 ? ' is-warn' : ''}`}>
              {confirmed ? '已确认' : '待确认'} · {statusText}
              {unplacedCount > 0 ? ` · 未排 ${unplacedCount}` : ''}
            </span>
          </div>
        }
        styles={{ body: { padding: '16px 20px 24px' } }}
      >
        <div className="plan-drawer-body">
          <div className="workspace-actions plan-drawer-actions">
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
                confirmPlan();
                setPlanDrawerOpen(false);
              }}
            >
              {confirmed ? '已确认' : '确认写入'}
            </Button>
          </div>

          {unplacedCount > 0 && (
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

          <div className="plan-drawer-grid">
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
        </div>
      </Drawer>

      <Drawer
        placement="left"
        size="min(300px, 86vw)"
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        className="mobile-nav-drawer"
        closable={false}
        styles={{ body: { padding: 0 } }}
      >
        <ChatSidebar
          variant="mobile"
          conversations={conversations}
          activeId={activeConversationId}
          mode={mode}
          onModeChange={handleModeChange}
          onNewChat={handleNewChat}
          onSelect={(conversation) => {
            handleSelectConversation(conversation);
            setMobileNavOpen(false);
          }}
        />
      </Drawer>

      <TaskListDrawer
        open={taskListOpen}
        onClose={() => setTaskListOpen(false)}
        tasks={plan.tasks}
        unscheduledTasks={plan.unscheduledTasks}
      />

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
