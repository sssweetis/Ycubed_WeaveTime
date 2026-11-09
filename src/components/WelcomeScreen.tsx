import { useState } from 'react';
import { Button, Input } from 'antd';
import { ArrowRightOutlined, SendOutlined } from '@ant-design/icons';
import { samplePrompts } from '../data/mockData';

interface WelcomeScreenProps {
  onSend: (text: string) => void;
}

export default function WelcomeScreen({ onSend }: WelcomeScreenProps) {
  const [draft, setDraft] = useState('');

  const submit = (text: string) => {
    const value = text.trim();
    if (!value) {
      return;
    }
    onSend(value);
    setDraft('');
  };

  return (
    <main className="welcome-view">
      <div className="welcome-inner">
        <div className="welcome-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" role="presentation">
            <path d="M4 8h24M4 16h24M4 24h24" />
            <path d="M9 4v24M16 4v24M23 4v24" />
          </svg>
        </div>

        <p className="welcome-eyebrow">织时 WeaveTime · Mock 模式</p>
        <h1>
          你好，我是织时，
          <br />
          今天想怎么安排你的日程？
        </h1>
        <p className="welcome-lead">
          把课程、DDL、会议和个人目标直接告诉我。我会追问缺失信息，生成一周计划，
          并在排不下时明确告诉你原因。
        </p>

        <div className="welcome-composer">
          <Input.TextArea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="例如：周五交报告，大概 2 小时；周三晚上有社团……"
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
              icon={<SendOutlined />}
              disabled={!draft.trim()}
              onClick={() => submit(draft)}
            >
              开始规划
            </Button>
          </div>
        </div>

        <div className="welcome-suggestions">
          <p>或者从这些开始</p>
          <div>
            {samplePrompts.map((prompt) => (
              <button
                type="button"
                key={prompt}
                className="suggestion-chip"
                onClick={() => submit(prompt)}
              >
                {prompt}
                <ArrowRightOutlined />
              </button>
            ))}
          </div>
        </div>

        <p className="welcome-note">
          当前为 Mock 演示：不会调用真实模型，也不会写入真实日历。
        </p>
      </div>
    </main>
  );
}
