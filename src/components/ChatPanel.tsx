import { useEffect, useRef, useState } from 'react';
import { Button, Input, Spin, Tooltip, message as antdMessage } from 'antd';
import type { TextAreaRef } from 'antd/es/input/TextArea';
import {
  BugOutlined,
  CalendarOutlined,
  CopyOutlined,
  PaperClipOutlined,
  ReloadOutlined,
  SendOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import type { ChatMessage, ClarifyingQuestion } from '../types';

export interface ChatPlanSummary {
  rangeLabel: string;
  taskCount: number;
  blockCount: number;
  unscheduledCount: number;
  validationText: string;
  confirmed: boolean;
  stale?: boolean;
}

interface ChatPanelProps {
  messages: ChatMessage[];
  questions: ClarifyingQuestion[];
  pending: boolean;
  planSummary?: ChatPlanSummary;
  isReal?: boolean;
  attachmentTypes?: string[];
  onOpenPlan?: () => void;
  onSend: (text: string) => void;
  onRetry?: () => void;
}

export default function ChatPanel({
  messages,
  questions,
  pending,
  planSummary,
  isReal = false,
  attachmentTypes = [],
  onOpenPlan,
  onSend,
  onRetry,
}: ChatPanelProps) {
  const [draft, setDraft] = useState('');
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<TextAreaRef>(null);

  useEffect(() => {
    const node = listRef.current;
    if (!node) {
      return;
    }
    const reduceMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)',
    ).matches;
    const frame = window.requestAnimationFrame(() => {
      node.scrollTo({
        top: node.scrollHeight,
        behavior: reduceMotion ? 'auto' : 'smooth',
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
  const showQuestions =
    !pending && !lastMessage?.isError && questions.length > 0;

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
                  {message.text}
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
                    onClick={() => void copyMessage(message.text)}
                    aria-label="复制消息"
                    title="复制"
                  >
                    <CopyOutlined />
                  </button>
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
                ) : (
                  planSummary.confirmed && <em>已确认</em>
                )}
              </div>
              <p>
                {planSummary.taskCount} 个任务 · {planSummary.blockCount} 个计划块 ·{' '}
                {planSummary.validationText}
                {planSummary.unscheduledCount > 0 && (
                  <b> · {planSummary.unscheduledCount} 个未排</b>
                )}
              </p>
            </div>
            <Button
              size="small"
              type="primary"
              onClick={onOpenPlan}
              className="chat-plan-button"
            >
              查看本周计划
            </Button>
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
            {attachmentTypes.length > 0 && (
              <Tooltip
                title={`后端已支持 ${attachmentTypes.join(
                  ' / ',
                )}，前端上传组件待接入`}
              >
                <Button
                  type="text"
                  size="small"
                  icon={<PaperClipOutlined />}
                  aria-label="添加附件"
                  onClick={() =>
                    antdMessage.info(
                      `后端 capabilities 已支持 ${attachmentTypes.join(
                        ' / ',
                      )}，前端上传组件待接入。`,
                    )
                  }
                  disabled={pending}
                >
                  附件
                </Button>
              </Tooltip>
            )}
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
        <p className="compose-hint">
          {isReal
            ? 'Enter 发送 · Shift + Enter 换行'
            : 'Enter 发送 · Shift + Enter 换行 · Mock API 至少加载 1 秒'}
        </p>
      </div>
    </section>
  );
}
