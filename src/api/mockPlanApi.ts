import type { PlanBlock, PlanDay } from '../types';

export interface PlanRequest {
  text: string;
  days: PlanDay[];
  /** 重试时跳过模拟错误，验证错误态可恢复 */
  bypassError?: boolean;
}

export type PlanApiResult =
  | { status: 'created'; block: PlanBlock; reply: string }
  | { status: 'duplicate'; blockId: string; reply: string }
  | { status: 'needs_info'; reply: string; quickReplies: string[] }
  | { status: 'chat'; reply: string; quickReplies?: string[] };

export type MockApiErrorCode = 'NETWORK' | 'TIMEOUT' | 'SERVER';

export class MockApiError extends Error {
  code: MockApiErrorCode;

  constructor(code: MockApiErrorCode, message: string) {
    super(message);
    this.name = 'MockApiError';
    this.code = code;
  }
}

const PRIORITY_TEXT = {
  high: '高',
  medium: '中',
  low: '低',
} as const;

const WEEKDAY_INDEX: Record<string, number> = {
  一: 0,
  二: 1,
  三: 2,
  四: 3,
  五: 4,
  六: 5,
  日: 6,
  天: 6,
};

const wait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

function toClock(minutes: number): string {
  const hour = Math.floor(minutes / 60);
  const minute = minutes % 60;
  return `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
}

function overlaps(
  start: number,
  end: number,
  otherStart: number,
  otherEnd: number,
): boolean {
  return start < otherEnd && otherStart < end;
}

function resolveDay(text: string, days: PlanDay[]): PlanDay | null {
  const weekday = text.match(/(?:周|星期)([一二三四五六日天])/);
  if (weekday) {
    return days[WEEKDAY_INDEX[weekday[1]]] ?? null;
  }

  const todayIndex = days.findIndex((day) => day.date === '2026-10-29');
  const base = todayIndex >= 0 ? todayIndex : 3;

  if (/今天|今晚/.test(text)) {
    return days[base] ?? null;
  }
  if (/明天|明晚/.test(text)) {
    return days[base + 1] ?? null;
  }
  if (/后天/.test(text)) {
    return days[base + 2] ?? null;
  }
  return null;
}

function parseTitle(text: string): string {
  if (/人工智能实验报告|AI\s*实验报告/i.test(text)) {
    return 'AI 实验报告';
  }
  if (/开会|会议/.test(text)) {
    return '会议';
  }
  if (/健身|运动|跑步/.test(text)) {
    return '健身';
  }
  if (/实验报告|报告/.test(text)) {
    return '报告';
  }
  if (/论文/.test(text)) {
    return '论文';
  }
  if (/作业/.test(text)) {
    return '作业';
  }
  if (/面试/.test(text)) {
    return '面试';
  }

  const cleaned = text
    .replace(/今天|明天|后天|今晚|明晚/g, '')
    .replace(/(?:周|星期)[一二三四五六日天]/g, '')
    .replace(/上午|下午|晚上|中午|早上|傍晚/g, '')
    .replace(/\d{1,2}\s*[:：点]\s*\d{0,2}/g, '')
    .replace(/\d+(?:\.\d+)?\s*个?\s*小时/g, '')
    .replace(/半小时/g, '')
    .replace(/帮我|请|需要|要|得|安排|排一下|排|交|完成|做|写|准备|一个|一下|之前|前/g, '')
    .replace(/[，。！？、,.!?]/g, '')
    .trim();

  return cleaned.slice(0, 14);
}

function parseDuration(text: string): { minutes: number; estimated: boolean } {
  if (/半小时/.test(text)) {
    return { minutes: 30, estimated: false };
  }

  const matched = text.match(/(\d+(?:\.\d+)?)\s*个?\s*小时/);
  if (matched) {
    const minutes = Math.round(Number(matched[1]) * 60);
    return { minutes: Math.min(240, Math.max(30, minutes)), estimated: false };
  }

  if (/报告|论文/.test(text)) {
    return { minutes: 120, estimated: true };
  }
  if (/复习|作业/.test(text)) {
    return { minutes: 90, estimated: true };
  }
  if (/会议|开会|面试/.test(text)) {
    return { minutes: 60, estimated: true };
  }
  if (/健身|运动|跑步/.test(text)) {
    return { minutes: 90, estimated: true };
  }
  return { minutes: 60, estimated: true };
}

function preferredStart(text: string, title: string): number {
  const isAfternoon = /下午|晚上|傍晚|今晚|明晚/.test(text);
  const matched = text.match(/(\d{1,2})\s*[:：点]\s*(\d{1,2})?/);

  if (matched) {
    let hour = Number(matched[1]);
    const minute = Number(matched[2] ?? 0);
    if (isAfternoon && hour < 12) {
      hour += 12;
    }
    return hour * 60 + minute;
  }

  if (/上午|早上/.test(text)) {
    return 9 * 60;
  }
  if (/会议/.test(title)) {
    return /晚上|今晚|明晚|傍晚/.test(text) ? 19 * 60 : 14 * 60;
  }
  if (/健身/.test(title)) {
    return /晚上|今晚|明晚|傍晚/.test(text) ? 19 * 60 : 15 * 60;
  }
  return 19 * 60;
}

function findFreeSlot(
  blocks: PlanBlock[],
  preferred: number,
  duration: number,
): { start: number; conflict?: PlanBlock } | null {
  const dayStart = 8 * 60;
  const dayEnd = 23 * 60 + 30;

  const fits = (start: number) =>
    start >= dayStart &&
    start + duration <= dayEnd &&
    blocks.every(
      (item) =>
        start + duration <= toMinutes(item.start) ||
        start >= toMinutes(item.end),
    );

  if (fits(preferred)) {
    return { start: preferred };
  }

  const conflict = blocks.find((item) =>
    overlaps(
      preferred,
      preferred + duration,
      toMinutes(item.start),
      toMinutes(item.end),
    ),
  );

  for (let start = preferred + 30; start + duration <= dayEnd; start += 30) {
    if (fits(start)) {
      return { start, conflict };
    }
  }
  for (let start = dayStart; start < preferred; start += 30) {
    if (fits(start)) {
      return { start, conflict };
    }
  }

  return null;
}

function buildPlan(text: string, days: PlanDay[]): PlanApiResult {
  const day = resolveDay(text, days);
  if (!day) {
    return {
      status: 'needs_info',
      reply:
        '我还差一个时间锚点：这件事放在周几？可以带上大概时长，比如“周五下午交报告，大概 2 小时”。',
      quickReplies: ['周五交报告', '明天复习高数', '周三下午开会'],
    };
  }

  const title = parseTitle(text);
  if (!title) {
    return {
      status: 'needs_info',
      reply: `时间我记下了，是${day.label}。但还没听出要做什么，可以补一句“${day.label}交报告”吗？`,
      quickReplies: [`${day.label}交报告`, `${day.label}开会`],
    };
  }

  const existing = day.blocks.find((item) => item.title === title);
  if (existing) {
    return {
      status: 'duplicate',
      blockId: existing.id,
      reply: `计划里已经有「${title}」这张卡了，我帮你选中它，右侧可以看到原来的安排理由。如果要改时间，直接告诉我“把${title}改到${day.label}晚上”。`,
    };
  }

  const { minutes, estimated } = parseDuration(text);
  const preferred = preferredStart(text, title);
  const slot = findFreeSlot(day.blocks, preferred, minutes);

  if (!slot) {
    return {
      status: 'needs_info',
      reply: `${day.label} 从 8:00 到 23:30 已经排满，硬约束不能移动。要不要换到周六或周日？`,
      quickReplies: ['换到周六', '换到周日'],
    };
  }

  const start = toClock(slot.start);
  const end = toClock(slot.start + minutes);
  const priority = /必须|一定|截止|ddl|交|考试|面试/.test(text)
    ? 'high'
    : 'medium';
  const conflictNote = slot.conflict
    ? `原定 ${toClock(preferred)} 与「${slot.conflict.title}」重叠，已顺延到 ${start}，硬约束没有移动。`
    : `已检查${day.label}的课程与固定安排，没有时间冲突。`;

  const block: PlanBlock = {
    id: `mock-${day.date}-${Date.now()}`,
    title,
    date: day.date,
    start,
    end,
    kind: 'task',
    reason: `${day.label} ${start}–${end} 是可用空档，任务来自你的原话“${text}”。当前优先级为${PRIORITY_TEXT[priority]}，按“截止优先 + 连续时段”排入。${conflictNote}`,
    evidence: [
      { source: '用户输入', detail: `“${text}”` },
      {
        source: '排程规则',
        detail: '先锁定硬约束，再按截止时间与优先级匹配连续空档。',
      },
      { source: '冲突检查', detail: conflictNote },
    ],
    confidence: estimated || slot.conflict ? 'medium' : 'high',
    estimated,
    priority,
    conflictNote,
  };

  const estimateText = estimated ? '，时长按同类任务估计，可再调整' : '';
  return {
    status: 'created',
    block,
    reply: `已生成任务卡「${title}」：${day.label} ${start}–${end}（${minutes} 分钟${estimateText}）。${conflictNote} 右侧解释区已同步，可以点开看完整理由。`,
  };
}

/**
 * Mock 版排程 API。
 *
 * - 所有请求至少延迟 1 秒，保证前端能稳定展示 Loading；
 * - 输入包含“模拟报错 / 网络错误 / 断网 / error / fail”时抛出网络错误；
 * - 输入包含“超时 / timeout”时抛出超时错误。
 */
export async function generatePlan(request: PlanRequest): Promise<PlanApiResult> {
  const latency = 1000 + Math.floor(Math.random() * 400);
  await wait(latency);

  const { text, days } = request;

  if (!request.bypassError && /模拟报错|网络错误|断网|error|fail/i.test(text)) {
    throw new MockApiError(
      'NETWORK',
      '网络开小差了：Mock API 没有返回数据，请检查网络后重试。',
    );
  }

  if (!request.bypassError && /超时|timeout/i.test(text)) {
    throw new MockApiError(
      'TIMEOUT',
      '请求超时：Mock API 响应超过 10 秒，请稍后重试。',
    );
  }

  if (/^(你好|您好|hi|hello|谢谢|在吗)/i.test(text.trim())) {
    return {
      status: 'chat',
      reply:
        '你好，我是织时。告诉我“周几 + 做什么 + 大概多久”，我就能把任务排进这一周。',
      quickReplies: ['周五交报告', '明天复习高数', '周三下午开会'],
    };
  }

  return buildPlan(text, days);
}
