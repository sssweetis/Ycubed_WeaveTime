import { useRef, useState } from 'react';
import { Button, Input } from 'antd';
import { ArrowUpOutlined, CompassOutlined } from '@ant-design/icons';
import { samplePrompts } from '../data/mockData';
import AttachmentButton, { AttachmentDropZone } from './AttachmentButton';

interface WelcomeScreenProps {
  onSend: (text: string) => void;
  isReal?: boolean;
  attachmentTypes?: string[];
  attachmentMaxBytes?: number;
  onOpenHelp?: () => void;
}

export default function WelcomeScreen({
  onSend,
  isReal = false,
  attachmentTypes = [],
  attachmentMaxBytes = 64 * 1024,
  onOpenHelp,
}: WelcomeScreenProps) {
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

        <AttachmentDropZone
          types={attachmentTypes}
          maxBytes={attachmentMaxBytes}
          onConfirmTasks={(tasks, promptText) => {
            if (!tasks.length) {
              return;
            }
            submit(promptText);
          }}
        >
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
              <div className="welcome-compose-buttons">
                <AttachmentButton className="welcome-attach-button" />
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
          </div>
        </AttachmentDropZone>

        <div className="welcome-suggestions">
          <p>点一下示例，直接生成计划</p>
          <div>
            {samplePrompts.map((prompt) => (
              <button
                type="button"
                key={prompt}
                className="suggestion-chip"
                onClick={() => submit(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>
        </div>

        {onOpenHelp && (
          <button
            type="button"
            className="welcome-help-link"
            onClick={onOpenHelp}
          >
            第一次使用？查看帮助
          </button>
        )}

        {!isReal && (
          <p className="welcome-note">
            Mock 演示：不会调用真实模型，也不会写入真实日历。
          </p>
        )}
      </div>
    </main>
  );
}
