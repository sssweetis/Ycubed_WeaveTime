import demoResponse from '../../examples/demo-response-1031.json';
import type {
  ChatMessage,
  ConversationPhase,
  PlanMode,
  PlanResponse,
} from '../types';

/** 对外 Mock 的唯一来源：examples/demo-response-1031.json */
export const demoPlanResponse = demoResponse as PlanResponse;

export const initialMessages: ChatMessage[] = [
  {
    id: 'm-1',
    role: 'user',
    text:
      '今天是 2026-10-31，未来 7 天是 10 月 31 日至 11 月 6 日。请直接生成任务和一周计划，不再追问。',
  },
  {
    id: 'm-2',
    role: 'agent',
    text: demoPlanResponse.assistant_message,
  },
];

export const samplePrompts = [
  '周五下午交实验报告，大概 2 小时',
  '下周三上午开会 1 小时',
  '这周六整理比赛材料，3 小时',
  '本周复习 6 小时怎么排',
];

export interface MockConversation {
  id: string;
  title: string;
  preview: string;
  time: string;
  messages: ChatMessage[];
  mode?: PlanMode;
  updatedAt?: number;
  response?: PlanResponse;
  confirmed?: boolean;
  confirmedKeys?: string[];
  sessionId?: string;
  proposalId?: string;
  proposalVersion?: number;
  proposalExpiresAt?: string;
  phase?: ConversationPhase;
}

export const mockConversations: MockConversation[] = [
  {
    id: 'c1',
    title: '本周计划生成',
    preview: '周五交报告，已生成计划',
    time: '今天',
    messages: initialMessages,
  },
  {
    id: 'c2',
    title: '比赛材料冲突检查',
    preview: '发现 1 个计划块冲突',
    time: '昨天',
    messages: [
      {
        id: 'h2-1',
        role: 'user',
        text: '检查一下华为比赛材料有没有时间冲突。',
      },
      {
        id: 'h2-2',
        role: 'agent',
        text: '已检查：华为比赛材料与已有安排在 11/05 19:00 附近存在冲突，请在周计划中查看红色提示。',
      },
    ],
  },
  {
    id: 'c3',
    title: '未排项调整',
    preview: '学习20小时 → 5 小时',
    time: '11/5',
    messages: [
      {
        id: 'h3-1',
        role: 'user',
        text: '学习20小时排不下，帮我调整。',
      },
      {
        id: 'h3-2',
        role: 'agent',
        text: '已把任务缩短为 5 小时并重新排入计划，未排项已清空。',
      },
    ],
  },
];

