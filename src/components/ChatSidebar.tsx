import { Avatar, Button, Dropdown, Segmented } from 'antd';
import {
  DeleteOutlined,
  PlusOutlined,
  SettingOutlined,
  UserOutlined,
} from '@ant-design/icons';
import type { MockConversation } from '../data/mockData';
import type { UserProfile } from '../data/profileStore';
import type { PlanMode } from '../types';

interface ChatSidebarProps {
  conversations: MockConversation[];
  activeId: string | null;
  mode: PlanMode;
  profile: UserProfile;
  variant?: 'desktop' | 'mobile';
  onModeChange: (mode: PlanMode) => void;
  onNewChat: () => void;
  onSelect: (conversation: MockConversation) => void;
  onDeleteConversation?: (conversation: MockConversation) => void;
  onClearConversation?: () => void;
  onClearAllConversations?: () => void;
  onOpenSettings?: () => void;
  onEditProfile: () => void;
  emptyText?: string;
}

export default function ChatSidebar({
  conversations,
  activeId,
  mode,
  profile,
  variant = 'desktop',
  onModeChange,
  onNewChat,
  onSelect,
  onDeleteConversation,
  onClearConversation,
  onClearAllConversations,
  onOpenSettings,
  onEditProfile,
  emptyText,
}: ChatSidebarProps) {
  const renderConversation = (conversation: MockConversation) => (
    <li key={conversation.id}>
      <div
        className={`conversation-item${
          activeId === conversation.id ? ' is-active' : ''
        }`}
      >
        <button
          type="button"
          className="conversation-main"
          onClick={() => onSelect(conversation)}
          aria-current={activeId === conversation.id ? 'true' : undefined}
        >
          <span>
            <strong>{conversation.title}</strong>
          </span>
        </button>
        <button
          type="button"
          className="conversation-delete"
          onClick={(event) => {
            event.stopPropagation();
            onDeleteConversation?.(conversation);
          }}
          aria-label="删除历史记录"
          title="删除历史记录"
        >
          <DeleteOutlined />
        </button>
      </div>
    </li>
  );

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
          {conversations.slice(0, 1).map(renderConversation)}
        </ul>
      </div>

      <div className="sidebar-section sidebar-history">
        <p className="sidebar-section-title">最近</p>
        <ul className="conversation-list">
          {conversations.slice(1).map(renderConversation)}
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
          <button
            type="button"
            className="sidebar-profile"
            onClick={onEditProfile}
            aria-label="修改个人信息"
            title="修改个人信息"
          >
            <Avatar
              size={32}
              className="sidebar-avatar"
              src={profile.avatar ?? undefined}
              icon={profile.avatar ? undefined : <UserOutlined />}
              aria-label="用户"
            />
            <div>
              <strong>{profile.nickname}</strong>
            </div>
          </button>
          <Dropdown
            trigger={['click']}
            placement="topRight"
            menu={{
              items: [
                {
                  key: 'settings',
                  label: '设置',
                  icon: <SettingOutlined />,
                },
                {
                  key: 'clear',
                  label: '清空当前对话',
                  icon: <DeleteOutlined />,
                },
                {
                  key: 'clear-all',
                  label: '清空所有对话',
                  icon: <DeleteOutlined />,
                  danger: true,
                },
              ],
              onClick: ({ key }) => {
                if (key === 'settings') {
                  onOpenSettings?.();
                }
                if (key === 'clear') {
                  onClearConversation?.();
                }
                if (key === 'clear-all') {
                  onClearAllConversations?.();
                }
              },
            }}
          >
            <button
              type="button"
              className="sidebar-settings"
              aria-label="设置"
              title="设置"
              onClick={(event) => event.stopPropagation()}
            >
              <SettingOutlined />
            </button>
          </Dropdown>
        </div>
      </div>
    </aside>
  );
}
