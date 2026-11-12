import { Avatar, Button, Dropdown, Segmented } from 'antd';
import {
  PlusOutlined,
  SettingOutlined,
  UserOutlined,
} from '@ant-design/icons';
import type { MockConversation } from '../data/mockData';
import type { PlanMode } from '../types';

interface ChatSidebarProps {
  conversations: MockConversation[];
  activeId: string | null;
  mode: PlanMode;
  variant?: 'desktop' | 'mobile';
  onModeChange: (mode: PlanMode) => void;
  onNewChat: () => void;
  onSelect: (conversation: MockConversation) => void;
  onClearConversation?: () => void;
  emptyText?: string;
}

export default function ChatSidebar({
  conversations,
  activeId,
  mode,
  variant = 'desktop',
  onModeChange,
  onNewChat,
  onSelect,
  onClearConversation,
  emptyText,
}: ChatSidebarProps) {
  return (
    <aside
      className={`chat-sidebar${variant === 'mobile' ? ' is-mobile' : ''}`}
      aria-label="对话导航"
    >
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

      {conversations.length === 0 ? (
        <div className="sidebar-empty" role="status">
          <strong>{emptyText ?? '暂无记录'}</strong>
          <span>新对话会自动保存在本地</span>
        </div>
      ) : (
        <>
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
                <span>
                  <strong>{conversation.title}</strong>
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
                <span>
                  <strong>{conversation.title}</strong>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
        </>
      )}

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
          <Avatar
            size={30}
            className="sidebar-avatar"
            icon={<UserOutlined />}
            aria-label="用户"
          />
          <div>
            <strong>用户</strong>
          </div>
          <Dropdown
            trigger={['click']}
            placement="topRight"
            menu={{
              items: [
                {
                  key: 'clear',
                  label: '清空当前对话',
                  danger: true,
                },
              ],
              onClick: ({ key }) => {
                if (key === 'clear') {
                  onClearConversation?.();
                }
              },
            }}
          >
            <button
              type="button"
              className="sidebar-settings"
              aria-label="设置"
              title="设置"
            >
              <SettingOutlined />
            </button>
          </Dropdown>
        </div>
      </div>
    </aside>
  );
}
