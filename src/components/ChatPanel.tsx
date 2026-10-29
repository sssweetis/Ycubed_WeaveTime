import { useEffect, useRef, useState } from 'react';
import { Button, Input, Tooltip } from 'antd';
import { PaperClipOutlined, SendOutlined } from '@ant-design/icons';
import type { ChatMessage } from '../types';

interface ChatPanelProps {
  messages: ChatMessage[];
  pending: boolean;
  onSend: (text: string) => void;
}

export default function ChatPanel({ messages, pending, onSend }: ChatPanelProps) {
  const [draft, setDraft] = useState('');
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = listRef.current;
    if (node) {
      node.scrollTop = node.scrollHeight;
    }
  }, [messages, pending]);

  const submit = () => {
    const text = draft.trim();
    if (!text) {
      return;
    }
    onSend(text);
    setDraft('');
  };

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
                <div className="chat-bubble">{message.text}</div>
                {isLast && message.quickReplies && message.quickReplies.length > 0 && (
                  <div className="quick-replies" aria-label="快捷回答">
                    {message.quickReplies.map((reply) => (
                      <button
                        type="button"
                        className="quick-reply"
                        key={reply}
                        onClick={() => onSend(reply)}
                      >
                        {reply}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {pending && (
          <div className="chat-row is-agent" aria-live="polite">
            <span className="chat-avatar" aria-hidden="true">
              织
            </span>
            <div className="chat-body">
              <div className="chat-bubble typing">
                <span />
                <span />
                <span />
                <em>正在校验约束…</em>
              </div>
            </div>
          </div>
        )}
      </div>

      <div className="chat-compose">
        <div className="compose-box">
          <Input.TextArea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="例：周五下午交报告，大概 2 小时…"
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
            <Tooltip title="线框阶段：附件解析待接入">
              <Button type="text" icon={<PaperClipOutlined />} aria-label="添加附件" />
            </Tooltip>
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
        <p className="compose-hint">Enter 发送 · Shift + Enter 换行 · Mock 排程会生成任务卡</p>
      </div>
    </section>
  );
}
