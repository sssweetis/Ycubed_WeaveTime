import { useMemo, useState } from 'react';
import { Button, Segmented } from 'antd';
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
import { MockApiError, generatePlan } from './api/mockPlanApi';
import { RealPlanApiError, requestRealPlan } from './api/realPlanApi';
import { adaptPlanResponse } from './api/contractAdapter';
import { demoPlanResponse, initialMessages } from './data/mockData';
import { mockBlockState } from './data/mockCardState';
import type {
  ChatMessage,
  PlanBlockView,
  PlanMode,
  PlanResponse,
  ValidationStatus,
  View,
} from './types';
import './App.css';

const validationLabel: Record<ValidationStatus, string> = {
  not_run: '未校验',
  pass: '校验通过',
  fail: '校验未通过',
};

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

  const plan = useMemo(
    () => adaptPlanResponse(response, mockBlockState),
    [response],
  );
  const selected =
    plan.blocks.find((block) => block.key === selectedKey) ?? null;

  const navigate = (next: View) => {
    setView(next);
    window.history.replaceState(null, '', next === 'workspace' ? '#workspace' : '#');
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
      const nextPlan = adaptPlanResponse(nextResponse, mockBlockState);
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
    } catch (error) {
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

          {plan.needConfirmation && !confirmed && (
            <div className="confirm-bar" role="status">
              <WarningOutlined />
              <span>
                {unplacedCount > 0
                  ? `计划中有 ${unplacedCount} 个未排任务（${unplacedTitles}），需要确认处理方式。`
                  : '计划已生成但尚未确认，请核对后点击“确认写入”。'}
              </span>
            </div>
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
    </div>
  );
}
