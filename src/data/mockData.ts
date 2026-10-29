import type {
  ChatMessage,
  CheckItem,
  PlanBlock,
  PlanDay,
} from '../types';

const courseEvidence = [
  { source: '课程表', detail: '周一至周五 08:00–09:40 机器学习课，硬约束锁定。' },
];

const reportEvidence = [
  {
    source: '用户输入',
    detail: '“周五 18:00 前要交人工智能实验报告，数据跑完了但还没开始写，大约 6 小时。”',
  },
  {
    source: '课程表',
    detail: '周四 14:00–16:00 实验室组会；23:30 后不安排任务。',
  },
  {
    source: '知识库 · 实验报告模板 v2',
    detail: '初稿需包含方法、结果与误差分析三节。相似度 0.82。',
  },
];

function block(block: PlanBlock): PlanBlock {
  return block;
}

export const planDays: PlanDay[] = [
  {
    date: '2026-10-26',
    label: '周一',
    shortDate: '10/26',
    blocks: [
      block({
        id: 'mon-class',
        title: '机器学习课',
        date: '2026-10-26',
        start: '08:00',
        end: '09:40',
        kind: 'hard',
        locked: true,
        reason: '固定课表属于硬约束，排程时优先占位，其他任务绕开。',
        evidence: courseEvidence,
        confidence: 'high',
      }),
      block({
        id: 'mon-code',
        title: '竞赛代码开发 · 第 1 段',
        date: '2026-10-26',
        start: '19:30',
        end: '21:30',
        kind: 'task',
        reason: '距 11/1 的内部节点还有 3 天，先用一个连续 2 小时块推进核心功能。',
        evidence: [
          { source: '用户输入', detail: '“华为 ICT 那边我还要改代码，11/1 前想推进一步。”' },
          { source: '偏好设置', detail: '19:00–22:00 为偏好专注时段。' },
        ],
        confidence: 'high',
      }),
    ],
  },
  {
    date: '2026-10-27',
    label: '周二',
    shortDate: '10/27',
    blocks: [
      block({
        id: 'tue-class',
        title: '机器学习课',
        date: '2026-10-27',
        start: '08:00',
        end: '09:40',
        kind: 'hard',
        locked: true,
        reason: '固定课表属于硬约束，保留不动。',
        evidence: courseEvidence,
        confidence: 'high',
      }),
      block({
        id: 'tue-code',
        title: '竞赛代码开发 · 第 2 段',
        date: '2026-10-27',
        start: '19:00',
        end: '20:30',
        kind: 'task',
        reason: '延续周一的上下文，避免频繁切换项目；1.5 小时足以完成一个可验证的小改动。',
        evidence: [
          { source: '计划依赖', detail: '依赖周一第 1 段的接口草稿。' },
          { source: '历史估时', detail: '同类编码任务平均每段 90 分钟。' },
        ],
        confidence: 'medium',
      }),
    ],
  },
  {
    date: '2026-10-28',
    label: '周三',
    shortDate: '10/28',
    blocks: [
      block({
        id: 'wed-class',
        title: '机器学习课',
        date: '2026-10-28',
        start: '08:00',
        end: '09:40',
        kind: 'hard',
        locked: true,
        reason: '固定课表属于硬约束，保留不动。',
        evidence: courseEvidence,
        confidence: 'high',
      }),
      block({
        id: 'wed-club',
        title: '社团活动',
        date: '2026-10-28',
        start: '19:00',
        end: '21:00',
        kind: 'hard',
        locked: true,
        reason: '你标注为“必须到场”，因此按硬约束锁定，不因排程压力挪动。',
        evidence: [{ source: '用户输入', detail: '“周三晚上 7 点到 9 点社团必须去。”' }],
        confidence: 'high',
      }),
      block({
        id: 'wed-form',
        title: '竞赛作品信息表',
        date: '2026-10-28',
        start: '21:15',
        end: '23:00',
        kind: 'task',
        reason: '只需 2 小时且不依赖他人，放在社团结束后的连续空档，睡前完成。',
        evidence: [
          { source: '用户输入', detail: '“30 号要交作品信息表，大概 2 小时。”' },
          { source: '截止倒计时', detail: '距 10/30 内部截止还有 2 天。' },
        ],
        confidence: 'high',
      }),
    ],
  },
  {
    date: '2026-10-29',
    label: '周四',
    shortDate: '10/29',
    blocks: [
      block({
        id: 'thu-class',
        title: '机器学习课',
        date: '2026-10-29',
        start: '08:00',
        end: '09:40',
        kind: 'hard',
        locked: true,
        reason: '固定课表属于硬约束，保留不动。',
        evidence: courseEvidence,
        confidence: 'high',
      }),
      block({
        id: 'thu-meeting',
        title: '实验室组会',
        date: '2026-10-29',
        start: '14:00',
        end: '16:00',
        kind: 'hard',
        locked: true,
        reason: '组会是固定安排，作为硬约束锁定；报告块从 16:30 开始，留 30 分钟缓冲。',
        evidence: [{ source: '用户输入', detail: '“周四下午 2 点到 4 点实验室组会。”' }],
        confidence: 'high',
      }),
      block({
        id: 'thu-report',
        title: '实验报告 · 初稿',
        date: '2026-10-29',
        start: '16:30',
        end: '18:30',
        kind: 'task',
        reason:
          '报告共 6 小时，拆成 3 段执行。这一段避开组会与课程，利用周四下午唯一的连续空档完成初稿，为周五留出修改时间。',
        evidence: reportEvidence,
        confidence: 'high',
      }),
      block({
        id: 'thu-listening',
        title: '六级听力 · 精听',
        date: '2026-10-29',
        start: '19:30',
        end: '20:00',
        kind: 'soft',
        reason: '软偏好任务，用晚饭后的碎片时间完成，不占用整块专注时段。',
        evidence: [
          { source: '用户输入', detail: '“六级想每天听一点，但不强制。”' },
          { source: '偏好设置', detail: '碎片任务优先安排在 30 分钟以内。' },
        ],
        confidence: 'medium',
      }),
    ],
  },
  {
    date: '2026-10-30',
    label: '周五',
    shortDate: '10/30',
    blocks: [
      block({
        id: 'fri-class',
        title: '机器学习课',
        date: '2026-10-30',
        start: '08:00',
        end: '09:40',
        kind: 'hard',
        locked: true,
        reason: '固定课表属于硬约束，保留不动。',
        evidence: courseEvidence,
        confidence: 'high',
      }),
      block({
        id: 'fri-report-1',
        title: '实验报告 · 主体',
        date: '2026-10-30',
        start: '09:50',
        end: '11:20',
        kind: 'task',
        reason: '下课后立刻接续，趁初稿记忆还热，先补方法与结果两节。',
        evidence: reportEvidence,
        confidence: 'high',
      }),
      block({
        id: 'fri-report-2',
        title: '实验报告 · 收尾',
        date: '2026-10-30',
        start: '13:30',
        end: '15:30',
        kind: 'task',
        reason: '留出 2.5 小时缓冲用于格式、引用与自查，确保 18:00 前提交。',
        evidence: reportEvidence,
        confidence: 'high',
      }),
    ],
    deadline: { time: '18:00', title: '实验报告截止' },
  },
  {
    date: '2026-10-31',
    label: '周六',
    shortDate: '10/31',
    blocks: [
      block({
        id: 'sat-gym',
        title: '健身',
        date: '2026-10-31',
        start: '15:00',
        end: '17:00',
        kind: 'soft',
        reason: '你希望保留的运动时段，属于软偏好；在截止压力可控时优先满足。',
        evidence: [
          { source: '用户输入', detail: '“周六下午想去健身，2 小时左右。”' },
          { source: '约束校验', detail: '周六任务负荷 2h，保留健身不会造成过载。' },
        ],
        confidence: 'high',
      }),
      block({
        id: 'sat-code',
        title: '竞赛代码开发 · 第 3 段',
        date: '2026-10-31',
        start: '19:00',
        end: '21:00',
        kind: 'task',
        reason: '本周最后一段编码时间，用于联调与提交演示分支。',
        evidence: [
          { source: '计划依赖', detail: '依赖周一、周二两段代码。' },
          { source: '截止倒计时', detail: '距 11/1 内部节点 1 天。' },
        ],
        confidence: 'medium',
      }),
    ],
  },
  {
    date: '2026-11-01',
    label: '周日',
    shortDate: '11/01',
    blocks: [
      block({
        id: 'sun-review',
        title: '本周复盘 & 估时校准',
        date: '2026-11-01',
        start: '10:00',
        end: '11:30',
        kind: 'soft',
        reason: '用真实完成情况修正下周估时，对应产品里的“会复盘”。',
        evidence: [
          { source: '执行记录', detail: '本周已完成 7/10 个任务块（演示数据）。' },
          { source: '复盘规则', detail: '同类任务平均超时 15% 时，下周估时自动上调。' },
        ],
        confidence: 'high',
      }),
      block({
        id: 'sun-listening',
        title: '六级听力 · 泛听',
        date: '2026-11-01',
        start: '20:00',
        end: '21:00',
        kind: 'soft',
        reason: '低负荷的收尾任务，放在周日晚上，避免挤占白天休息。',
        evidence: [{ source: '用户输入', detail: '“听力每周 3 次，每次 30–60 分钟。”' }],
        confidence: 'medium',
      }),
    ],
  },
];

