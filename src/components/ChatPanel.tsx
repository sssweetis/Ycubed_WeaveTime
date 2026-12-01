import { useEffect, useRef, useState } from 'react';
import { Button, Input, Popconfirm, Spin, Tooltip, message as antdMessage } from 'antd';
import type { TextAreaRef } from 'antd/es/input/TextArea';
import {
  BugOutlined,
  CalendarOutlined,
  CopyOutlined,
  DeleteOutlined,
  EditOutlined,
  ReloadOutlined,
  SendOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import type { ChatMessage, ClarifyingQuestion, ConversationPhase } from '../types';
import { humanizeAgentText } from '../data/chatCopy';
import AttachmentButton, { AttachmentDropZone } from './AttachmentButton';

export interface ChatPlanSummary {
  rangeLabel: string;
  taskCount: number;
  blockCount: number;
  unscheduledCount: number;
  validationText: string;
  confirmed: boolean;
  stale?: boolean;
}

const phaseLabel: Record<ConversationPhase, string> = {
  clarification: '澄清中',
  proposal: '方案待确认',
  negotiation: '协商中',
  confirmed: '已确认',
};

const DRAFT_STORAGE_KEY = 'weavetime.chatDraft.v1';

interface ChatPanelProps {
  messages: ChatMessage[];
  questions: ClarifyingQuestion[];
  pending: boolean;
  planSummary?: ChatPlanSummary;
  isReal?: boolean;
  attachmentTypes?: string[];
  attachmentMaxBytes?: number;
  phase?: ConversationPhase;
  canConfirm?: boolean;
  onOpenPlan?: () => void;
  onConfirmPlan?: () => void;
  onAdjustPlan?: () => void;
  onSend: (text: string) => void;
  onRetry?: () => void;
  onDeleteMessage?: (message: ChatMessage) => void;
  onEditAndRegenerate?: (message: ChatMessage) => void;
}

export default function ChatPanel({
  messages,
  questions,
  pending,
  planSummary,
  isReal = false,
  attachmentTypes = [],
  attachmentMaxBytes = 64 * 1024,
  phase = 'negotiation',
  canConfirm = false,
  onOpenPlan,
  onConfirmPlan,
  onAdjustPlan,
  onSend,
  onRetry,
  onDeleteMessage,
  onEditAndRegenerate,
}: ChatPanelProps) {
  const [draft, setDraft] = useState(() => {
    if (messages.length === 0) {
      return '';
    }
    try {
      return window.sessionStorage.getItem(DRAFT_STORAGE_KEY) ?? '';
    } catch {
      return '';
    }
  });
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<TextAreaRef>(null);

  useEffect(() => {
    try {
      if (draft) {
        window.sessionStorage.setItem(DRAFT_STORAGE_KEY, draft);
      } else {
        window.sessionStorage.removeItem(DRAFT_STORAGE_KEY);
      }
    } catch {
      // 浏览器禁用 sessionStorage 时忽略，不影响当前会话输入。
    }
  }, [draft]);

  useEffect(() => {
    const node = listRef.current;
    if (!node) {
      return;
    }
    const reduceMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)',
    ).matches;
    const frame = window.requestAnimationFrame(() => {
      const behavior = reduceMotion ? 'auto' : 'smooth';
      // 桌面端消息区内部滚动；移动端整页滚动时同步滚到最新消息。
      const listScrollable = node.scrollHeight > node.clientHeight + 1;
      if (listScrollable) {
        node.scrollTo({ top: node.scrollHeight, behavior });
        return;
      }
      const stage = node.closest<HTMLElement>('.chat-stage');
      if (stage && stage.scrollHeight > stage.clientHeight + 1) {
        stage.scrollTo({ top: stage.scrollHeight, behavior });
        return;
      }
      window.scrollTo({
        top: document.documentElement.scrollHeight,
        behavior,
      });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [messages, pending, questions]);

  const focusComposer = () => {
    window.requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
  };

  const submit = () => {
    const text = draft.trim();
    if (!text) {
      return;
    }
    onSend(text);
    setDraft('');
    focusComposer();
  };

  const copyMessage = async (text: string) => {
    const copyWithFallback = () => {
      const area = document.createElement('textarea');
      area.value = text;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(area);
      if (!ok) {
        throw new Error('copy failed');
      }
    };

    try {
      if (navigator.clipboard?.writeText) {
        try {
          await navigator.clipboard.writeText(text);
        } catch {
          copyWithFallback();
        }
      } else {
        copyWithFallback();
      }
      antdMessage.success('已复制');
    } catch {
      antdMessage.error('复制失败，请手动选择文本');
    }
  };

  const lastMessage = messages[messages.length - 1];
  const lastUserMessage = [...messages]
    .reverse()
    .find((message) => message.role === 'user');
  const showQuestions =
    !pending &&
    !lastMessage?.isError &&
    questions.length > 0 &&
    (planSummary?.unscheduledCount ?? 0) === 0;

  return (
    <section className="panel chat-panel" aria-labelledby="chat-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">NEGOTIATE</p>
          <h2 id="chat-title">对话区</h2>
        </div>
        <span className="panel-badge">
          <i className="status-dot" />
          在线
        </span>
      </div>

      <div className="chat-list" ref={listRef}>
        {messages.map((message, index) => {
          const isLast = index === messages.length - 1;
          const isLastUser = lastUserMessage?.id === message.id;
          const taskLinked =
            message.role === 'user' &&
            ((message.createdTaskIds?.length ?? 0) > 0 ||
              (message.createdBlockKeys?.length ?? 0) > 0);
          const displayText =
            message.role === 'agent'
              ? humanizeAgentText(message.text)
              : message.text;
          return (
            <div
              className={`chat-row ${message.role === 'user' ? 'is-user' : 'is-agent'}`}
              key={message.id}
            >
              <span className="chat-avatar" aria-hidden="true">
                {message.role === 'user' ? '我' : '织'}
              </span>
              <div className="chat-body">
                <div className={`chat-bubble${message.isError ? ' is-error' : ''}`}>
                  {message.isError && (
                    <span className="chat-error-head">
                      <WarningOutlined /> 这次没有生成成功
                    </span>
                  )}
                  {displayText}
                  {message.isError && (
                    <span className="chat-error-hint">
                      可以直接重试，或继续输入新的安排，对话不会中断。
                    </span>
                  )}
                  {message.isError && isLast && onRetry && (
                    <button type="button" className="retry-button" onClick={onRetry}>
                      <ReloadOutlined /> 重新试一次
                    </button>
                  )}
                </div>
                <div className="chat-tools">
                  <button
                    type="button"
                    className="chat-copy"
                    onClick={() => void copyMessage(displayText)}
                    aria-label="复制消息"
                    title="复制"
                  >
                    <CopyOutlined />
                  </button>
                  {isLastUser && onEditAndRegenerate && (
                    <button
                      type="button"
                      className="chat-copy"
                      onClick={() => {
                        setDraft(message.text);
                        focusComposer();
                        onEditAndRegenerate(message);
                      }}
                      aria-label="修改并重新生成"
                      title="修改并重新生成"
                    >
                      <EditOutlined />
                    </button>
                  )}
                  {onDeleteMessage && (
                    <Popconfirm
                      title={
                        taskLinked
                          ? '删除这条消息会回退后续对话和未确认方案，是否继续？'
                          : '是否删除这条消息？'
                      }
                      okText="删除"
                      cancelText="取消"
                      okButtonProps={{ danger: true }}
                      onConfirm={() => onDeleteMessage(message)}
                      disabled={pending}
                    >
                      <button
                        type="button"
                        className="chat-delete"
                        aria-label="删除这条消息"
                        title="删除消息"
                        disabled={pending}
                      >
                        <DeleteOutlined />
                      </button>
                    </Popconfirm>
                  )}
                </div>
              </div>
            </div>
          );
        })}

        {planSummary &&
          !pending &&
          questions.length === 0 &&
          (planSummary.taskCount > 0 || planSummary.blockCount > 0) && (
          <div className="chat-plan-card">
            <span className="chat-plan-icon" aria-hidden="true">
              <CalendarOutlined />
            </span>
            <div className="chat-plan-copy">
              <div className="chat-plan-head">
                <strong>本周计划</strong>
                <span>{planSummary.rangeLabel}</span>
                {planSummary.stale ? (
                  <em className="is-stale">计划已过期</em>
                ) : planSummary.confirmed ? (
                  <em>已确认</em>
                ) : (
                  <em className={`stage-${phase}`}>{phaseLabel[phase]}</em>
                )}
              </div>
              <p>
                {phase === 'proposal'
                  ? '方案待确认：'
                  : phase === 'negotiation'
                    ? '协商中：'
                    : phase === 'confirmed'
                      ? '已确认：'
                      : ''}
                {planSummary.taskCount} 件事 · {planSummary.blockCount} 段安排 ·{' '}
                {planSummary.validationText}
                {planSummary.unscheduledCount > 0 && (
                  <b> · {planSummary.unscheduledCount} 件还没排下</b>
                )}
              </p>
              {phase === 'proposal' && !planSummary.stale && (
                <p className="chat-plan-hint">
                  {canConfirm
                    ? '确认后我就写进日历。'
                    : '这版还有冲突或没排下的任务，我们先调整一下再确认吧。'}
                </p>
              )}
            </div>
            <div className="chat-plan-actions">
              {phase === 'proposal' && canConfirm && onConfirmPlan && (
                <Button
                  size="small"
                  type="primary"
                  onClick={onConfirmPlan}
                  className="chat-plan-button"
                >
                  确认方案
                </Button>
              )}
              {(phase === 'negotiation' ||
                (phase === 'proposal' && !canConfirm)) && (
                <Button
                  size="small"
                  type="primary"
                  onClick={() => {
                    onAdjustPlan?.();
                  }}
                  className="chat-plan-button"
                >
                  继续调整
                </Button>
              )}
              <Button
                size="small"
                type={phase === 'proposal' ? 'default' : 'primary'}
                onClick={onOpenPlan}
                className="chat-plan-button"
              >
                查看方案
              </Button>
            </div>
          </div>
        )}

        {showQuestions && (
          <div className="clarify-card" role="group" aria-label="需要确认的问题">
            {questions.map((question) => (
              <div className="clarify-item" key={question.id}>
                <p>{question.question}</p>
                {question.options.length > 0 && (
                  <div className="quick-replies">
                    {question.options.map((option) => (
                      <button
                        type="button"
                        className="quick-reply"
                        key={option.id}
                        onClick={() => {
                          onSend(option.label);
                          focusComposer();
                        }}
                      >
                        {option.label}
                      </button>
                    ))}
                  </div>
                )}
                {question.free_input && (
                  <span className="clarify-hint">也可以直接在输入框补充</span>
                )}
              </div>
            ))}
            <p className="clarify-note">
              回答后才会创建任务；当前回答不会写入计划或日历。
            </p>
          </div>
        )}

        {pending && (
          <div className="chat-row is-agent" aria-live="polite">
            <span className="chat-avatar" aria-hidden="true">
              织
            </span>
            <div className="chat-body">
              <div className="chat-bubble loading-bubble">
                <Spin size="small" />
                <em>正在生成计划…</em>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="chat-compose">
        <AttachmentDropZone
          types={attachmentTypes}
          maxBytes={attachmentMaxBytes}
          disabled={pending}
          onConfirmTasks={(tasks, promptText) => {
            if (!tasks.length) {
              return;
            }
            onSend(promptText);
            focusComposer();
          }}
        >
          <div className="compose-box">
            <Input.TextArea
              ref={inputRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="例：周五交报告，大概 2 小时…"
              autoSize={{ minRows: 1, maxRows: 4 }}
              onPressEnter={(event) => {
                if (!event.shiftKey) {
                  event.preventDefault();
                  submit();
                }
              }}
              aria-label="输入你的日程需求"
            />
            <div className="compose-actions">
              {!isReal && (
                <Tooltip title="模拟一次网络错误">
                  <Button
                    type="text"
                    icon={<BugOutlined />}
                    aria-label="模拟网络错误"
                    onClick={() => onSend('模拟报错')}
                    disabled={pending}
                  />
                </Tooltip>
              )}
              <AttachmentButton />
              <Button
                type="primary"
                icon={<SendOutlined />}
                onClick={submit}
                disabled={!draft.trim() || pending}
                loading={pending}
                aria-label="发送"
              />
            </div>
          </div>
        </AttachmentDropZone>
        <p className="compose-hint">
          {isReal
            ? 'Enter 发送 · Shift + Enter 换行'
            : 'Enter 发送 · Shift + Enter 换行 · Mock API 至少加载 1 秒'}
        </p>
      </div>
    </section>
  );
}
