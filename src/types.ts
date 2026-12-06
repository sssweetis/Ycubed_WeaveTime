export type View = 'home' | 'workspace';

export type PlanMode = 'mock' | 'real';

export type ConversationPhase =
  | 'clarification'
  | 'proposal'
  | 'negotiation'
  | 'confirmed';

export type Priority = 'low' | 'medium' | 'high' | 'urgent';

export type ConstraintType = 'hard' | 'soft';

export type Confidence = 'high' | 'medium' | 'low';

export type ValidationStatus = 'not_run' | 'pass' | 'fail';

export type TaskStatus = 'todo' | 'doing' | 'done' | 'overdue';

export interface BlockOverride {
  status?: TaskStatus;
  has_conflict?: boolean;
  conflicts?: string[];
}

/** 对外契约：docs/05-data-contract.md + schemas/plan.schema.json */
export interface ClarifyingOption {
  id: string;
  label: string;
}

export interface ClarifyingQuestion {
  id: string;
  question: string;
  options: ClarifyingOption[];
  free_input: boolean;
}

export interface Task {
  task_id: string;
  title: string;
  deadline: string;
  priority: Priority;
  estimated_minutes: number;
  constraint_type: ConstraintType;
  dependencies: string[];
  assumed: boolean;
  /** 前端 Mock/后续契约扩展，可选 */
  status?: TaskStatus;
  has_conflict?: boolean;
  conflicts?: string[];
}

export interface ScheduleBlock {
  task_id: string;
  date: string;
  start_time: string;
  end_time: string;
  reason: string;
  evidence: string[];
  confidence: Confidence;
  /** 以下字段为前端 Mock/后续契约扩展；后端未返回时由本地 Mock 覆盖层提供 */
  status?: TaskStatus;
  has_conflict?: boolean;
  conflicts?: string[];
}

/** 对外契约新增的未排任务条目；保留可选字段以兼容适配层扩展。 */
export interface UnscheduledTask {
  task_id: string;
  task_title?: string;
  title?: string;
  reason_code?: string;
  reason?: string;
  placed_minutes?: number;
  remaining_minutes?: number;
  options?: string[];
  [key: string]: unknown;
}

export interface ValidationIssue {
  code?: string;
  message?: string;
  task_ids?: string[];
  [key: string]: unknown;
}

export interface ValidationResult {
  status: ValidationStatus;
  reason: string;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
}

export interface ClarificationPartial {
  intent?: string;
  title?: string | null;
  duration_minutes?: number | null;
  target_date?: string | null;
  deadline?: string | null;
  explicit_start?: string | null;
  missing?: string[];
  allowed_dates?: string[];
}

export interface PlanResponse {
  assistant_message: string;
  clarifying_questions: ClarifyingQuestion[];
  partial?: ClarificationPartial;
  tasks: Task[];
  schedule_draft: ScheduleBlock[];
  unscheduled: UnscheduledTask[];
  validation_result: ValidationResult;
  need_confirmation: boolean;
  /** GET /api/plan 与 /api/calendar 可能返回：计划已因任务变更而过期。 */
  plan_stale?: boolean;
}

/** 前端展示模型：全部由 PlanResponse 派生，不引入契约外字段。 */
export interface PlanBlockView extends ScheduleBlock {
  key: string;
  taskTitle: string;
  kind: 'task' | 'soft';
  constraintType: ConstraintType;
  priority: Priority;
  assumed: boolean;
  deadline: string;
  status: TaskStatus;
  dependencyTitles: string[];
  hasConflict: boolean;
  conflictMessages: string[];
}

export interface PlanDeadlineView {
  time: string;
  title: string;
}

export interface PlanDayView {
  date: string;
  label: string;
  shortDate: string;
  blocks: PlanBlockView[];
  deadline?: PlanDeadlineView;
}

export type AttachmentCandidateStage =
  | 'parsing'
  | 'parsed'
  | 'partial'
  | 'no_tasks'
  | 'unreadable'
  | 'failed';

export interface AttachmentTaskCandidate {
  id: string;
  title: string;
  durationMinutes: number;
  deadline: string;
  sourcePage?: number;
  snippet: string;
  lowConfidence: boolean;
  warnings: string[];
  selected: boolean;
}

export interface PlanView {
  days: PlanDayView[];
  blocks: PlanBlockView[];
  tasks: Task[];
  unscheduledTasks: UnscheduledTask[];
  selectedDefaultKey: string | null;
  rangeLabel: string;
  today: string;
  needConfirmation: boolean;
  validation: ValidationResult;
  validationStatus: ValidationStatus;
  stats: {
    taskCount: number;
    blockCount: number;
    scheduledHours: string;
    unscheduledCount: number;
  };
}

export interface ChatMessage {
  id: string;
  role: 'agent' | 'user';
  text: string;
  isError?: boolean;
  /** 该轮用户消息触发新增的任务/未排项，用于级联删除日历数据。 */
  createdTaskIds?: string[];
  /** 该轮新生成的计划块 key，用于级联删除新增的日历卡片。 */
  createdBlockKeys?: string[];
}
