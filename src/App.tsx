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
  planStats,
  validationChecks,
} from './data/mockData';
import type { ChatMessage, PlanBlock, View } from './types';
import './App.css';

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
      '我把它放进待排池了。线框阶段先用 Mock 计划演示；10/31 接入排程接口后，我会重新校验重叠、依赖、截止与每日负荷，再给你一份带理由的计划。',
    quickReplies: ['优先保实验报告', '先看当前计划'],
  };
}

export default function App() {
  const [view, setView] = useState<View>(() =>
    window.location.hash === '#workspace' ? 'workspace' : 'home',
  );
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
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

  const blocks = useMemo(() => planDays.flatMap((day) => day.blocks), []);
  const selected = useMemo(
    () => blocks.find((item) => item.id === selectedId) ?? null,
    [blocks, selectedId],
  );

  const send = (text: string) => {
    const userMessage: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      text,
    };
    setMessages((previous) => [...previous, userMessage]);
    setPending(true);

    const timer = window.setTimeout(() => {
      setMessages((previous) => [...previous, replyFor(text)]);
      setPending(false);
      if (/实验报告|报告|小时|估/.test(text)) {
        setSelectedId('thu-report');
      }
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
                <strong>{planStats.taskCount}</strong>
                <span>任务块</span>
              </div>
              <div className="stat">
                <strong>{planStats.fixedCount}</strong>
                <span>固定安排</span>
              </div>
              <div className="stat">
                <strong>{planStats.focusHours}h</strong>
                <span>任务时长</span>
              </div>
              <div className="stat is-ok">
                <strong>{planStats.conflicts}</strong>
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
                    `已写入日历：${planStats.taskCount} 个任务块 + ${planStats.fixedCount} 个固定安排。线框阶段不会真正写入，接入日历工具后再开放。（演示）`,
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
              days={planDays}
              selectedId={selectedId}
              onSelect={handleSelect}
            />
            <ExplanationPanel block={selected} checks={validationChecks} />
          </div>

          <p className="workspace-foot">
            织时 WeaveTime · 10/29 前端线框：首页 / 对话区 / 周计划区 / 解释区已就位，Agent
            与日历接口待 10/31 接入。
          </p>
        </main>
      )}
    </div>
  );
}
