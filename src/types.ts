export type View = 'home' | 'workspace';

export type BlockKind = 'hard' | 'task' | 'soft';

export type Confidence = 'high' | 'medium' | 'low';

export interface Evidence {
  /** 来源名称，如“用户输入”“课程表”“知识库 · 实验报告模板” */
  source: string;
  /** 可追溯的片段或说明 */
  detail: string;
}

export interface PlanBlock {
  id: string;
  title: string;
  /** ISO 日期，如 2026-10-29 */
  date: string;
  /** HH:mm */
  start: string;
  /** HH:mm */
  end: string;
  kind: BlockKind;
  reason: string;
  evidence: Evidence[];
  confidence: Confidence;
  /** 硬约束是否为锁定项 */
  locked?: boolean;
  /** 线框阶段用于展示“系统估计” */
  estimated?: boolean;
  /** Mock 排程给出的优先级 */
  priority?: 'high' | 'medium' | 'low';
  /** Mock 排程的冲突检查说明 */
  conflictNote?: string;
}

export interface PlanDeadline {
  time: string;
  title: string;
}

export interface PlanDay {
  date: string;
  label: string;
  shortDate: string;
  blocks: PlanBlock[];
  deadline?: PlanDeadline;
}

export interface ChatMessage {
  id: string;
  role: 'agent' | 'user';
  text: string;
  quickReplies?: string[];
  /** Mock API 失败时展示错误气泡 */
  isError?: boolean;
}

export interface CheckItem {
  label: string;
  state: 'pass' | 'warn';
  detail: string;
}
