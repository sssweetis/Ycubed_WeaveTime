import { useMemo } from 'react';
import { Avatar, Button, Dropdown, Segmented } from 'antd';
import {
  DeleteOutlined,
  PlusOutlined,
  PushpinFilled,
  PushpinOutlined,
  SettingOutlined,
  UnorderedListOutlined,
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
  pinnedIds: string[];
  taskCount: number;
  unscheduledCount?: number;
  variant?: 'desktop' | 'mobile';
  onModeChange: (mode: PlanMode) => void;
  onNewChat: () => void;
  onOpenTaskList: () => void;
  onSelect: (conversation: MockConversation) => void;
  onDeleteConversation?: (conversation: MockConversation) => void;
  onTogglePin: (conversation: MockConversation) => void;
  onClearConversation?: () => void;
  onClearAllConversations?: () => void;
  onOpenSettings?: () => void;
  onEditProfile: () => void;
  emptyText?: string;
}

type GroupKey = 'today' | 'yesterday' | 'week' | 'month';

const GROUP_ORDER: GroupKey[] = ['today', 'yesterday', 'week', 'month'];

const GROUP_LABEL: Record<GroupKey, string> = {
  today: '今天',
  yesterday: '昨天',
  week: '最近7天',
  month: '以前（一个月内）',
};

function startOfDay(value: Date): number {
  return new Date(
    value.getFullYear(),
    value.getMonth(),
    value.getDate(),
  ).getTime();
}

/** 历史记录的时间来源：优先 updatedAt，其次兼容 Mock 数据的 time 文案。 */
function conversationDate(conversation: MockConversation): Date | null {
  if (conversation.updatedAt && Number.isFinite(conversation.updatedAt)) {
    return new Date(conversation.updatedAt);
  }

  const time = conversation.time?.trim() ?? '';
  if (!time) {
    return null;
  }
  if (time === '今天' || time === '刚刚') {
    return new Date();
  }
  if (time === '昨天') {
    const value = new Date();
    value.setDate(value.getDate() - 1);
    return value;
  }

  const match = /^(\d{1,2})\/(\d{1,2})$/.exec(time);
  if (match) {
    const now = new Date();
    const value = new Date(
      now.getFullYear(),
      Number(match[1]) - 1,
      Number(match[2]),
    );
    if (value.getTime() > now.getTime()) {
      value.setFullYear(value.getFullYear() - 1);
    }
    return value;
  }

  return null;
}

function conversationGroup(conversation: MockConversation): GroupKey {
  const date = conversationDate(conversation);
  if (!date) {
    return 'month';
  }
  const diffDays = Math.round(
    (startOfDay(new Date()) - startOfDay(date)) / 86400000,
  );
  if (diffDays <= 0) {
    return 'today';
  }
  if (diffDays === 1) {
    return 'yesterday';
  }
  if (diffDays <= 7) {
    return 'week';
  }
  return 'month';
}

export default function ChatSidebar({
  conversations,
  activeId,
  mode,
  profile,
  pinnedIds,
  taskCount,
  unscheduledCount = 0,
  variant = 'desktop',
  onModeChange,
  onNewChat,
  onOpenTaskList,
  onSelect,
  onDeleteConversation,
  onTogglePin,
  onClearConversation,
  onClearAllConversations,
  onOpenSettings,
  onEditProfile,
  emptyText,
}: ChatSidebarProps) {
  const pinnedSet = useMemo(() => new Set(pinnedIds), [pinnedIds]);

  const pinned = useMemo(
    () =>
      conversations
        .filter((conversation) => pinnedSet.has(conversation.id))
        .sort(
          (left, right) =>
            (conversationDate(right)?.getTime() ?? 0) -
            (conversationDate(left)?.getTime() ?? 0),
        ),
    [conversations, pinnedSet],
  );

  const groups = useMemo(() => {
    const buckets: Record<GroupKey, MockConversation[]> = {
      today: [],
      yesterday: [],
      week: [],
      month: [],
    };
    conversations
      .filter((conversation) => !pinnedSet.has(conversation.id))
      .forEach((conversation) => {
        buckets[conversationGroup(conversation)].push(conversation);
      });
    Object.values(buckets).forEach((items) => {
      items.sort(
        (left, right) =>
          (conversationDate(right)?.getTime() ?? 0) -
          (conversationDate(left)?.getTime() ?? 0),
      );
    });
    return GROUP_ORDER.map((key) => ({ key, items: buckets[key] })).filter(
      (group) => group.items.length > 0,
    );
  }, [conversations, pinnedSet]);

  const renderConversation = (conversation: MockConversation) => {
    const isPinned = pinnedSet.has(conversation.id);
    return (
      <li key={conversation.id}>
        <div
          className={`conversation-item${
            activeId === conversation.id ? ' is-active' : ''
          }${isPinned ? ' is-pinned' : ''}`}
        >
          <button
            type="button"
            className="conversation-main"
            onClick={() => onSelect(conversation)}
            aria-current={activeId === conversation.id ? 'true' : undefined}
          >
            <span>
              <strong>{conversation.title}</strong>
              <em>{conversation.preview}</em>
            </span>
          </button>
          <button
            type="button"
            className={`conversation-pin${isPinned ? ' is-pinned' : ''}`}
            onClick={(event) => {
              event.stopPropagation();
              onTogglePin(conversation);
            }}
            aria-label={isPinned ? '取消置顶' : '置顶会话'}
            title={isPinned ? '取消置顶' : '置顶会话'}
          >
            {isPinned ? <PushpinFilled /> : <PushpinOutlined />}
          </button>
          <button
            type="button"
            className="conversation-delete"
            onClick={(event) => {
              event.stopPropagation();
              onDeleteConversation?.(conversation);
            }}
            aria-label="删除会话"
            title="删除会话"
          >
            <DeleteOutlined />
          </button>
        </div>
      </li>
    );
  };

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

      <Button
        icon={<UnorderedListOutlined />}
        className="sidebar-task-button"
        onClick={onOpenTaskList}
        aria-label={`任务清单，共 ${taskCount} 个任务`}
      >
        <span>任务清单</span>
        <span className="sidebar-task-count">{taskCount}</span>
        {unscheduledCount > 0 && (
          <span className="sidebar-task-warn">{unscheduledCount} 未排</span>
        )}
      </Button>

      {conversations.length === 0 ? (
        <div className="sidebar-empty" role="status">
          <strong>{emptyText ?? '暂无记录'}</strong>
          <span>新对话会自动保存在本地</span>
        </div>
      ) : (
        <div className="sidebar-groups">
          {pinned.length > 0 && (
            <div className="sidebar-section">
              <p className="sidebar-section-title is-pinned">
                <PushpinFilled /> 置顶
              </p>
              <ul className="conversation-list">{pinned.map(renderConversation)}</ul>
            </div>
          )}

          {groups.map((group) => (
            <div className="sidebar-section" key={group.key}>
              <p className="sidebar-section-title">{GROUP_LABEL[group.key]}</p>
              <ul className="conversation-list">
                {group.items.map(renderConversation)}
              </ul>
            </div>
          ))}
        </div>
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
              {(profile.grade || profile.school) && (
                <span className="sidebar-profile-meta">
                  {[profile.grade, profile.school].filter(Boolean).join(' · ')}
                </span>
              )}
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
