import type { BlockOverride } from '../types';

/**
 * 前端 Mock 覆盖层。
 *
 * 目前 v1 对外 schema 还没有 status / has_conflict / conflicts，
 * 因此不把它们写进 examples/demo-response-1031.json，而是在展示层按 key 注入；
 * 如果后续契约增加同名字段，adapter 会优先使用接口返回值。
 */
export const mockBlockState: Record<string, BlockOverride> = {
  'T1#2026-10-31#09:00': {
    status: 'done',
  },
  'T1#2026-10-31#14:00': {
    status: 'todo',
  },
  'T2#2026-11-05#19:00': {
    status: 'doing',
    has_conflict: true,
    conflicts: ['与 11/05 19:00 的固定课程重叠（Mock）'],
  },
};
