import { Avatar, Button, Segmented } from 'antd';
import {
  MessageOutlined,
  PlusOutlined,
  SettingOutlined,
} from '@ant-design/icons';
import type { MockConversation } from '../data/mockData';
import type { PlanMode } from '../types';

interface ChatSidebarProps {
  conversations: MockConversation[];
  activeId: string | null;
  mode: PlanMode;
  onModeChange: (mode: PlanMode) => void;
  onNewChat: () => void;
  onSelect: (conversation: MockConversation) => void;
}

export default function ChatSidebar({
  conversations,
  activeId,
  mode,
  onModeChange,
  onNewChat,
  onSelect,
}: ChatSidebarProps) {
  return (
    <aside className="chat-sidebar" aria-label="对话导航">
      <div className="sidebar-brand">
        <span className="sidebar-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" role="presentation">
            <path d="M4 8h24M4 16h24M4 24h24" />
            <path d="M9 4v24M16 4v24M23 4v24" />
          </svg>
        </span>
        <div>
          <strong>织时</strong>
          <span>WeaveTime</span>
        </div>
      </div>

      <Button
        type="primary"
        icon={<PlusOutlined />}
        className="new-chat-button"
        onClick={onNewChat}
      >
        新建对话
      </Button>

      <div className="sidebar-section">
        <p className="sidebar-section-title">今天</p>
        <ul className="conversation-list">
          {conversations.slice(0, 1).map((conversation) => (
            <li key={conversation.id}>
              <button
                type="button"
                className={`conversation-item${
                  activeId === conversation.id ? ' is-active' : ''
                }`}
                onClick={() => onSelect(conversation)}
                aria-current={activeId === conversation.id ? 'true' : undefined}
              >
                <MessageOutlined />
                <span>
                  <strong>{conversation.title}</strong>
                  <em>{conversation.preview}</em>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="sidebar-section sidebar-history">
        <p className="sidebar-section-title">最近</p>
        <ul className="conversation-list">
          {conversations.slice(1).map((conversation) => (
            <li key={conversation.id}>
              <button
                type="button"
                className={`conversation-item${
                  activeId === conversation.id ? ' is-active' : ''
                }`}
                onClick={() => onSelect(conversation)}
                aria-current={activeId === conversation.id ? 'true' : undefined}
              >
                <MessageOutlined />
                <span>
                  <strong>{conversation.title}</strong>
                  <em>{conversation.preview}</em>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-mode">
          <Segmented
            size="small"
            block
            value={mode}
            options={[
              { label: 'Mock', value: 'mock' },
              { label: '真实', value: 'real' },
            ]}
            onChange={(value) => onModeChange(value as PlanMode)}
          />
        </div>
        <div className="sidebar-user">
          <Avatar size={30} className="sidebar-avatar">
            任
          </Avatar>
          <div>
            <strong>任俊瑶</strong>
            <span>Y_Cubed · 前端</span>
          </div>
          <button type="button" className="sidebar-settings" aria-label="设置">
            <SettingOutlined />
          </button>
        </div>
      </div>
    </aside>
  );
}