const allBlocks = planDays.flatMap((day) => day.blocks);

export const defaultSelectedId = 'thu-report';

export const selectedBlock =
  allBlocks.find((item) => item.id === defaultSelectedId) ?? null;

const taskBlocks = allBlocks.filter((item) => item.kind !== 'hard');
const fixedBlocks = allBlocks.filter((item) => item.kind === 'hard');

const taskMinutes = taskBlocks.reduce((total, item) => {
  const [startHour, startMinute] = item.start.split(':').map(Number);
  const [endHour, endMinute] = item.end.split(':').map(Number);
  return total + (endHour * 60 + endMinute - (startHour * 60 + startMinute));
}, 0);

export const planStats = {
  taskCount: taskBlocks.length,
  fixedCount: fixedBlocks.length,
  focusHours: (taskMinutes / 60).toFixed(1),
  conflicts: 0,
};

export const validationChecks: CheckItem[] = [
  {
    label: '硬约束',
    state: 'pass',
    detail: '7 个固定安排无重叠，锁定块均未被移动。',
  },
  {
    label: '截止时间',
    state: 'pass',
    detail: '实验报告预计 10/30 15:30 完成，距 18:00 截止保留 2.5 小时。',
  },
  {
    label: '依赖顺序',
    state: 'pass',
    detail: '报告初稿 → 主体 → 收尾顺序正确，前置任务均早于后继任务。',
  },
  {
    label: '每日负荷',
    state: 'pass',
    detail: '任务负荷最高为周六 4h，低于 6h 上限。',
  },
  {
    label: '休息间隔',
    state: 'warn',
    detail: '周三 21:15–23:00 连续 105 分钟，超过 90 分钟建议休息值，仅提示不阻断。',
  },
];

export const initialMessages: ChatMessage[] = [
  {
    id: 'm-1',
    role: 'agent',
    text:
      '你好，我是织时。把这周要做的事直接丢给我就行——课程、DDL、会议、想坚持的习惯都可以。信息不够时我只会问真正影响排程的问题。',
  },
  {
    id: 'm-2',
    role: 'user',
    text:
      '周五 18:00 前要交人工智能实验报告，数据跑完了但还没开始写。周三 19:00 社团必须去，周四 14:00 组会。每天 8 点有课，23:30 前必须睡。',
  },
  {
    id: 'm-3',
    role: 'agent',
    text:
      '收到。排程前我只确认一个关键问题：实验报告大概要写几个小时？这会决定要不要占用周二的空档。',
    quickReplies: ['4 小时左右', '6 小时左右', '还不确定，你帮我估'],
  },
];

export const samplePrompts = [
  '这周有三门课要交作业，还要准备比赛，帮我排一下',
  '周三临时加了一个会，原计划还能保住吗？',
  '我每天最多学 4 小时，别给我排太满',
];
