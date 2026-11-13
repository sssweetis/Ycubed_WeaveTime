export interface UserProfile {
  nickname: string;
  avatar: string | null;
}

const STORAGE_KEY = 'weavetime.profile.v1';

export const defaultProfile: UserProfile = {
  nickname: '用户',
  avatar: null,
};

export function loadProfile(): UserProfile {
  if (typeof window === 'undefined') {
    return defaultProfile;
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return defaultProfile;
    }
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') {
      return defaultProfile;
    }
    const nickname =
      typeof (parsed as UserProfile).nickname === 'string'
        ? (parsed as UserProfile).nickname.trim().slice(0, 20)
        : '';
    const avatar =
      typeof (parsed as UserProfile).avatar === 'string' &&
      (parsed as UserProfile).avatar.startsWith('data:image/')
        ? (parsed as UserProfile).avatar
        : null;
    return {
      nickname:
        !nickname || nickname === '小织' ? defaultProfile.nickname : nickname,
      avatar,
    };
  } catch {
    return defaultProfile;
  }
}

export function saveProfile(profile: UserProfile): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(profile));
  } catch {
    // localStorage 不可用时，内存中的头像和昵称仍然有效。
  }
}
