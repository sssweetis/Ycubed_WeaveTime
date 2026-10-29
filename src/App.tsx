import { useEffect, useMemo, useRef, useState } from 'react';
import { Button } from 'antd';
import { CheckOutlined, CloseOutlined, ReloadOutlined } from '@ant-design/icons';
import AppHeader from './components/AppHeader';
import LandingPage from './components/LandingPage';
import ChatPanel from './components/ChatPanel';
import WeekPlanBoard from './components/WeekPlanBoard';
import ExplanationPanel from './components/ExplanationPanel';
import {
  defaultSelectedId,
  initialMessages,
  planDays,
} from './data/mockData';
import type { ChatMessage, CheckItem, PlanBlock, PlanDay, View } from './types';
import './App.css';

const DEMO_TODAY = '2026-10-29';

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

const PRIORITY_TEXT = {
  high: '高',
  medium: '中',
  low: '低',
} as const;

type MockOutcome =
  | { type: 'task'; block: PlanBlock; reply: string }
  | { type: 'duplicate'; blockId: string; reply: string }
  | { type: 'ask'; reply: string; quickReplies: string[] };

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

function countHardOverlaps(blocks: PlanBlock[]): number {
  const fixed = blocks.filter((item) => item.kind === 'hard');
  let count = 0;

  for (let index = 0; index < fixed.length; index += 1) {
    for (let next = index + 1; next < fixed.length; next += 1) {
      if (
        fixed[index].date === fixed[next].date &&
        overlaps(
          toMinutes(fixed[index].start),
          toMinutes(fixed[index].end),
          toMinutes(fixed[next].start),
          toMinutes(fixed[next].end),
        )
      ) {
        count += 1;
      }
    }
  }

  return count;
}

