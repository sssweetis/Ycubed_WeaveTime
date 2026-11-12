import type { MockConversation } from './mockData';

const STORAGE_KEY = 'weavetime.conversations.v1';
const MAX_CONVERSATIONS = 30;

/** 读取本地会话记录；真实模式与 Mock 模式共用同一存储，按 mode 过滤展示。 */
export function loadConversations(): MockConversation[] {
  if (typeof window === 'undefined') {
    return [];
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .filter(
        (item): item is MockConversation =>
          Boolean(item) &&
          typeof item === 'object' &&
          typeof (item as MockConversation).id === 'string' &&
          typeof (item as MockConversation).title === 'string' &&
          Array.isArray((item as MockConversation).messages),
      )
      .slice(0, MAX_CONVERSATIONS);
  } catch {
    return [];
  }
}

export function saveConversations(conversations: MockConversation[]): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    window.localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify(conversations.slice(0, MAX_CONVERSATIONS)),
    );
  } catch {
    // localStorage 不可用或已满时，当前会话仍保留在内存中。
  }
}
