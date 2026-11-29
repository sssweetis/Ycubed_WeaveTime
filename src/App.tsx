import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, DatePicker, Drawer, Input, InputNumber, Modal, Select, message as antdMessage } from 'antd';
import dayjs from 'dayjs';
import type { Dayjs } from 'dayjs';
import {
  CalendarOutlined,
  CheckOutlined,
  CloseOutlined,
  DeleteOutlined,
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
import ProfileModal from './components/ProfileModal';
import { MockApiError, generatePlan } from './api/mockPlanApi';
import {
  RealPlanApiError,
  confirmChatProposal,
  createCalendarTask,
  deleteCalendarTask,
  fetchCapabilities,
  fetchPlanState,
  regenerateChat,
  requestChat,
  updateCalendarTask,
} from './api/realPlanApi';
import type { AttachmentCapability, ChatTurnResult } from './api/realPlanApi';
import { adaptPlanResponse, getBlockKey } from './api/contractAdapter';
import {
  demoPlanResponse,
  mockConversations,
} from './data/mockData';
import type { MockConversation } from './data/mockData';
import { loadProfile, saveProfile } from './data/profileStore';
import type { UserProfile } from './data/profileStore';
import {
  loadConversations,
  loadHiddenConversationIds,
  loadPinnedConversationIds,
  saveConversations,
  saveHiddenConversationIds,
  savePinnedConversationIds,
} from './data/conversationStore';
import { mockBlockState } from './data/mockCardState';
import {
  friendlyClarification,
  friendlyPlanCopy,
  humanizeAgentText,
  needsFriendlyCopy,
} from './data/chatCopy';
import type {
  BlockOverride,
  ChatMessage,
  ConversationPhase,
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
  not_run: '还没检查',
  pass: '时间没有冲突',
  fail: '还有冲突要调整',
};

const phaseLabel: Record<ConversationPhase, string> = {
  clarification: '澄清中',
  proposal: '方案待确认',
  negotiation: '协商中',
  confirmed: '已确认',
};

const GLOBAL_PLAN_STORAGE_KEY = 'weavetime.globalTasks.v1';
const LEGACY_PLAN_STORAGE_KEY = 'weavetime.userPlan.v1';

function conversationTitle(text: string): string {
  let value = text.replace(/\*+/g, '').replace(/\s+/g, ' ').trim();
  value = value.replace(/^(?:可以|好的|行|嗯|下面|以下|再给|给我|请|帮我|一份|一个|[。，,：:\s])+/, '').trim();
  value = value.replace(/20\d{2}\s*[年./-]\s*\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?/g, '');
  value = value.replace(/\d{1,2}\s*[月./-]\s*\d{1,2}\s*日?/g, '');
  value = value.replace(/[零一二三四五六七八九十]{1,3}\s*月\s*[零一二三四五六七八九十\d]{1,3}\s*[日号]?/g, '');
  value = value.replace(/(?:下)?(?:周|星期)[一二三四五六日天]/g, '');
  value = value.replace(/\d{1,2}\s*[:：]\s*\d{2}|\d{1,2}\s*[点時时](?:\d{1,2}分?)?/g, '');
  value = value.replace(/(?:上午|下午|晚上|傍晚|中午|早上)?\s*[零一二三四五六七八九十\d]{1,3}\s*[点時时](?:[零一二三四五六七八九十\d]{1,3}分?)?/g, '');
  value = value.replace(/\d+(?:\.\d+)?\s*个?\s*小时|\d+\s*分钟|半小时|预计|大概/g, '');
  if (/虚构示例/.test(value)) return '虚构示例';
  value = value.replace(/^(以下信息均为|信息均为)/, '').trim();
  const first = value.split(/[。！？!?；;，,\n]/)[0].trim().replace(/^去/, '');
  const keywords = ['西安交通大学观光', '比赛材料', '竞赛申报', '正式公文', '公文', '模板', '会议', '开会', '报告', '作业', '复习', '观光', '旅行', '项目', '计划', '活动'];
  const keyword = keywords.find((item) => value.includes(item));
  const result = keyword ?? first;
  return result.length > 12 ? `${result.slice(0, 12)}…` : result || '新的日程对话';
}

const emptyPlanResponse: PlanResponse = {
  assistant_message: '',
  clarifying_questions: [],
  tasks: [],
  schedule_draft: [],
  unscheduled: [],
  validation_result: {
    status: 'not_run',
    reason: '尚未请求真实计划。',
    errors: [],
    warnings: [],
  },
  need_confirmation: false,
};

function emptyGlobalPlan(): PlanResponse {
  return {
    ...emptyPlanResponse,
    tasks: [],
    schedule_draft: [],
    unscheduled: [],
    clarifying_questions: [],
  };
}

/** 把已确认方案 upsert 到全局任务清单，按 task_id / block key 去重。 */
function mergeIntoGlobalPlan(
  base: PlanResponse,
  incoming: PlanResponse,
): PlanResponse {
  const taskMap = new Map(base.tasks.map((task) => [task.task_id, task]));
  incoming.tasks.forEach((task) => taskMap.set(task.task_id, task));

  const blockMap = new Map(
    base.schedule_draft.map((block) => [getBlockKey(block), block]),
  );
  incoming.schedule_draft.forEach((block) =>
    blockMap.set(getBlockKey(block), block),
  );

  const unscheduledMap = new Map(
    base.unscheduled.map((item) => [item.task_id, item]),
  );
  incoming.unscheduled.forEach((item) =>
    unscheduledMap.set(item.task_id, item),
  );

  return {
    ...base,
    tasks: [...taskMap.values()],
    schedule_draft: [...blockMap.values()],
    unscheduled: [...unscheduledMap.values()],
    need_confirmation: false,
  };
}

function removeTaskFromPlan(plan: PlanResponse, taskId: string): PlanResponse {
  return {
    ...plan,
    tasks: plan.tasks.filter((task) => task.task_id !== taskId),
    schedule_draft: plan.schedule_draft.filter(
      (block) => block.task_id !== taskId,
    ),
    unscheduled: plan.unscheduled.filter((item) => item.task_id !== taskId),
  };
}

function loadGlobalPlan(): PlanResponse {
  if (typeof window === 'undefined') {
    return emptyGlobalPlan();
  }
  try {
    const raw = window.localStorage.getItem(GLOBAL_PLAN_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as PlanResponse;
      if (Array.isArray(parsed.tasks) && Array.isArray(parsed.schedule_draft)) {
        window.localStorage.removeItem(LEGACY_PLAN_STORAGE_KEY);
        return {
          ...emptyGlobalPlan(),
          ...parsed,
          tasks: parsed.tasks,
          schedule_draft: parsed.schedule_draft,
          unscheduled: Array.isArray(parsed.unscheduled)
            ? parsed.unscheduled
            : [],
        };
      }
    }
  } catch {
    // 缓存损坏时从已确认会话重建。
  }

  // 从已确认会话迁移，忽略未确认草案。
  let merged = emptyGlobalPlan();
  try {
    const conversations = loadConversations();
    conversations
      .filter((conversation) => conversation.confirmed && conversation.response)
      .forEach((conversation) => {
        if (conversation.response) {
          merged = mergeIntoGlobalPlan(merged, conversation.response);
        }
      });
    window.localStorage.removeItem(LEGACY_PLAN_STORAGE_KEY);
  } catch {
    // 忽略迁移失败。
  }
  return merged;
}

/** 与 Mock API 的模拟错误触发词保持一致，用于区分“真实请求”和“模拟报错”。 */
const simulatedErrorPattern = /模拟报错|网络错误|断网|error|fail|超时|timeout/i;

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
  const [response, setResponse] = useState<PlanResponse>(emptyPlanResponse);
  const [globalPlan, setGlobalPlan] = useState<PlanResponse>(() =>
    loadGlobalPlan(),
  );
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    null,
  );
  const [storedConversations, setStoredConversations] = useState<MockConversation[]>(
    () => loadConversations(),
  );
  const [hiddenConversationIds, setHiddenConversationIds] = useState<string[]>(
    () => loadHiddenConversationIds(),
  );
  const [pinnedConversationIds, setPinnedConversationIds] = useState<string[]>(
    () => loadPinnedConversationIds(),
  );
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [profile, setProfile] = useState<UserProfile>(() => loadProfile());
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileDraftNickname, setProfileDraftNickname] = useState('');
  const [profileDraftAvatar, setProfileDraftAvatar] = useState<string | null>(
    null,
  );
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  const [confirmedKeys, setConfirmedKeys] = useState<string[]>([]);
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);
  const [lastSyncedAt, setLastSyncedAt] = useState<number | null>(null);
  const [jumpTarget, setJumpTarget] = useState<{
    date: string;
    key: string;
    nonce: number;
  } | null>(null);
  const [editTarget, setEditTarget] = useState<Task | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editDeadline, setEditDeadline] = useState<Dayjs>(() => dayjs());
  const [editPriority, setEditPriority] = useState<Priority>('medium');
  const [taskMutationPending, setTaskMutationPending] = useState(false);
  const [mode, setMode] = useState<PlanMode>('mock');
  const [planStale, setPlanStale] = useState(false);
  const [chatSessionId, setChatSessionId] = useState<string | null>(null);
  const [proposalId, setProposalId] = useState<string | null>(null);
  const [proposalVersion, setProposalVersion] = useState<number | null>(null);
  const [serverPhase, setServerPhase] = useState<ConversationPhase | null>(
    null,
  );
  const [confirming, setConfirming] = useState(false);
  const [attachmentCapability, setAttachmentCapability] =
    useState<AttachmentCapability | null>(null);
  const [serverToday, setServerToday] = useState<string | null>(null);
  const staleToastRef = useRef(false);
  const [taskListOpen, setTaskListOpen] = useState(false);
  const [planDrawerOpen, setPlanDrawerOpen] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [blockOverrides, setBlockOverrides] = useState<Record<string, BlockOverride>>(
    () => ({}),
  );
  const [addTaskOpen, setAddTaskOpen] = useState(false);
  const [taskName, setTaskName] = useState('');
  const [taskDateTime, setTaskDateTime] = useState<Dayjs>(() =>
    dayjs().add(1, 'hour').minute(0).second(0),
  );
  const [taskPriority, setTaskPriority] = useState<Priority>('medium');
  const [deleteTarget, setDeleteTarget] = useState<{
    task_id: string;
    taskTitle: string;
  } | null>(null);
  const [adjustTarget, setAdjustTarget] = useState<UnscheduledTask | null>(null);
  const [adjustHours, setAdjustHours] = useState(5);
  const [traceStep, setTraceStep] = useState(-1);
  const [traceRunning, setTraceRunning] = useState(false);
  const [traceError, setTraceError] = useState(false);
  const traceTimers = useRef<number[]>([]);
  /** 新建对话时递增，用于丢弃上一轮仍在途中的请求结果。 */
  const requestEpoch = useRef(0);
  /** 新建对话时递增，用于重置输入框与附件状态。 */
  const [composerResetKey, setComposerResetKey] = useState(0);

  useEffect(() => {
    const timers = traceTimers.current;
    return () => {
      timers.forEach((timer) => window.clearTimeout(timer));
    };
  }, []);

  useEffect(() => {
    if (globalPlan.tasks.length > 0) {
      window.localStorage.setItem(
        GLOBAL_PLAN_STORAGE_KEY,
        JSON.stringify(globalPlan),
      );
    } else {
      window.localStorage.removeItem(GLOBAL_PLAN_STORAGE_KEY);
    }
  }, [globalPlan]);

  // 初次加载和重新聚焦都同步 /api/capabilities（含服务端 now）。
  useEffect(() => {
    let alive = true;
    const refresh = () => {
      void fetchCapabilities().then((capability) => {
        if (!alive) {
          return;
        }
        setAttachmentCapability(capability);
        if (capability.today) {
          setServerToday(capability.today);
        }
      });
    };
    refresh();
    window.addEventListener('focus', refresh);
    return () => {
      alive = false;
      window.removeEventListener('focus', refresh);
    };
  }, [mode]);

  const plan = useMemo(
    () => adaptPlanResponse(response, blockOverrides),
    [response, blockOverrides],
  );
  const globalPlanView = useMemo(
    () => adaptPlanResponse(globalPlan, {}),
    [globalPlan],
  );

  // 页面重新获得焦点时刷新计划过期状态，避免使用旧缓存。
  useEffect(() => {
    if (mode !== 'real') {
      return;
    }
    const onFocus = () => {
      const weekStart =
        plan.days[0]?.date ?? serverToday ?? dayjs().format('YYYY-MM-DD');
      void fetchPlanState(weekStart, chatSessionId ?? undefined).then(
        (state) => {
          if (state?.planStale) {
            setPlanStale(true);
          }
        },
      );
    };
    window.addEventListener('focus', onFocus);
    return () => window.removeEventListener('focus', onFocus);
  }, [mode, plan.days, serverToday, chatSessionId]);

  const selected =
    plan.blocks.find((block) => block.key === selectedKey) ?? null;
  const allConfirmed =
    plan.blocks.length > 0 &&
    plan.blocks.every((block) => confirmedKeys.includes(block.key));

  const hasPlan = plan.blocks.length > 0 || plan.tasks.length > 0;
  const lastMessage = messages[messages.length - 1];
  const derivedPhase: ConversationPhase =
    response.clarifying_questions.length > 0
      ? 'clarification'
      : allConfirmed
        ? 'confirmed'
        : hasPlan
          ? pending || lastMessage?.role === 'user'
            ? 'negotiation'
            : 'proposal'
          : 'negotiation';
  const phase: ConversationPhase = serverPhase ?? derivedPhase;

  const visibleConversations = useMemo(() => {
    const hidden = new Set(hiddenConversationIds);
    const stored = storedConversations.filter(
      (conversation) =>
        (conversation.mode ?? 'mock') === mode && !hidden.has(conversation.id),
    );
    if (mode === 'real') {
      return stored;
    }
    const storedIds = new Set(stored.map((conversation) => conversation.id));
    return [
      ...stored,
      ...mockConversations.filter(
        (conversation) =>
          !storedIds.has(conversation.id) && !hidden.has(conversation.id),
      ),
    ];
  }, [storedConversations, hiddenConversationIds, mode]);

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

  const persistConversation = (
    id: string,
    nextMessages: ChatMessage[],
    nextResponse?: PlanResponse,
    allowEmpty = false,
  ) => {
    if (nextMessages.length === 0 && !allowEmpty) {
      return;
    }
    const firstUser = nextMessages.find(
      (message) => message.role === 'user' && !message.isError,
    );
    const lastAgent = [...nextMessages]
      .reverse()
      .find((message) => message.role === 'agent' && !message.isError);

    setStoredConversations((previous) => {
      const existing = previous.find((conversation) => conversation.id === id);
      const item: MockConversation = {
        ...existing,
        id,
        title:
          existing?.title ??
          conversationTitle(firstUser?.text ?? ''),
        preview:
          lastAgent?.text.trim().slice(0, 36) ||
          existing?.preview ||
          '等待回复',
        time: '今天',
        messages: nextMessages,
        mode,
        updatedAt: Date.now(),
        response: nextResponse ?? existing?.response,
        confirmed: nextResponse ? false : existing?.confirmed ?? false,
        confirmedKeys: nextResponse ? [] : existing?.confirmedKeys,
      };
      const next = [
        item,
        ...previous.filter((conversation) => conversation.id !== id),
      ].sort((left, right) => (right.updatedAt ?? 0) - (left.updatedAt ?? 0));
      saveConversations(next);
      return next;
    });
  };

  const persistConfirmation = (keys: string[]) => {
    if (!activeConversationId) {
      return;
    }
    setStoredConversations((previous) => {
      const next = previous.map((conversation) =>
        conversation.id === activeConversationId
          ? {
              ...conversation,
              confirmed: keys.length > 0,
              confirmedKeys: keys,
              updatedAt: Date.now(),
            }
          : conversation,
      );
      saveConversations(next);
      return next;
    });
  };

  const persistChatMeta = (
    id: string,
    meta: {
      sessionId: string;
      phase: ConversationPhase;
      proposalId?: string;
      version?: number;
      expiresAt?: string;
    },
  ) => {
    setStoredConversations((previous) => {
      const next = previous.map((conversation) =>
        conversation.id === id
          ? {
              ...conversation,
              sessionId: meta.sessionId,
              proposalId: meta.proposalId,
              proposalVersion: meta.version,
              proposalExpiresAt: meta.expiresAt,
              phase: meta.phase,
              updatedAt: Date.now(),
            }
          : conversation,
      );
      saveConversations(next);
      return next;
    });
  };

  /**
   * 删除任务时同步清理全局计划缓存和所有会话中的残留数据，
   * 避免新建对话或刷新后从旧缓存里复活“幽灵任务”。
   */
  const purgeTaskFromStoredData = (taskId: string) => {
    setStoredConversations((previous) => {
      let changed = false;
      const next = previous.map((conversation) => {
        if (!conversation.response) {
          return conversation;
        }
        const hasTask =
          conversation.response.tasks.some(
            (task) => task.task_id === taskId,
          ) ||
          conversation.response.schedule_draft.some(
            (block) => block.task_id === taskId,
          ) ||
          conversation.response.unscheduled.some(
            (item) => item.task_id === taskId,
          );
        if (!hasTask) {
          return conversation;
        }
        changed = true;
        return {
          ...conversation,
          response: {
            ...conversation.response,
            tasks: conversation.response.tasks.filter(
              (task) => task.task_id !== taskId,
            ),
            schedule_draft: conversation.response.schedule_draft.filter(
              (block) => block.task_id !== taskId,
            ),
            unscheduled: conversation.response.unscheduled.filter(
              (item) => item.task_id !== taskId,
            ),
          },
          updatedAt: Date.now(),
        };
      });
      if (changed) {
        saveConversations(next);
        return next;
      }
      return previous;
    });
  };

  const send = async (
    text: string,
    options?: {
      appendUser?: boolean;
      bypassError?: boolean;
      baseResponse?: PlanResponse;
      freshPlan?: boolean;
    },
  ) => {
    const trimmed = text.trim();
    if (!trimmed || pending) {
      return;
    }

    const requestText = trimmed;
    const displayText = trimmed;
    const requestEpochAtSend = requestEpoch.current;

    const conversationId = activeConversationId ?? `conv-${Date.now()}`;
    if (!activeConversationId) {
      setActiveConversationId(conversationId);
    }

    const userMessage: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      text: displayText,
    };
    const baseMessages =
      options?.appendUser !== false ? [...messages, userMessage] : messages;

    if (options?.appendUser !== false) {
      setMessages(baseMessages);
      persistConversation(conversationId, baseMessages);
    }

    startTrace(mode === 'real');
    setPending(true);

    // 新一轮请求开始后，上一轮的追问立即失效，避免错误态下旧问题再次弹出。
    setResponse((previous) =>
      previous.clarifying_questions.length > 0
        ? { ...previous, clarifying_questions: [] }
        : previous,
    );

    const currentResponse = options?.baseResponse ?? response;
    const currentPlan = adaptPlanResponse(currentResponse, blockOverrides);

    try {
      let nextResponse: PlanResponse;
      let chatMeta: ChatTurnResult | null = null;
      if (mode === 'real') {
        const chat = options?.freshPlan && chatSessionId
          ? await regenerateChat(chatSessionId, 'reschedule')
          : await requestChat(
              requestText,
              options?.freshPlan ? undefined : chatSessionId ?? undefined,
            );
        nextResponse = chat.plan;
        chatMeta = chat;
      } else {
        nextResponse = await generatePlan({
          text: requestText,
          current: options?.freshPlan ? emptyPlanResponse : currentResponse,
          bypassError: options?.bypassError,
        });
      }

      if (requestEpochAtSend !== requestEpoch.current) {
        // 请求期间用户已点击“新建对话”，丢弃这一轮结果。
        return;
      }

      const hasClarify = nextResponse.clarifying_questions.length > 0;
      // 真实模式直接采用后端返回的 clarification/proposal/negotiation 结构；
      // Mock 模式保持原有“追问时保留上一版计划”的行为。
      const appliedResponse: PlanResponse =
        mode === 'real'
          ? nextResponse
          : hasClarify
            ? {
                ...currentResponse,
                assistant_message: nextResponse.assistant_message,
                clarifying_questions: nextResponse.clarifying_questions,
                need_confirmation: false,
                plan_stale: currentResponse.plan_stale,
              }
            : nextResponse;

      const previousKeys = new Set(
        currentPlan.blocks.map((block) => block.key),
      );
      const nextPlan = adaptPlanResponse(appliedResponse, blockOverrides);
      const newBlock = hasClarify
        ? undefined
        : nextPlan.blocks.find((block) => !previousKeys.has(block.key));
      const hasOverlap = nextPlan.validation.errors.some(
        (issue) => issue.code === 'BLOCK_OVERLAP',
      );

      // 记录本轮新增的任务/未排项与计划块，删除这条用户消息时需要级联清理。
      const currentTaskIds = new Set(
        currentResponse.tasks.map((task) => task.task_id),
      );
      const currentUnscheduledIds = new Set(
        currentResponse.unscheduled.map((item) => item.task_id),
      );
      const currentBlockKeys = new Set(
        currentResponse.schedule_draft.map((block) => getBlockKey(block)),
      );
      const createdTaskIds = hasClarify
        ? []
        : Array.from(
            new Set([
              ...appliedResponse.tasks
                .filter((task) => !currentTaskIds.has(task.task_id))
                .map((task) => task.task_id),
              ...appliedResponse.unscheduled
                .filter((item) => !currentUnscheduledIds.has(item.task_id))
                .map((item) => item.task_id),
            ]),
          );
      const createdBlockKeys = hasClarify
        ? []
        : appliedResponse.schedule_draft
            .filter((block) => !currentBlockKeys.has(getBlockKey(block)))
            .map((block) => getBlockKey(block));

      setResponse(appliedResponse);
      if (chatMeta) {
        setChatSessionId(chatMeta.sessionId);
        setProposalId(chatMeta.proposalId ?? null);
        setProposalVersion(chatMeta.version ?? null);
        setServerPhase(chatMeta.phase);
        persistChatMeta(conversationId, chatMeta);
      } else {
        setServerPhase(null);
      }
      if (options?.freshPlan) {
        // 重新生成：先彻底替换旧计划数据，避免新旧任务叠加。
        setBlockOverrides({});
        setSelectedKey(newBlock?.key ?? nextPlan.blocks[0]?.key ?? null);
        if (newBlock) {
          setJumpTarget({
            date: newBlock.date,
            key: newBlock.key,
            nonce: Date.now(),
          });
        }
      }
      const agentMessage: ChatMessage = {
        id: `a-${Date.now()}`,
        role: 'agent',
        text: '',
      };
      let agentText = nextResponse.assistant_message;
      if (hasClarify) {
        agentText = friendlyClarification(nextResponse.clarifying_questions);
      } else {
        agentText = needsFriendlyCopy(agentText)
          ? friendlyPlanCopy(appliedResponse, { hasOverlap })
          : humanizeAgentText(agentText);
        if (hasOverlap && !agentText.includes('撞在一起')) {
          agentText +=
            '\n\n另外我注意到有两段时间重叠了，你可以调整一下时间，或者让我重新排一遍。';
        }
      }
      agentMessage.text = agentText;
      const ownerMessageId =
        options?.appendUser !== false
          ? userMessage.id
          : [...baseMessages].reverse().find((item) => item.role === 'user')?.id;
      const hasCreatedData =
        createdTaskIds.length > 0 || createdBlockKeys.length > 0;
      const nextMessages = [...baseMessages, agentMessage].map((item) =>
        hasCreatedData && item.id === ownerMessageId
          ? { ...item, createdTaskIds, createdBlockKeys }
          : item,
      );
      setMessages(nextMessages);
      persistConversation(conversationId, nextMessages, appliedResponse);
      if (newBlock) {
        setSelectedKey(newBlock.key);
      }
      if (hasClarify) {
        // 追问期间保持上一版计划与确认状态，不新建任务。
        if (mode === 'real') {
          // /api/chat 的 clarification 是空计划结构，不保留旧确认状态。
          setConfirmedKeys([]);
          persistConfirmation([]);
          setPlanStale(false);
        } else if (confirmedKeys.length > 0) {
          persistConfirmation(confirmedKeys);
        }
        setNotice('好的，我先记下啦。你回答下面的问题后，我就开始安排。');
      } else {
        setConfirmedKeys([]);
        staleToastRef.current = false;
        setPlanStale(Boolean(nextResponse.plan_stale));
        setNotice(
          options?.freshPlan
            ? '计划已重新生成，旧计划已被替换。'
            : '',
        );
        if (options?.freshPlan) {
          antdMessage.success('计划已重新生成');
        }
      }
      setLastFailedText(null);
      setLastSyncedAt(hasClarify ? lastSyncedAt : Date.now());
      setTraceError(false);
      if (hasClarify) {
        traceTimers.current.forEach((timer) => window.clearTimeout(timer));
        traceTimers.current = [];
        setTraceStep(2);
        setTraceRunning(false);
      } else if (nextPlan.validationStatus === 'fail') {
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
      if (requestEpochAtSend !== requestEpoch.current) {
        return;
      }
      traceTimers.current.forEach((timer) => window.clearTimeout(timer));
      traceTimers.current = [];
      setTraceRunning(false);
      setTraceError(true);
      setTraceStep((previous) => Math.max(previous, 3));
      const message =
        error instanceof MockApiError || error instanceof RealPlanApiError
          ? error.message
          : '网络开小差了：请求没有成功，请稍后重试。';
      setLastFailedText(trimmed);
      if (options?.freshPlan) {
        antdMessage.error('重新生成失败，请重试');
        setNotice('重新生成失败，请重试');
      }
      // 错误态只展示错误本身，不保留上一轮追问。
      setResponse((previous) => ({
        ...previous,
        clarifying_questions: [],
      }));
      const errorMessage: ChatMessage = {
        id: `a-${Date.now()}`,
        role: 'agent',
        text: message,
        isError: true,
      };
      const nextMessages = [...baseMessages, errorMessage];
      setMessages(nextMessages);
      persistConversation(conversationId, nextMessages);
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

  const resetConversationState = (targetMode: PlanMode = mode, keepPlan = false) => {
    traceTimers.current.forEach((timer) => window.clearTimeout(timer));
    traceTimers.current = [];
    const baseResponse = keepPlan && response.tasks.length > 0
      ? response
      : targetMode === 'real' ? emptyPlanResponse : demoPlanResponse;
    const overrides = targetMode === 'real' ? {} : { ...mockBlockState };
    if (!keepPlan) {
      setResponse(baseResponse);
      setSelectedKey(adaptPlanResponse(baseResponse, overrides).selectedDefaultKey);
      setBlockOverrides(overrides);
    } else {
      setSelectedKey(adaptPlanResponse(response, blockOverrides).selectedDefaultKey);
    }
    setConfirmedKeys([]);
    setTraceStep(-1);
    setTraceRunning(false);
    setTraceError(false);
    setLastFailedText(null);
    setLastSyncedAt(null);
    setNotice('');
    setTaskListOpen(false);
    setAddTaskOpen(false);
    setDeleteTarget(null);
    setAdjustTarget(null);
    setPlanDrawerOpen(false);
    setMobileNavOpen(false);
    setJumpTarget(null);
    setPlanStale(false);
    // 新对话必须开启全新的后端 session，避免沿用旧会话里的任务。
    setChatSessionId(null);
    setProposalId(null);
    setProposalVersion(null);
    setServerPhase(null);
    setConfirming(false);
    staleToastRef.current = false;
  };

  const handleNewChat = () => {
    // 让上一轮未返回的请求失效，避免旧会话内容在清空后又写回界面。
    requestEpoch.current += 1;
    resetConversationState(mode, false);
    setResponse(emptyPlanResponse);
    setBlockOverrides({});
    setSelectedKey(null);
    setMessages([]);
    setActiveConversationId(null);
    setPending(false);
    setLastFailedText(null);
    setNotice('');
    setComposerResetKey((previous) => previous + 1);
    navigate('home');
  };

  const handleSelectConversation = (conversation: MockConversation) => {
    resetConversationState();
    setMessages(conversation.messages);
    setActiveConversationId(conversation.id);
    setChatSessionId(conversation.sessionId ?? null);
    setProposalId(conversation.proposalId ?? null);
    setProposalVersion(conversation.proposalVersion ?? null);
    setServerPhase(
      conversation.phase ??
        (conversation.confirmed ? 'confirmed' : null),
    );
    if (conversation.response) {
      const restoredPlan = adaptPlanResponse(conversation.response, {});
      setResponse(conversation.response);
      setBlockOverrides({});
      setSelectedKey(restoredPlan.selectedDefaultKey);
      const firstBlock =
        restoredPlan.blocks.find(
          (block) => block.key === restoredPlan.selectedDefaultKey,
        ) ?? restoredPlan.blocks[0];
      if (firstBlock) {
        setJumpTarget({
          date: firstBlock.date,
          key: firstBlock.key,
          nonce: Date.now(),
        });
      }
      setLastSyncedAt(conversation.updatedAt ?? Date.now());
      setConfirmedKeys(
        conversation.confirmedKeys ??
          (conversation.confirmed
            ? restoredPlan.blocks.map((block) => block.key)
            : []),
      );
      setTraceStep(
        conversation.response.clarifying_questions.length > 0 ? -1 : 4,
      );
      setTraceRunning(false);
      setTraceError(false);
    }
    navigate('workspace');
    setNotice(
      conversation.response
        ? `已载入历史记录：${conversation.title}`
        : `已载入 Mock 历史对话：${conversation.title}`,
    );
  };

  const handleDeleteUserMessage = (message: ChatMessage) => {
    if (pending || message.role !== 'user') {
      return;
    }
    const index = messages.findIndex((item) => item.id === message.id);
    if (index < 0) {
      return;
    }

    // 删除该用户消息，以及紧跟在它后面的连续 AI 回复气泡。
    let end = index + 1;
    while (end < messages.length && messages[end].role === 'agent') {
      end += 1;
    }
    const removedMessages = messages.slice(index, end);
    const nextMessages = [
      ...messages.slice(0, index),
      ...messages.slice(end),
    ];

    const taskIds = new Set<string>();
    const blockKeys = new Set<string>();
    removedMessages.forEach((item) => {
      item.createdTaskIds?.forEach((taskId) => taskIds.add(taskId));
      item.createdBlockKeys?.forEach((blockKey) => blockKeys.add(blockKey));
    });

    // 兼容升级前的旧会话：没有任务归属信息时，清空该会话关联的计划数据。
    const hasOwnership = messages.some(
      (item) =>
        item.role === 'user' &&
        ((item.createdTaskIds?.length ?? 0) > 0 ||
          (item.createdBlockKeys?.length ?? 0) > 0),
    );
    if (!hasOwnership) {
      response.tasks.forEach((task) => taskIds.add(task.task_id));
      response.unscheduled.forEach((item) => taskIds.add(item.task_id));
    }

    const removedTaskIds = new Set(
      [...taskIds].filter(
        (taskId) =>
          response.tasks.some((task) => task.task_id === taskId) ||
          response.schedule_draft.some((block) => block.task_id === taskId) ||
          response.unscheduled.some((item) => item.task_id === taskId),
      ),
    );
    const removedBlockKeys = new Set(
      response.schedule_draft
        .filter(
          (block) =>
            removedTaskIds.has(block.task_id) ||
            blockKeys.has(getBlockKey(block)),
        )
        .map((block) => getBlockKey(block)),
    );
    const planChanged =
      removedTaskIds.size > 0 || removedBlockKeys.size > 0;
    const questionsCleared = response.clarifying_questions.length > 0;

    let nextResponse = response;
    if (planChanged || questionsCleared) {
      nextResponse = {
        ...response,
        clarifying_questions: [],
        ...(planChanged
          ? {
              tasks: response.tasks.filter(
                (task) => !removedTaskIds.has(task.task_id),
              ),
              schedule_draft: response.schedule_draft.filter(
                (block) =>
                  !removedTaskIds.has(block.task_id) &&
                  !removedBlockKeys.has(getBlockKey(block)),
              ),
              unscheduled: response.unscheduled.filter(
                (item) => !removedTaskIds.has(item.task_id),
              ),
              validation_result: {
                status: 'not_run' as const,
                reason: '删除对话后尚未重新校验。',
                errors: [],
                warnings: [],
              },
              need_confirmation: true,
            }
          : {}),
      };
      setResponse(nextResponse);
    }

    if (planChanged) {
      const removedKeys = [...removedBlockKeys];
      setBlockOverrides((previous) => {
        const next = { ...previous };
        removedKeys.forEach((key) => {
          delete next[key];
        });
        return next;
      });
      const remainingBlocks = plan.blocks.filter(
        (block) => !removedKeys.includes(block.key),
      );
      if (selectedKey && removedKeys.includes(selectedKey)) {
        setSelectedKey(remainingBlocks[0]?.key ?? null);
      }
      if (deleteTarget && removedTaskIds.has(deleteTarget.task_id)) {
        setDeleteTarget(null);
      }
      if (editTarget && removedTaskIds.has(editTarget.task_id)) {
        setEditTarget(null);
      }
      setConfirmedKeys([]);
      setPlanStale(true);
      setLastSyncedAt(Date.now());
    }

    setMessages(nextMessages);
    setLastFailedText(null);

    if (activeConversationId) {
      persistConversation(
        activeConversationId,
        nextMessages,
        planChanged || questionsCleared ? nextResponse : undefined,
        true,
      );
    }

    setNotice('已删除对话及相关计划');
  };

  const removeConversation = (id: string) => {
    setStoredConversations((previous) => {
      const next = previous.filter((conversation) => conversation.id !== id);
      saveConversations(next);
      return next;
    });
    setPinnedConversationIds((previous) => {
      if (!previous.includes(id)) {
        return previous;
      }
      const next = previous.filter((item) => item !== id);
      savePinnedConversationIds(next);
      return next;
    });
    setHiddenConversationIds((previous) => {
      if (previous.includes(id)) {
        return previous;
      }
      const next = [...previous, id];
      saveHiddenConversationIds(next);
      return next;
    });
  };

  const handleTogglePin = (conversation: MockConversation) => {
    setPinnedConversationIds((previous) => {
      const next = previous.includes(conversation.id)
        ? previous.filter((item) => item !== conversation.id)
        : [...previous, conversation.id];
      savePinnedConversationIds(next);
      return next;
    });
    setNotice(
      pinnedConversationIds.includes(conversation.id)
        ? `已取消置顶「${conversation.title}」。`
        : `已置顶「${conversation.title}」，可在左侧置顶分组快速找到。`,
    );
  };

  const handleDeleteConversation = (conversation: MockConversation) => {
    removeConversation(conversation.id);
    if (activeConversationId === conversation.id) {
      handleNewChat();
    }
  };

  const handleClearConversation = () => {
    if (activeConversationId) {
      removeConversation(activeConversationId);
    }
    handleNewChat();
  };

  const handleClearAllConversations = () => {
    const hidden = new Set(hiddenConversationIds);
    storedConversations.forEach((conversation) => hidden.add(conversation.id));
    mockConversations.forEach((conversation) => hidden.add(conversation.id));
    setStoredConversations([]);
    saveConversations([]);
    setPinnedConversationIds([]);
    savePinnedConversationIds([]);
    const next = [...hidden];
    setHiddenConversationIds(next);
    saveHiddenConversationIds(next);
    setSettingsOpen(false);
    handleNewChat();
  };

  const openProfileEditor = () => {
    setProfileDraftNickname(profile.nickname);
    setProfileDraftAvatar(profile.avatar);
    setProfileOpen(true);
    setMobileNavOpen(false);
  };

  const handleSaveProfile = () => {
    const nickname = profileDraftNickname.trim() || '用户';
    const next: UserProfile = {
      nickname: nickname.slice(0, 20),
      avatar: profileDraftAvatar,
    };
    setProfile(next);
    saveProfile(next);
    setProfileOpen(false);
    antdMessage.success('个人信息已保存');
  };

  const handleWelcomeSend = (text: string) => {
    resetConversationState(mode, false);
    setResponse(emptyPlanResponse);
    setBlockOverrides({});
    setSelectedKey(null);
    setMessages([]);
    setActiveConversationId(null);
    navigate('workspace');
    void send(text, { baseResponse: emptyPlanResponse });
  };

  const handleModeChange = (next: PlanMode) => {
    if (next === mode) {
      return;
    }
    setMode(next);
    setAttachmentCapability(null);
    resetConversationState(next);
    setMessages([]);
    setActiveConversationId(null);
    navigate('home');
    setNotice('');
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
    const currentDay = serverToday ?? dayjs().format('YYYY-MM-DD');
    if (date < currentDay) {
      setNotice('新任务不能安排在过去的日期，请选择今天或之后的日期。');
      return;
    }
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
    setJumpTarget({ date, key, nonce: Date.now() });
    setAddTaskOpen(false);
    setConfirmedKeys([]);
    persistConfirmation([]);
    setLastSyncedAt(Date.now());
    setPlanStale(true);
    setNotice(`已新增任务「${title}」：${date} ${timeRange.start}–${timeRange.end}`);
    resetTaskForm();
  };

  const handleToggleComplete = async (block: PlanBlockView) => {
    if (taskMutationPending) {
      return;
    }
    const nextStatus = block.status === 'done' ? 'todo' : 'done';
    const weekStart = plan.days[0]?.date ?? serverToday ?? undefined;

    if (mode === 'real') {
      setTaskMutationPending(true);
      try {
        await updateCalendarTask(
          block.task_id,
          { status: nextStatus },
          weekStart,
        );
      } catch (error) {
        const notFound =
          error instanceof RealPlanApiError && error.status === 404;
        if (notFound) {
          const task = response.tasks.find(
            (item) => item.task_id === block.task_id,
          );
          if (task) {
            try {
              await createCalendarTask(
                { ...task, status: nextStatus },
                weekStart,
              );
            } catch (createError) {
              antdMessage.error(
                createError instanceof RealPlanApiError
                  ? createError.message
                  : '任务状态更新失败，请稍后重试。',
              );
              return;
            }
          }
        } else {
          antdMessage.error(
            error instanceof RealPlanApiError
              ? error.message
              : '任务状态更新失败，请稍后重试。',
          );
          return;
        }
      } finally {
        setTaskMutationPending(false);
      }
    }

    const nextResponse: PlanResponse = {
      ...response,
      schedule_draft: response.schedule_draft.map((item) =>
        getBlockKey(item) === block.key
          ? { ...item, status: nextStatus }
          : item,
      ),
      validation_result: {
        status: 'not_run',
        reason: '任务状态变更后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    };

    setBlockOverrides((previous) => ({
      ...previous,
      [block.key]: {
        ...previous[block.key],
        status: nextStatus,
      },
    }));
    setResponse(nextResponse);
    setGlobalPlan((previous) => ({
      ...previous,
      schedule_draft: previous.schedule_draft.map((item) =>
        getBlockKey(item) === block.key
          ? { ...item, status: nextStatus }
          : item,
      ),
    }));
    setConfirmedKeys([]);
    if (activeConversationId) {
      persistConversation(activeConversationId, messages, nextResponse);
    }
    persistConfirmation([]);
    setLastSyncedAt(Date.now());
    setNotice(
      `已${nextStatus === 'done' ? '完成' : '恢复'}任务「${block.taskTitle}」`,
    );
  };

  const confirmDeleteTask = async () => {
    if (!deleteTarget || taskMutationPending) {
      return;
    }

    const { task_id: taskId, taskTitle } = deleteTarget;

    if (mode === 'real') {
      setTaskMutationPending(true);
      try {
        await deleteCalendarTask(
          taskId,
          plan.days[0]?.date ?? serverToday ?? undefined,
          chatSessionId ?? undefined,
        );
      } catch (error) {
        const notFound =
          error instanceof RealPlanApiError && error.status === 404;
        if (!notFound) {
          antdMessage.error(
            error instanceof RealPlanApiError
              ? error.message
              : '任务删除失败，请稍后重试。',
          );
          return;
        }
      } finally {
        setTaskMutationPending(false);
      }
    }

    const removedKeys = plan.blocks
      .filter((block) => block.task_id === taskId)
      .map((block) => block.key);
    const remainingBlocks = plan.blocks.filter(
      (block) => block.task_id !== taskId,
    );

    const nextResponse: PlanResponse = {
      ...response,
      tasks: response.tasks.filter((task) => task.task_id !== taskId),
      schedule_draft: response.schedule_draft.filter(
        (block) => block.task_id !== taskId,
      ),
      unscheduled: response.unscheduled.filter(
        (item) => item.task_id !== taskId,
      ),
      validation_result: {
        status: 'not_run',
        reason: '删除任务后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    };
    setResponse(nextResponse);
    setGlobalPlan((previous) => removeTaskFromPlan(previous, taskId));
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
    setEditTarget(null);
    setConfirmedKeys([]);
    if (activeConversationId) {
      persistConversation(activeConversationId, messages, nextResponse);
    }
    persistConfirmation([]);
    purgeTaskFromStoredData(taskId);
    setLastSyncedAt(Date.now());
    setPlanStale(true);
    setNotice(`已删除「${taskTitle}」，相关日程也一起清掉啦。`);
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
    setJumpTarget({ date, key, nonce: Date.now() });
    setAdjustTarget(null);
    setConfirmedKeys([]);
    persistConfirmation([]);
    setLastSyncedAt(Date.now());
    setPlanStale(true);
    setNotice(
      `已调整「${task.title}」为 ${adjustHours} 小时，并重新排入 ${date} ${start}–${end}。`,
    );
  };

  const refreshPlanStale = () => {
    if (mode !== 'real') {
      return;
    }
    const weekStart = plan.days[0]?.date ?? dayjs().format('YYYY-MM-DD');
    void fetchPlanState(weekStart, chatSessionId ?? undefined).then(
      (state) => {
        if (state?.planStale) {
          setPlanStale(true);
          if (!staleToastRef.current) {
            staleToastRef.current = true;
            antdMessage.warning('计划已过期，请重新生成。');
          }
        }
      },
    );
  };

  const openPlanDrawer = () => {
    setPlanDrawerOpen(true);
    refreshPlanStale();
  };

  const handleLocateTask = (taskId: string) => {
    const block = plan.blocks.find((item) => item.task_id === taskId);
    if (!block) {
      setNotice('这个任务还没有排入日历，可以先调整计划或重新生成。');
      return;
    }
    setSelectedKey(block.key);
    setJumpTarget({ date: block.date, key: block.key, nonce: Date.now() });
    setTaskListOpen(false);
    openPlanDrawer();
    setNotice(
      `已定位到「${block.taskTitle}」：${block.date} ${block.start_time}–${block.end_time}。`,
    );
  };

  const openTaskEditor = (task: Task) => {
    setEditTarget(task);
    setEditTitle(task.title);
    setEditDeadline(dayjs(task.deadline));
    setEditPriority(task.priority);
  };

  const requestDeleteEditedTask = () => {
    if (!editTarget) {
      return;
    }
    setDeleteTarget({
      task_id: editTarget.task_id,
      taskTitle: editTarget.title,
    });
  };

  const handleSaveTaskEdit = async () => {
    if (!editTarget || taskMutationPending) {
      return;
    }
    const title = editTitle.trim();
    if (!title) {
      return;
    }
    const deadline = editDeadline.second(0).format('YYYY-MM-DDTHH:mm:00+08:00');

    if (mode === 'real') {
      const weekStart = plan.days[0]?.date ?? serverToday ?? undefined;
      setTaskMutationPending(true);
      try {
        await updateCalendarTask(
          editTarget.task_id,
          { title, deadline, priority: editPriority },
          weekStart,
        );
      } catch (error) {
        const notFound =
          error instanceof RealPlanApiError && error.status === 404;
        if (notFound) {
          try {
            await createCalendarTask(
              {
                ...editTarget,
                title,
                deadline,
                priority: editPriority,
              },
              weekStart,
            );
          } catch (createError) {
            antdMessage.error(
              createError instanceof RealPlanApiError
                ? createError.message
                : '任务更新失败，请稍后重试。',
            );
            return;
          }
        } else {
          antdMessage.error(
            error instanceof RealPlanApiError
              ? error.message
              : '任务更新失败，请稍后重试。',
          );
          return;
        }
      } finally {
        setTaskMutationPending(false);
      }
    }

    const nextResponse: PlanResponse = {
      ...response,
      tasks: response.tasks.map((task) =>
        task.task_id === editTarget.task_id
          ? { ...task, title, deadline, priority: editPriority }
          : task,
      ),
      validation_result: {
        status: 'not_run',
        reason: '编辑任务后尚未重新校验。',
        errors: [],
        warnings: [],
      },
      need_confirmation: true,
    };
    setResponse(nextResponse);
    setGlobalPlan((previous) => ({
      ...previous,
      tasks: previous.tasks.map((task) =>
        task.task_id === editTarget.task_id
          ? { ...task, title, deadline, priority: editPriority }
          : task,
      ),
    }));
    setConfirmedKeys([]);
    if (activeConversationId) {
      persistConversation(activeConversationId, messages, nextResponse);
    }
    persistConfirmation([]);
    setLastSyncedAt(Date.now());
    setPlanStale(true);
    setEditTarget(null);
    setNotice(`已更新任务「${title}」，请重新确认写入。`);
  };

  const handleRegenerate = () => {
    if (pending) {
      return;
    }
    const lastUser = [...messages]
      .reverse()
      .find((message) => message.role === 'user' && !message.isError);
    if (!lastUser) {
      setNotice('还没有可重新生成的需求：先在对话里描述一次安排。');
      return;
    }
    if (mode === 'real' && !chatSessionId) {
      setNotice('当前会话还没有后端计划，请先发送一次安排再重新生成。');
      return;
    }
    void send(lastUser.text, {
      appendUser: false,
      bypassError: true,
      freshPlan: true,
    });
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
  const todayIso = dayjs().format('YYYY-MM-DD');
  const activeConversation =
    visibleConversations.find((item) => item.id === activeConversationId) ??
    storedConversations.find((item) => item.id === activeConversationId);

  const confirmPlan = async () => {
    if (confirming) {
      return;
    }
    if (phase !== 'proposal') {
      setNotice('当前没有待确认的方案，请先生成或调整方案。');
      return;
    }
    if (plan.validationStatus === 'fail') {
      setNotice('当前方案存在冲突或未排任务，请先调整或重新生成。');
      return;
    }
    if (planStale) {
      setNotice('计划已过期，请先重新生成再确认写入。');
      return;
    }

    if (mode === 'real') {
      if (!chatSessionId || !proposalId || proposalVersion === null) {
        setNotice('缺少 proposal_id 或 version，请重新生成方案后再确认。');
        return;
      }
      setConfirming(true);
      traceTimers.current.forEach((timer) => window.clearTimeout(timer));
      traceTimers.current = [];
      setTraceRunning(true);
      setTraceError(false);
      try {
        const result = await confirmChatProposal(
          chatSessionId,
          proposalId,
          proposalVersion,
        );
        const confirmedPlan = adaptPlanResponse(result.plan, {});
        const keys = confirmedPlan.blocks.map((block) => block.key);

        setResponse(result.plan);
        setGlobalPlan((previous) =>
          mergeIntoGlobalPlan(previous, result.plan),
        );
        setBlockOverrides({});
        setSelectedKey(confirmedPlan.selectedDefaultKey);
        setConfirmedKeys(keys);
        setChatSessionId(result.sessionId);
        setProposalId(result.proposalId ?? proposalId);
        setProposalVersion(result.version ?? proposalVersion);
        setServerPhase('confirmed');
        setPlanStale(false);
        staleToastRef.current = false;
        setTraceStep(4);
        setTraceRunning(false);
        setLastSyncedAt(Date.now());
        setNotice('已确认并写入日历。');

        if (activeConversationId) {
          persistConversation(activeConversationId, messages, result.plan);
          persistChatMeta(activeConversationId, result);
          persistConfirmation(keys);
        }
      } catch (error) {
        setTraceRunning(false);
        setTraceError(true);
        const code =
          error instanceof RealPlanApiError ? error.code : undefined;
        if (
          code === 'PLAN_STALE' ||
          code === 'PROPOSAL_EXPIRED' ||
          code === 'PROPOSAL_VERSION_CONFLICT' ||
          code === 'TASK_EXPIRED'
        ) {
          setPlanStale(true);
        }
        const message =
          error instanceof RealPlanApiError
            ? error.message
            : '方案确认失败，请稍后重试。';
        antdMessage.error(message);
        setNotice(`确认失败：${message}`);
      } finally {
        setConfirming(false);
      }
      return;
    }

    const keys = plan.blocks.map((block) => block.key);
    setGlobalPlan((previous) => mergeIntoGlobalPlan(previous, response));
    setConfirmedKeys(keys);
    setServerPhase('confirmed');
    persistConfirmation(keys);
    traceTimers.current.forEach((timer) => window.clearTimeout(timer));
    traceTimers.current = [];
    setTraceStep(4);
    setTraceRunning(false);
    setNotice(
      `已经确认好啦：这周有 ${plan.stats.taskCount} 件事、${plan.stats.blockCount} 段安排${
        unplacedCount > 0 ? `，另外还有 ${unplacedCount} 件没排下` : ''
      }。前端未写入真实日历。`,
    );
  };

  return (
    <div className="app-shell">
      <ChatSidebar
        conversations={visibleConversations}
        activeId={activeConversationId}
        mode={mode}
        profile={profile}
        pinnedIds={pinnedConversationIds}
        taskCount={globalPlan.tasks.length}
        unscheduledCount={globalPlan.unscheduled.length}
        onModeChange={handleModeChange}
        onNewChat={handleNewChat}
        onOpenTaskList={() => setTaskListOpen(true)}
        onSelect={handleSelectConversation}
        onDeleteConversation={handleDeleteConversation}
        onTogglePin={handleTogglePin}
        onClearConversation={handleClearConversation}
        onClearAllConversations={handleClearAllConversations}
        onOpenSettings={() => setSettingsOpen(true)}
        onEditProfile={openProfileEditor}
        emptyText={mode === 'real' ? '暂无记录' : undefined}
      />

      <div className="app-main">
        <header className={`chat-topbar${chatStarted ? '' : ' is-welcome'}`}>
          <div className="chat-topbar-title">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileNavOpen(true)}
              aria-label="展开历史会话"
              title="展开历史会话"
            >
              <MenuOutlined />
            </button>
            {chatStarted && <span className="chat-topbar-dot" />}
            <strong>
              {chatStarted ? activeConversation?.title ?? '新的日程对话' : '织时 WeaveTime'}
            </strong>
            {chatStarted && mode === 'mock' && (
              <span className="chat-topbar-tag">Mock 演示</span>
            )}
          </div>

          {chatStarted && (
            <div className="chat-topbar-actions">
              <Button
                icon={<CalendarOutlined />}
                className="plan-toggle"
                onClick={openPlanDrawer}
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
                任务 ({globalPlan.tasks.length})
              </Button>
            </div>
          )}
        </header>

        <div className={`chat-stage ${chatStarted ? 'is-chat' : 'is-welcome'}`}>
          {!chatStarted ? (
            <WelcomeScreen
              key={`welcome-${composerResetKey}`}
              onSend={handleWelcomeSend}
              isReal={mode === 'real'}
              attachmentTypes={attachmentCapability?.types ?? []}
              attachmentMaxBytes={attachmentCapability?.maxBytes ?? 64 * 1024}
            />
          ) : (
            <div className="chat-stage-inner">
              <AgentTrace
                activeStep={traceStep}
                running={traceRunning}
                validationStatus={plan.validationStatus}
                needConfirmation={plan.needConfirmation}
                hasError={traceError}
                confirmed={allConfirmed}
                phase={phase}
                planStale={planStale}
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

              {planStale && (
                <div className="plan-stale-bar" role="status">
                  <WarningOutlined />
                  <span>计划已过期，请重新生成。</span>
                  <Button
                    size="small"
                    loading={pending}
                    disabled={pending}
                    onClick={handleRegenerate}
                  >
                    重新生成
                  </Button>
                </div>
              )}

              {unplacedCount > 0 && !allConfirmed && (
                <div className="confirm-bar" role="status">
                  <WarningOutlined />
                  <span>
                    还有 {unplacedCount} 件事没排下（{unplacedTitles}）。
                    可以缩短一点时长重新排，或者先留到下周。
                  </span>
                  <div className="confirm-actions">
                    <Button
                      size="small"
                      onClick={() => handleOpenAdjust(plan.unscheduledTasks[0])}
                    >
                      调整计划
                    </Button>
                    <Button size="small" onClick={openPlanDrawer}>
                      查看计划
                    </Button>
                  </div>
                </div>
              )}

              <ChatPanel
                key={`chat-${composerResetKey}`}
                messages={messages}
                questions={response.clarifying_questions}
                pending={pending}
                isReal={mode === 'real'}
                planSummary={{
                  rangeLabel: plan.rangeLabel,
                  taskCount: plan.stats.taskCount,
                  blockCount: plan.stats.blockCount,
                  unscheduledCount: unplacedCount,
                  validationText: planStale ? '计划已过期' : statusText,
                  confirmed: allConfirmed,
                  stale: planStale,
                }}
                phase={phase}
                canConfirm={
                  phase === 'proposal' &&
                  plan.validationStatus !== 'fail' &&
                  !planStale &&
                  !pending &&
                  !confirming
                }
                attachmentTypes={attachmentCapability?.types ?? []}
                attachmentMaxBytes={
                  attachmentCapability?.maxBytes ?? 64 * 1024
                }
                onOpenPlan={openPlanDrawer}
                onConfirmPlan={confirmPlan}
                onSend={(text) => void send(text)}
                onRetry={lastFailedText ? retryLastRequest : undefined}
                onDeleteMessage={handleDeleteUserMessage}
              />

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
            <em>计划范围 {plan.rangeLabel}</em>
            <span className={`plan-drawer-state${unplacedCount > 0 || planStale ? ' is-warn' : ''}`}>
              {planStale
                ? '计划已过期 · 请重新生成'
                : phase === 'confirmed'
                  ? '已确认'
                  : `${phaseLabel[phase]} · ${statusText}`}
              {!planStale && unplacedCount > 0 ? ` · 未排 ${unplacedCount}` : ''}
            </span>
          </div>
        }
        styles={{ body: { padding: '16px 20px 24px' } }}
      >
        <div className="plan-drawer-body">
          {planStale && (
            <div className="plan-stale-bar" role="status">
              <WarningOutlined />
              <span>计划已过期，请重新生成。</span>
              <Button
                size="small"
                type="primary"
                loading={pending}
                disabled={pending}
                onClick={handleRegenerate}
              >
                重新生成
              </Button>
            </div>
          )}

          <div className="workspace-actions plan-drawer-actions">
            <Button
              icon={<UnorderedListOutlined />}
              onClick={() => setTaskListOpen(true)}
            >
              任务列表 ({globalPlan.tasks.length})
            </Button>
            <Button
              icon={<ReloadOutlined />}
              loading={pending}
              disabled={pending}
              onClick={handleRegenerate}
            >
              重新生成
            </Button>
            <Button
              type="primary"
              icon={<CheckOutlined />}
              disabled={
                allConfirmed ||
                planStale ||
                phase !== 'proposal' ||
                plan.validationStatus === 'fail' ||
                confirming ||
                pending
              }
              loading={confirming}
              onClick={() => {
                void confirmPlan();
                setPlanDrawerOpen(false);
              }}
            >
              {planStale
                ? '计划已过期'
                : confirming
                  ? '确认中…'
                  : plan.validationStatus === 'fail'
                    ? '请先处理冲突'
                    : phase !== 'proposal'
                      ? '等待方案确认'
                      : allConfirmed
                        ? '已确认'
                        : '确认写入'}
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
              key={`${jumpTarget?.nonce ?? 'week-plan'}-${
                mode === 'real' ? serverToday ?? 'local' : 'mock'
              }`}
              days={plan.days}
              today={mode === 'real' ? serverToday ?? todayIso : plan.today}
              isReal={mode === 'real'}
              pending={pending}
              mutating={taskMutationPending}
              lastSyncedAt={lastSyncedAt}
              jumpDate={jumpTarget?.date ?? null}
              jumpKey={jumpTarget?.key ?? null}
              jumpNonce={jumpTarget?.nonce ?? 0}
              selectedKey={selectedKey}
              confirmedKeys={confirmedKeys}
              onSelect={handleSelect}
              onAddTask={() => setAddTaskOpen(true)}
              onToggleComplete={handleToggleComplete}
              onDelete={(block) =>
                setDeleteTarget({
                  task_id: block.task_id,
                  taskTitle: block.taskTitle,
                })
              }
              onRegenerate={handleRegenerate}
              onAdjustConflict={(taskId) => {
                const task = plan.tasks.find(
                  (item) => item.task_id === taskId,
                );
                if (task) {
                  openTaskEditor(task);
                }
              }}
            />
            <ExplanationPanel
              block={selected}
              tasks={plan.tasks}
              validation={plan.validation}
              validationStatus={plan.validationStatus}
              unscheduledTasks={plan.unscheduledTasks}
              needConfirmation={plan.needConfirmation}
              stale={planStale}
              onEditTask={openTaskEditor}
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
          conversations={visibleConversations}
          activeId={activeConversationId}
          mode={mode}
          profile={profile}
          pinnedIds={pinnedConversationIds}
          taskCount={globalPlan.tasks.length}
          unscheduledCount={globalPlan.unscheduled.length}
          onModeChange={handleModeChange}
          onNewChat={handleNewChat}
          onOpenTaskList={() => {
            setTaskListOpen(true);
            setMobileNavOpen(false);
          }}
          onSelect={(conversation) => {
            handleSelectConversation(conversation);
            setMobileNavOpen(false);
          }}
          onDeleteConversation={handleDeleteConversation}
          onTogglePin={handleTogglePin}
          onClearConversation={handleClearConversation}
          onClearAllConversations={handleClearAllConversations}
          onOpenSettings={() => {
            setSettingsOpen(true);
            setMobileNavOpen(false);
          }}
          onEditProfile={openProfileEditor}
          emptyText={mode === 'real' ? '暂无记录' : undefined}
        />
      </Drawer>

      <TaskListDrawer
        open={taskListOpen}
        onClose={() => setTaskListOpen(false)}
        tasks={globalPlan.tasks}
        unscheduledTasks={globalPlan.unscheduled}
        blocks={globalPlanView.blocks}
        pending={pending}
        lastSyncedAt={lastSyncedAt}
        onLocateTask={handleLocateTask}
        onEditTask={openTaskEditor}
        onRefresh={handleRegenerate}
      />

      <ProfileModal
        open={profileOpen}
        nickname={profileDraftNickname}
        avatar={profileDraftAvatar}
        onNicknameChange={setProfileDraftNickname}
        onAvatarChange={setProfileDraftAvatar}
        onCancel={() => setProfileOpen(false)}
        onSave={handleSaveProfile}
      />

      <Modal
        title="设置"
        open={settingsOpen}
        onCancel={() => setSettingsOpen(false)}
        footer={null}
      >
        <div className="settings-panel">
          <div className="settings-row">
            <span>当前模式</span>
            <strong>{mode === 'mock' ? 'Mock' : '真实（/api/plan）'}</strong>
          </div>
          <div className="settings-row">
            <span>本地历史记录</span>
            <strong>{storedConversations.length} 条</strong>
          </div>
          <div className="settings-row">
            <span>数据存储</span>
            <strong>浏览器本地</strong>
          </div>
          <Button danger block onClick={handleClearAllConversations}>
            清空所有对话
          </Button>
        </div>
      </Modal>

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
              disabledDate={(current) =>
                current
                  ? current.isBefore(
                      dayjs(
                        serverToday ?? dayjs().format('YYYY-MM-DD'),
                      ).startOf('day'),
                    )
                  : false
              }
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
        title="编辑任务"
        open={Boolean(editTarget)}
        onCancel={() => setEditTarget(null)}
        footer={
          <div className="task-edit-footer">
            <Button
              danger
              type="text"
              icon={<DeleteOutlined />}
              onClick={requestDeleteEditedTask}
              disabled={taskMutationPending}
            >
              删除任务
            </Button>
            <div className="task-edit-footer-actions">
              <Button
                onClick={() => setEditTarget(null)}
                disabled={taskMutationPending}
              >
                取消
              </Button>
              <Button
                type="primary"
                loading={taskMutationPending}
                disabled={!editTitle.trim() || taskMutationPending}
                onClick={handleSaveTaskEdit}
              >
                保存修改
              </Button>
            </div>
          </div>
        }
      >
        <div className="task-form">
          <label>
            <span>任务名</span>
            <Input
              value={editTitle}
              onChange={(event) => setEditTitle(event.target.value)}
              placeholder="例：整理比赛材料"
              maxLength={40}
            />
          </label>
          <label>
            <span>截止时间</span>
            <DatePicker
              value={editDeadline}
              onChange={(value) => {
                if (value) {
                  setEditDeadline(value);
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
              value={editPriority}
              onChange={(value: Priority) => setEditPriority(value)}
              options={[
                { value: 'low', label: '低' },
                { value: 'medium', label: '中' },
                { value: 'high', label: '高' },
                { value: 'urgent', label: '紧急' },
              ]}
              style={{ width: '100%' }}
            />
          </label>
          <p className="adjust-hint">
            修改后会重置校验状态和确认状态，需要重新确认写入。
          </p>
        </div>
      </Modal>

      <Modal
        title="删除任务"
        open={Boolean(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
        onOk={confirmDeleteTask}
        okText="确认删除"
        cancelText="取消"
        confirmLoading={taskMutationPending}
        okButtonProps={{ danger: true, disabled: taskMutationPending }}
      >
        <p className="delete-confirm-text">
          确定删除「{deleteTarget?.taskTitle}」吗？它占用的时间也会一起空出来。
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
