export type GenderOption =
  | ''
  | 'male'
  | 'female'
  | 'other'
  | 'prefer_not_to_say';

export interface UserProfile {
  nickname: string;
  avatar: string | null;
  gender: GenderOption;
  age: number | null;
  school: string;
  grade: string;
  major: string;
  personalizationEnabled: boolean;
}

const STORAGE_KEY = 'weavetime.profile.v1';

export const defaultProfile: UserProfile = {
  nickname: '用户',
  avatar: null,
  gender: '',
  age: null,
  school: '',
  grade: '',
  major: '',
  personalizationEnabled: false,
};

function cleanText(value: unknown, maxLength: number): string {
  return typeof value === 'string' ? value.trim().slice(0, maxLength) : '';
}

function cleanGender(value: unknown): GenderOption {
  return value === 'male' ||
    value === 'female' ||
    value === 'other' ||
    value === 'prefer_not_to_say'
    ? value
    : '';
}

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
    const record = parsed as Partial<UserProfile>;
    const nickname = cleanText(record.nickname, 20);
    const avatar =
      typeof record.avatar === 'string' && record.avatar.startsWith('data:image/')
        ? record.avatar
        : null;
    const rawAge = record.age;
    const age =
      typeof rawAge === 'number' && Number.isFinite(rawAge)
        ? Math.round(rawAge)
        : null;
    return {
      nickname:
        !nickname || nickname === '小织' ? defaultProfile.nickname : nickname,
      avatar,
      gender: cleanGender(record.gender),
      age: age !== null && age >= 1 && age <= 120 ? age : null,
      school: cleanText(record.school, 60),
      grade: cleanText(record.grade, 30),
      major: cleanText(record.major, 60),
      personalizationEnabled: record.personalizationEnabled === true,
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