function resolveDay(text: string, days: PlanDay[]): PlanDay | null {
  const weekday = text.match(/(?:周|星期)([一二三四五六日天])/);
  if (weekday) {
    return days[WEEKDAY_INDEX[weekday[1]]] ?? null;
  }

  const todayIndex = days.findIndex((day) => day.date === DEMO_TODAY);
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

function createMockOutcome(text: string, days: PlanDay[]): MockOutcome | null {
  if (/^(你好|您好|hi|hello|谢谢|在吗)/i.test(text.trim())) {
    return null;
  }

  const day = resolveDay(text, days);
  if (!day) {
    return {
      type: 'ask',
      reply:
        '我还差一个时间锚点：这件事放在周几？可以带上大概时长，比如“周五下午交报告，大概 2 小时”。',
      quickReplies: ['周五交报告', '明天复习高数', '周三下午开会'],
    };
  }

  const title = parseTitle(text);
  if (!title) {
    return {
      type: 'ask',
      reply: `时间我记下了，是${day.label}。但还没听出要做什么，可以补一句“${day.label}交报告”吗？`,
      quickReplies: [`${day.label}交报告`, `${day.label}开会`],
    };
  }

  const existing = day.blocks.find((item) => item.title === title);
  if (existing) {
    return {
      type: 'duplicate',
      blockId: existing.id,
      reply: `计划里已经有「${title}」这张卡了，我帮你选中它，右侧可以看到原来的安排理由。如果要改时间，直接告诉我“把${title}改到${day.label}晚上”。`,
    };
  }

  const { minutes, estimated } = parseDuration(text);
  const preferred = preferredStart(text, title);
  const slot = findFreeSlot(day.blocks, preferred, minutes);

  if (!slot) {
    return {
      type: 'ask',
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
    type: 'task',
    block,
    reply: `已生成任务卡「${title}」：${day.label} ${start}–${end}（${minutes} 分钟${estimateText}）。${conflictNote} 右侧解释区已同步，可以点开看完整理由。`,
  };
}

function addBlockToDays(days: PlanDay[], block: PlanBlock): PlanDay[] {
  return days.map((day) => {
    if (day.date !== block.date) {
      return day;
    }
    return {
      ...day,
      blocks: [...day.blocks, block].sort(
        (a, b) => toMinutes(a.start) - toMinutes(b.start),
      ),
    };
  });
}

function replyFor(text: string): ChatMessage {
  const id = `a-${Date.now()}`;

  if (/^(4|四)\s*小时/.test(text)) {
    return {
      id,
      role: 'agent',
      text:
        '好，按 4 小时排。我会拆成两段放在周四下午与周五上午，避开组会和课程；社团与 23:30 熄灯继续作为硬约束锁定。',
    };
  }

  if (/^(6|六)\s*小时|改成\s*6\s*小时/.test(text)) {
    return {
      id,
      role: 'agent',
      text:
        '好，按 6 小时排。计划拆成 3 段：周四 16:30–18:30、周五 09:50–11:20、周五 13:30–15:30，18:00 前保留 2.5 小时缓冲。点右侧任一色块可以看理由。',
    };
  }

  if (/不确定|帮我估|按\s*5\s*小时/.test(text)) {
    return {
      id,
      role: 'agent',
      text:
        '那我按 5 小时、中等置信度排，并在计划里标注“系统估计”。如果今晚实际超出，我只会挪动受影响的那一段，不重排整周。',
      quickReplies: ['按 5 小时先排', '改成 6 小时'],
    };
  }

  if (/每天|上限|最多|别.*排|太满/.test(text)) {
    return {
      id,
      role: 'agent',
      text:
        '收到，我会把它记为软偏好：每天任务总量尽量不超过 4 小时，超限时先提示，不擅自排到凌晨。这个偏好会在下一次排程时一起校验。',
    };
  }

  if (/会议|临时|冲突|变更|推迟|提前|取消|改/.test(text)) {
    return {
      id,
      role: 'agent',
      text:
        '收到变更。我会先判断它是否触碰硬约束：如果只是新增一个会议，只移动与它重叠的块；如果要改截止时间这类硬约束，我会先向你确认，再重排。',
      quickReplies: ['只移动冲突的块', '先看改动量'],
    };
  }

  return {
    id,
    role: 'agent',
    text:
      '我先把这句话记下来了。要生成任务卡，给我一个时间锚点就行，比如“周五下午交报告，大概 2 小时”。',
    quickReplies: ['周五交报告', '明天复习高数', '周三下午开会'],
  };
}

export default function App() {
  const [view, setView] = useState<View>(() =>
    window.location.hash === '#workspace' ? 'workspace' : 'home',
  );
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [days, setDays] = useState<PlanDay[]>(planDays);
  const [selectedId, setSelectedId] = useState<string | null>(defaultSelectedId);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const timers = useRef<number[]>([]);

  const navigate = (next: View) => {
    setView(next);
    window.history.replaceState(null, '', next === 'workspace' ? '#workspace' : '#');
  };

  useEffect(() => {
    const pendingTimers = timers.current;
    return () => {
      pendingTimers.forEach((timer) => window.clearTimeout(timer));
    };
  }, []);

  const blocks = useMemo(() => days.flatMap((day) => day.blocks), [days]);
  const selected = useMemo(
    () => blocks.find((item) => item.id === selectedId) ?? null,
    [blocks, selectedId],
  );

  const stats = useMemo(() => {
    const movable = blocks.filter((item) => item.kind !== 'hard');
    const fixed = blocks.filter((item) => item.kind === 'hard');
    const minutes = movable.reduce(
      (total, item) => total + toMinutes(item.end) - toMinutes(item.start),
      0,
    );

    return {
      taskCount: movable.length,
      fixedCount: fixed.length,
      focusHours: (minutes / 60).toFixed(1),
      conflicts: countHardOverlaps(blocks),
    };
  }, [blocks]);

  const checks = useMemo<CheckItem[]>(() => {
    const fixed = blocks.filter((item) => item.kind === 'hard');
    const conflictCount = countHardOverlaps(blocks);
    const loads = days.map((day) => ({
      label: day.label,
      minutes: day.blocks
        .filter((item) => item.kind !== 'hard')
        .reduce(
          (total, item) => total + toMinutes(item.end) - toMinutes(item.start),
          0,
        ),
    }));
    const maxLoad = loads.reduce(
      (max, item) => (item.minutes > max.minutes ? item : max),
      { label: '—', minutes: 0 },
    );

    return [
      {
        label: '硬约束',
        state: conflictCount > 0 ? 'warn' : 'pass',
        detail:
          conflictCount > 0
            ? `${fixed.length} 个固定安排中有 ${conflictCount} 处重叠，需要人工确认。`
            : `${fixed.length} 个固定安排无重叠，锁定块均未被移动。`,
      },
      {
        label: '截止时间',
        state: 'pass',
        detail: '截止标记保留在计划中；新增任务只在当天空档内排入，不覆盖截止。',
      },
      {
        label: '依赖顺序',
        state: 'pass',
        detail: '报告初稿 → 主体 → 收尾顺序正确，前置任务均早于后继任务。',
      },
      {
        label: '每日负荷',
        state: maxLoad.minutes > 360 ? 'warn' : 'pass',
        detail: `任务负荷最高为${maxLoad.label} ${(maxLoad.minutes / 60).toFixed(1)}h，${
          maxLoad.minutes > 360 ? '超过 6h 上限，建议减量或顺延。' : '未超过 6h 上限。'
        }`,
      },
      {
        label: '休息间隔',
        state: 'warn',
        detail: '周三 21:15–23:00 连续 105 分钟，超过 90 分钟建议休息值，仅提示不阻断。',
      },
    ];
  }, [blocks, days]);

  const send = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) {
      return;
    }

    const userMessage: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      text: trimmed,
    };
    setMessages((previous) => [...previous, userMessage]);
    setPending(true);

    const isQuickReply =
      /^(4|四)\s*小时|^(6|六)\s*小时|不确定|帮我估|按\s*5\s*小时|改成\s*6\s*小时/.test(
        trimmed,
      );
    const isPreference = /每天|上限|最多|别.*排|太满/.test(trimmed);
    const outcome = isQuickReply || isPreference
      ? null
      : createMockOutcome(trimmed, days);

    const timer = window.setTimeout(() => {
      if (outcome?.type === 'task') {
        setDays((previous) => addBlockToDays(previous, outcome.block));
        setSelectedId(outcome.block.id);
        setConfirmed(false);
        setNotice('');
        setMessages((previous) => [
          ...previous,
          { id: `a-${Date.now()}`, role: 'agent', text: outcome.reply },
        ]);
      } else if (outcome?.type === 'duplicate') {
        setSelectedId(outcome.blockId);
        setMessages((previous) => [
          ...previous,
          { id: `a-${Date.now()}`, role: 'agent', text: outcome.reply },
        ]);
      } else if (outcome?.type === 'ask') {
        setMessages((previous) => [
          ...previous,
          {
            id: `a-${Date.now()}`,
            role: 'agent',
            text: outcome.reply,
            quickReplies: outcome.quickReplies,
          },
        ]);
      } else {
        setMessages((previous) => [...previous, replyFor(trimmed)]);
        if (/实验报告|报告|小时|估/.test(trimmed)) {
          setSelectedId('thu-report');
        }
      }
      setPending(false);
    }, 520);
    timers.current.push(timer);
  };

  const handlePickPrompt = (prompt: string) => {
    navigate('workspace');
    send(prompt);
  };

  const handleSelect = (block: PlanBlock) => {
    setSelectedId(block.id);
  };

  return (
    <div className="app-shell">
      <AppHeader view={view} onNavigate={navigate} />

      {view === 'home' ? (
        <LandingPage onStart={() => navigate('workspace')} onPickPrompt={handlePickPrompt} />
      ) : (
        <main className="workspace">
          <div className="workspace-top">
            <div className="workspace-title">
              <p className="eyebrow">WEEK 44 · 2026</p>
              <h1>
                本周计划
                <span className="week-range">10/26 – 11/01</span>
              </h1>
              <p className="workspace-sub">
                {confirmed
                  ? '计划已确认 · 硬约束已锁定 · 所有理由可追溯'
                  : '计划待确认 · 硬约束已锁定 · 所有理由可追溯'}
              </p>
            </div>

            <div className="workspace-stats" aria-label="本周概览">
              <div className="stat">
                <strong>{stats.taskCount}</strong>
                <span>任务块</span>
              </div>
              <div className="stat">
                <strong>{stats.fixedCount}</strong>
                <span>固定安排</span>
              </div>
              <div className="stat">
                <strong>{stats.focusHours}h</strong>
                <span>任务时长</span>
              </div>
              <div className="stat is-ok">
                <strong>{stats.conflicts}</strong>
                <span>硬约束冲突</span>
              </div>
            </div>

            <div className="workspace-actions">
              <Button
                icon={<ReloadOutlined />}
                onClick={() => {
                  setConfirmed(false);
                  setNotice('已按当前约束重新校验：0 处硬约束冲突，计划未改变。（线框演示）');
                }}
              >
                重新生成
              </Button>
              <Button
                type="primary"
                icon={<CheckOutlined />}
                disabled={confirmed}
                onClick={() => {
                  setConfirmed(true);
                  setNotice(
                    `已写入日历：${stats.taskCount} 个任务块 + ${stats.fixedCount} 个固定安排。线框阶段不会真正写入，接入日历工具后再开放。（演示）`,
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

          <div className="workspace-grid">
            <ChatPanel messages={messages} pending={pending} onSend={send} />
            <WeekPlanBoard
              days={days}
              selectedId={selectedId}
              onSelect={handleSelect}
            />
            <ExplanationPanel block={selected} checks={checks} />
          </div>

          <p className="workspace-foot">
            织时 WeaveTime · 10/30 前端联调：输入一句话即可生成 Mock 任务卡，点击色块联动解释区。
          </p>
        </main>
      )}
    </div>
  );
}
