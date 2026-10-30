import { useMemo, useState } from 'react';
import { Button } from 'antd';
import {
  CheckOutlined,
  CloseOutlined,
  ReloadOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import AppHeader from './components/AppHeader';
import LandingPage from './components/LandingPage';
import ChatPanel from './components/ChatPanel';
import WeekPlanBoard from './components/WeekPlanBoard';
import ExplanationPanel from './components/ExplanationPanel';
import { MockApiError, generatePlan } from './api/mockPlanApi';
import {
  defaultSelectedId,
  initialMessages,
  planDays,
} from './data/mockData';
import type { ChatMessage, CheckItem, PlanBlock, PlanDay, View } from './types';
import './App.css';

const wait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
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
  const [apiError, setApiError] = useState<string | null>(null);
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);

  const navigate = (next: View) => {
    setView(next);
    window.history.replaceState(null, '', next === 'workspace' ? '#workspace' : '#');
  };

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

  const send = async (
    text: string,
    options?: { appendUser?: boolean; bypassError?: boolean },
  ) => {
    const trimmed = text.trim();
    if (!trimmed || pending) {
      return;
    }

    if (options?.appendUser !== false) {
      const userMessage: ChatMessage = {
        id: `u-${Date.now()}`,
        role: 'user',
        text: trimmed,
      };
      setMessages((previous) => [...previous, userMessage]);
    }

    setPending(true);
    setApiError(null);

    try {
      const isQuickReply =
        /^(4|四)\s*小时|^(6|六)\s*小时|不确定|帮我估|按\s*5\s*小时|改成\s*6\s*小时/.test(
          trimmed,
        );
      const isPreference = /每天|上限|最多|别.*排|太满/.test(trimmed);

      if (isQuickReply || isPreference) {
        await wait(1000);
        setMessages((previous) => [...previous, replyFor(trimmed)]);
        if (/实验报告|报告|小时|估/.test(trimmed)) {
          setSelectedId('thu-report');
        }
      } else {
        const result = await generatePlan({
          text: trimmed,
          days,
          bypassError: options?.bypassError,
        });

        if (result.status === 'created') {
          setDays((previous) => addBlockToDays(previous, result.block));
          setSelectedId(result.block.id);
          setConfirmed(false);
          setNotice('');
          setMessages((previous) => [
            ...previous,
            { id: `a-${Date.now()}`, role: 'agent', text: result.reply },
          ]);
        } else if (result.status === 'duplicate') {
          setSelectedId(result.blockId);
          setMessages((previous) => [
            ...previous,
            { id: `a-${Date.now()}`, role: 'agent', text: result.reply },
          ]);
        } else if (result.status === 'needs_info') {
          setMessages((previous) => [
            ...previous,
            {
              id: `a-${Date.now()}`,
              role: 'agent',
              text: result.reply,
              quickReplies: result.quickReplies,
            },
          ]);
        } else {
          setMessages((previous) => [
            ...previous,
            {
              id: `a-${Date.now()}`,
              role: 'agent',
              text: result.reply,
              quickReplies: result.quickReplies,
            },
          ]);
        }
      }

      setLastFailedText(null);
    } catch (error) {
      const message =
        error instanceof MockApiError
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

  const handlePickPrompt = (prompt: string) => {
    navigate('workspace');
    void send(prompt);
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

          <div className="workspace-grid">
            <ChatPanel
              messages={messages}
              pending={pending}
              onSend={(text) => void send(text)}
              onRetry={lastFailedText ? retryLastRequest : undefined}
            />
            <WeekPlanBoard
              days={days}
              selectedId={selectedId}
              onSelect={handleSelect}
            />
            <ExplanationPanel block={selected} checks={checks} />
          </div>

          <p className="workspace-foot">
            织时 WeaveTime · 10/31 Mock API：至少 1 秒加载态，支持网络错误与重试。
          </p>
        </main>
      )}
    </div>
  );
}
