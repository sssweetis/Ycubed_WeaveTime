import { useRef, useState } from 'react';
import { Button, Input } from 'antd';
import { ArrowUpOutlined, CompassOutlined } from '@ant-design/icons';
import { samplePrompts } from '../data/mockData';

interface WelcomeScreenProps {
  onSend: (text: string) => void;
  isReal?: boolean;
}

export default function WelcomeScreen({ onSend, isReal = false }: WelcomeScreenProps) {
  const [draft, setDraft] = useState('');
  const composerRef = useRef<HTMLDivElement>(null);

  const submit = (text: string) => {
    const value = text.trim();
    if (!value) {
      return;
    }
    onSend(value);
    setDraft('');
  };

  const fillSuggestion = (text: string) => {
    setDraft(text);
    window.requestAnimationFrame(() => {
      const node = composerRef.current?.querySelector('textarea');
      if (node) {
        node.focus();
        node.setSelectionRange(text.length, text.length);
      }
    });
  };

  return (
    <main className="welcome-view">
      <div className="welcome-inner">
        <p className="welcome-eyebrow">
          <CompassOutlined />
          织时 WeaveTime
        </p>

        <h1>
          今天想怎么
          <br />
          安排你的日程？
        </h1>

        <div className="welcome-composer" ref={composerRef}>
          <Input.TextArea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="把课程、DDL、会议直接告诉我…"
            autoSize={{ minRows: 2, maxRows: 6 }}
            onPressEnter={(event) => {
              if (!event.shiftKey) {
                event.preventDefault();
                submit(draft);
              }
            }}
            aria-label="输入你的日程需求"
          />
          <div className="welcome-compose-actions">
            <span>Enter 发送 · Shift + Enter 换行</span>
            <Button
              type="primary"
              shape="circle"
              icon={<ArrowUpOutlined />}
              disabled={!draft.trim()}
              onClick={() => submit(draft)}
              aria-label="开始规划"
            />
          </div>
        </div>

        <div className="welcome-suggestions">
          {samplePrompts.map((prompt) => (
            <button
              type="button"
              key={prompt}
              className="suggestion-chip"
              onClick={() => fillSuggestion(prompt)}
            >
              {prompt}
            </button>
          ))}
        </div>

        {!isReal && (
          <p className="welcome-note">
            Mock 演示：不会调用真实模型，也不会写入真实日历。
          </p>
        )}
      </div>
    </main>
  );
}
