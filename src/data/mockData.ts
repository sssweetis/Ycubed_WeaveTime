import demoResponse from '../../examples/demo-response-1031.json';
import type { ChatMessage, PlanResponse } from '../types';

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
  '周五交报告',
  '周六下午开会 1 小时',
  '帮我排一下',
];
