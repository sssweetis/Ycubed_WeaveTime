import type {
  ClarifyingQuestion,
  ConversationPhase,
  PlanResponse,
  ScheduleBlock,
  Task,
  UnscheduledTask,
  ValidationResult,
} from '../types';

export class RealPlanApiError extends Error {
  status?: number;
  code?: string;

  constructor(message: string, status?: number, code?: string) {
    super(message);
    this.name = 'RealPlanApiError';
    this.status = status;
    this.code = code;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function isQuestion(value: unknown): boolean {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    typeof value.question === 'string' &&
    Array.isArray(value.options) &&
    typeof value.free_input === 'boolean'
  );
}

function isIssue(value: unknown): boolean {
  return isRecord(value);
}

function isValidationResult(value: unknown): boolean {
  return (
    isRecord(value) &&
    ['not_run', 'pass', 'fail'].includes(String(value.status)) &&
    typeof value.reason === 'string' &&
    Array.isArray(value.errors) &&
    value.errors.every(isIssue) &&
    Array.isArray(value.warnings) &&
    value.warnings.every(isIssue)
  );
}

export interface ChatProfileContext {
  gender?: string;
  age?: number;
  school?: string;
  grade?: string;
  major?: string;
}

export interface ChatTurnResult {
  plan: PlanResponse;
  phase: ConversationPhase;
  sessionId: string;
  proposalId?: string;
  version?: number;
  expiresAt?: string;
  written: boolean;
}

function normalizeChatPayload(value: unknown): ChatTurnResult {
  if (!isRecord(value)) {
    throw new RealPlanApiError('对话接口返回格式不正确。');
  }

  const rawType = String(value.type ?? value.mode ?? '').trim();
  const phase: ConversationPhase =
    rawType === 'clarification' || rawType === 'clarify'
      ? 'clarification'
      : rawType === 'negotiation'
        ? 'negotiation'
        : rawType === 'confirmed'
          ? 'confirmed'
          : 'proposal';

  const asRecordArray = (input: unknown): Record<string, unknown>[] =>
    Array.isArray(input)
      ? input.filter((item): item is Record<string, unknown> => isRecord(item))
      : [];

  const tasks = asRecordArray(value.tasks_preview ?? value.tasks)
    .filter(
      (item) =>
        typeof item.task_id === 'string' && typeof item.title === 'string',
    ) as unknown as Task[];
  const scheduleDraft = asRecordArray(value.schedule_draft).filter(
    (item) =>
      typeof item.task_id === 'string' &&
      typeof item.date === 'string' &&
      typeof item.start_time === 'string' &&
      typeof item.end_time === 'string',
  ) as unknown as ScheduleBlock[];
  const unscheduled = asRecordArray(
    value.unscheduled,
  ) as unknown as UnscheduledTask[];
  const questions: ClarifyingQuestion[] = Array.isArray(
    value.clarifying_questions,
  )
    ? (value.clarifying_questions.filter(isQuestion) as ClarifyingQuestion[])
    : [];
  const validation: ValidationResult = isValidationResult(
    value.validation_result,
  )
    ? (value.validation_result as ValidationResult)
    : {
        status: 'not_run' as const,
        reason: '后端未返回校验结果。',
        errors: [],
        warnings: [],
      };

  const sessionId =
    typeof value.session_id === 'string' ? value.session_id : '';
  if (!sessionId) {
    throw new RealPlanApiError('对话接口没有返回 session_id。');
  }

  const partialRecord = isRecord(value.partial) ? value.partial : undefined;
  const plan: PlanResponse = {
    assistant_message:
      typeof value.assistant_message === 'string'
        ? value.assistant_message
        : '',
    clarifying_questions: questions,
    partial: partialRecord
      ? {
          intent:
            typeof partialRecord.intent === 'string'
              ? partialRecord.intent
              : undefined,
          title:
            typeof partialRecord.title === 'string'
              ? partialRecord.title
              : null,
          duration_minutes:
            typeof partialRecord.duration_minutes === 'number'
              ? partialRecord.duration_minutes
              : null,
          target_date:
            typeof partialRecord.target_date === 'string'
              ? partialRecord.target_date
              : null,
          deadline:
            typeof partialRecord.deadline === 'string'
              ? partialRecord.deadline
              : null,
          explicit_start:
            typeof partialRecord.explicit_start === 'string'
              ? partialRecord.explicit_start
              : null,
          missing: Array.isArray(partialRecord.missing)
            ? partialRecord.missing.filter(
                (item): item is string => typeof item === 'string',
              )
            : [],
          allowed_dates: Array.isArray(partialRecord.allowed_dates)
            ? partialRecord.allowed_dates.filter(
                (item): item is string => typeof item === 'string',
              )
            : [],
        }
      : undefined,
    tasks,
    schedule_draft: scheduleDraft,
    unscheduled,
    validation_result: validation,
    need_confirmation: value.need_confirmation === true,
    plan_stale: value.plan_stale === true,
  };

  return {
    plan,
    phase,
    sessionId,
    proposalId:
      typeof value.proposal_id === 'string' ? value.proposal_id : undefined,
    version:
      typeof value.version === 'number' ? value.version : undefined,
    expiresAt:
      typeof value.expires_at === 'string' ? value.expires_at : undefined,
    written: value.written === true,
  };
}

/**
 * POST /api/chat
 *
 * 新对话入口。返回 clarification / proposal / negotiation / confirmed
 * 四种结构之一，并携带 session_id（proposal 还带 proposal_id/version）。
 */
export async function requestChat(
  text: string,
  sessionId?: string,
  weekStart?: string,
  profileContext?: ChatProfileContext,
): Promise<ChatTurnResult> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        text,
        ...(sessionId ? { session_id: sessionId } : {}),
        ...(weekStart ? { week_start: weekStart } : {}),
        ...(profileContext ? { profile_context: profileContext } : {}),
      }),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw await readApiError(response, '对话请求失败');
    }
    return normalizeChatPayload(await response.json());
  } catch (error) {
    if (error instanceof RealPlanApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new RealPlanApiError('对话请求超时（20 秒），请稍后重试。');
    }
    throw new RealPlanApiError(
      '对话请求失败：无法连接 /api/chat，请确认后端已启动。',
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

export async function regenerateChat(
  sessionId: string,
  mode: 'reschedule' | 'reask' = 'reschedule',
  text?: string,
  tasks?: Task[],
): Promise<ChatTurnResult> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch('/api/chat/regenerate', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        session_id: sessionId,
        mode,
        ...(text ? { text } : {}),
        ...(tasks ? { tasks } : {}),
      }),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw await readApiError(response, '重新生成失败');
    }
    return normalizeChatPayload(await response.json());
  } catch (error) {
    if (error instanceof RealPlanApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new RealPlanApiError('重新生成超时（20 秒），请稍后重试。');
    }
    throw new RealPlanApiError(
      '重新生成失败：无法连接 /api/chat/regenerate，请确认后端已启动。',
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

/**
 * POST /api/chat/confirm
 *
 * 只有携带 session_id + proposal_id + version 才写入任务与日历。
 */
export async function confirmChatProposal(
  sessionId: string,
  proposalId: string,
  version: number,
): Promise<ChatTurnResult> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  try {
    const response = await fetch('/api/chat/confirm', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        session_id: sessionId,
        proposal_id: proposalId,
        version,
      }),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw await readApiError(response, '方案确认失败');
    }
    return normalizeChatPayload(await response.json());
  } catch (error) {
    if (error instanceof RealPlanApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new RealPlanApiError('方案确认超时（20 秒），请稍后重试。');
    }
    throw new RealPlanApiError(
      '方案确认失败：无法连接 /api/chat/confirm，请确认后端已启动。',
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

export interface PlanState {
  committed: boolean;
  planStale: boolean;
}

export interface AttachmentCapability {
  supported: boolean;
  types: string[];
  maxBytes: number;
  /** 服务端当前日期，用于避免使用浏览器缓存日期。 */
  today?: string;
  weekStart?: string;
  source: 'capabilities' | 'unavailable';
}

const DEFAULT_ATTACHMENT_MAX_BYTES = 64 * 1024;

/**
 * GET /api/capabilities
 *
 * 读取 attachments.types / maxBytes；接口不存在或解析失败时按“不支持”处理，
 * 前端隐藏附件入口。
 */
export async function fetchCapabilities(): Promise<AttachmentCapability> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 5000);

  try {
    const response = await fetch('/api/capabilities', {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    if (!response.ok) {
      return {
        supported: false,
        types: [],
        maxBytes: DEFAULT_ATTACHMENT_MAX_BYTES,
        source: 'unavailable',
      };
    }

    const data: unknown = await response.json();
    const attachments = isRecord(data) ? data.attachments : undefined;
    let types: string[] = [];
    let supportedFlag: boolean | undefined;
    let maxBytes = DEFAULT_ATTACHMENT_MAX_BYTES;
    let today: string | undefined;
    let weekStart: string | undefined;
    const weekInfo = isRecord(data) ? data.week : undefined;
    if (isRecord(weekInfo)) {
      if (typeof weekInfo.today === 'string') {
        today = weekInfo.today;
      }
      if (typeof weekInfo.currentWeekStart === 'string') {
        weekStart = weekInfo.currentWeekStart;
      }
    }

    const readTypes = (value: unknown[]): string[] =>
      value
        .map((item) => {
          if (typeof item === 'string') {
            return item.trim();
          }
          if (isRecord(item)) {
            const label = item.type ?? item.name ?? item.id ?? item.mime;
            return typeof label === 'string' ? label.trim() : '';
          }
          return '';
        })
        .filter((item) => item.length > 0);

    if (isRecord(attachments)) {
      if (Array.isArray(attachments.types)) {
        types = readTypes(attachments.types);
      }
      if (
        typeof attachments.maxBytes === 'number' &&
        Number.isFinite(attachments.maxBytes) &&
        attachments.maxBytes > 0
      ) {
        maxBytes = Math.floor(attachments.maxBytes);
      }
      if (typeof attachments.supported === 'boolean') {
        supportedFlag = attachments.supported;
      } else if (typeof attachments.enabled === 'boolean') {
        supportedFlag = attachments.enabled;
      }
    } else if (Array.isArray(attachments)) {
      types = readTypes(attachments);
    }

    const supported = supportedFlag ?? types.length > 0;
    return {
      supported,
      types,
      maxBytes,
      today,
      weekStart,
      source: 'capabilities',
    };
  } catch {
    return {
      supported: false,
      types: [],
      maxBytes: DEFAULT_ATTACHMENT_MAX_BYTES,
      source: 'unavailable',
    };
  } finally {
    window.clearTimeout(timeout);
  }
}

/**
 * GET /api/plan?week_start=...
 *
 * 任务被编辑/删除/合并后，后端通过 plan_stale 告知计划已过期。
 * 只读取状态，不修改后端数据。
 */
export async function fetchPlanState(
  weekStart: string,
  sessionId?: string,
): Promise<PlanState | null> {
  try {
    const params = new URLSearchParams({ week_start: weekStart });
    if (sessionId) {
      params.set('session_id', sessionId);
    }
    const response = await fetch(`/api/plan?${params.toString()}`, {
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) {
      return null;
    }
    const data: unknown = await response.json();
    if (!isRecord(data)) {
      return null;
    }
    return {
      committed: data.committed === true,
      planStale: data.plan_stale === true,
    };
  } catch {
    return null;
  }
}

export interface ParsedAttachmentCandidate {
  candidate_id?: string;
  title: string;
  deadline_text?: string;
  resolved_deadline?: string | null;
  estimated_minutes?: number | null;
  confidence?: number;
  source_page?: number;
  source_quote?: string;
  missing?: string[];
}

export interface ParsedAttachment {
  filename: string;
  type: string;
  size: number;
  parseStatus: 'parsed' | 'metadata_only' | 'no_text';
  chars: number;
  text: string;
  preview: string;
  message: string;
  ocrRequired?: boolean;
  documentType?: string;
  candidates?: ParsedAttachmentCandidate[];
  meta?: {
    pages_detected?: number;
    [key: string]: unknown;
  };
}

async function readApiError(
  response: Response,
  fallback: string,
): Promise<RealPlanApiError> {
  let detail = '';
  let code: string | undefined;
  try {
    const data: unknown = await response.json();
    if (isRecord(data)) {
      if (isRecord(data.error)) {
        if (typeof data.error.message === 'string') {
          detail = data.error.message;
        }
        if (typeof data.error.code === 'string') {
          code = data.error.code;
        }
      } else if (typeof data.message === 'string') {
        detail = data.message;
      }
    }
  } catch {
    detail = '';
  }
  return new RealPlanApiError(
    detail || `${fallback}（HTTP ${response.status}）`,
    response.status,
    code,
  );
}

/** POST /api/calendar/tasks，用于编辑时后端尚无该任务的情况下补建。 */
export async function createCalendarTask(
  task: Task,
  weekStart?: string,
): Promise<void> {
  const query = weekStart
    ? `?week_start=${encodeURIComponent(weekStart)}`
    : '';
  const response = await fetch(`/api/calendar/tasks${query}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify(task),
  });
  if (!response.ok) {
    throw await readApiError(response, '任务创建失败');
  }
}

/** PATCH /api/calendar/tasks/{task_id}，等待后端成功后再更新前端状态。 */
export async function updateCalendarTask(
  taskId: string,
  patch: Partial<
    Pick<
      Task,
      'title' | 'deadline' | 'priority' | 'status' | 'estimated_minutes'
    >
  >,
  weekStart?: string,
): Promise<void> {
  const query = weekStart
    ? `?week_start=${encodeURIComponent(weekStart)}`
    : '';
  const response = await fetch(
    `/api/calendar/tasks/${encodeURIComponent(taskId)}${query}`,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(patch),
    },
  );
  if (!response.ok) {
    throw await readApiError(response, '任务更新失败');
  }
}

/** POST /api/tasks/{task_id}/blocks/delete，删除单个时间段。 */
export async function deleteTaskBlock(
  taskId: string,
  blockId: string,
  sessionId: string,
  weekStart: string | undefined,
  shrinkTask: boolean,
): Promise<void> {
  const response = await fetch(
    `/api/tasks/${encodeURIComponent(taskId)}/blocks/delete`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        block_id: blockId,
        session_id: sessionId,
        ...(weekStart ? { week_start: weekStart } : {}),
        shrink_task: shrinkTask,
      }),
    },
  );
  if (!response.ok) {
    throw await readApiError(response, '删除时间段失败');
  }
}


/** DELETE /api/calendar/tasks/{task_id}，等待后端成功后再更新前端状态。 */
export async function deleteCalendarTask(
  taskId: string,
  weekStart?: string,
  sessionId?: string,
): Promise<void> {
  const params = new URLSearchParams();
  if (weekStart) {
    params.set('week_start', weekStart);
  }
  if (sessionId) {
    params.set('session_id', sessionId);
  }
  params.set('confirmed', 'true');
  const query = `?${params.toString()}`;
  const response = await fetch(
    `/api/calendar/tasks/${encodeURIComponent(taskId)}${query}`,
    {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    },
  );
  if (!response.ok) {
    throw await readApiError(response, '任务删除失败');
  }
  let data: unknown;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (
    !isRecord(data) ||
    (data.success !== true && data.deleted !== true)
  ) {
    throw new RealPlanApiError(
      '删除接口未返回成功状态，请重试。',
      response.status,
    );
  }
}

/**
 * POST /api/attachments/parse
 *
 * 后端只解析文本内容，不自动创建任务；解析结果由前端放入输入框，
 * 用户确认后再走正常的计划生成流程。
 */
export interface ParseAttachmentInput {
  filename: string;
  content?: string;
  content_base64?: string;
}

export interface ParseAttachmentHandlers {
  /** 上传进度 0-100，用于展示“上传中”。 */
  onProgress?: (percent: number) => void;
  /** 请求体已发送完毕，开始等待后端解析。 */
  onParsing?: () => void;
}

function attachmentErrorMessage(data: unknown): string {
  if (isRecord(data)) {
    if (isRecord(data.error) && typeof data.error.message === 'string') {
      return data.error.message;
    }
    if (typeof data.message === 'string') {
      return data.message;
    }
  }
  return '';
}

function normalizeParsedAttachment(data: unknown): ParsedAttachment {
  if (
    !isRecord(data) ||
    typeof data.text !== 'string' ||
    typeof data.filename !== 'string'
  ) {
    throw new RealPlanApiError('附件解析返回的数据格式不正确。');
  }
  return {
    filename: data.filename,
    type: typeof data.type === 'string' ? data.type : '',
    size: typeof data.size === 'number' ? data.size : 0,
    parseStatus:
      data.parse_status === 'parsed' ||
      data.parse_status === 'metadata_only' ||
      data.parse_status === 'no_text'
        ? data.parse_status
        : data.text
          ? 'parsed'
          : 'no_text',
    chars: typeof data.chars === 'number' ? data.chars : data.text.length,
    text: data.text,
    preview:
      typeof data.preview === 'string'
        ? data.preview
        : data.text.slice(0, 200),
    message:
      typeof data.message === 'string'
        ? data.message
        : '附件已解析，可编辑后发送',
    ocrRequired: data.ocr_required === true,
    documentType:
      typeof data.document_type === 'string' ? data.document_type : '',
    candidates: Array.isArray(data.candidates)
      ? data.candidates.filter(isRecord).map((item) => ({
          candidate_id:
            typeof item.candidate_id === 'string'
              ? item.candidate_id
              : undefined,
          title: typeof item.title === 'string' ? item.title : '',
          deadline_text:
            typeof item.deadline_text === 'string'
              ? item.deadline_text
              : undefined,
          resolved_deadline:
            typeof item.resolved_deadline === 'string'
              ? item.resolved_deadline
              : null,
          estimated_minutes:
            typeof item.estimated_minutes === 'number'
              ? item.estimated_minutes
              : null,
          confidence:
            typeof item.confidence === 'number' ? item.confidence : undefined,
          source_page:
            typeof item.source_page === 'number' ? item.source_page : undefined,
          source_quote:
            typeof item.source_quote === 'string'
              ? item.source_quote
              : undefined,
          missing: Array.isArray(item.missing)
            ? item.missing.filter((x): x is string => typeof x === 'string')
            : [],
        }))
      : undefined,
    meta: isRecord(data.meta)
      ? (data.meta as ParsedAttachment['meta'])
      : undefined,
  };
}

export async function parseAttachment(
  input: ParseAttachmentInput,
): Promise<ParsedAttachment> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);

  try {
    const response = await fetch('/api/attachments/parse', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(input),
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = '';
      try {
        detail = attachmentErrorMessage(await response.json());
      } catch {
        detail = '';
      }
      throw new RealPlanApiError(
        detail || `附件解析失败（HTTP ${response.status}）`,
        response.status,
      );
    }

    return normalizeParsedAttachment(await response.json());
  } catch (error) {
    if (error instanceof RealPlanApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new RealPlanApiError('附件解析超时（15 秒），请稍后重试。');
    }
    throw new RealPlanApiError(
      '附件上传失败：无法连接 /api/attachments/parse，请确认后端已启动。',
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

/**
 * 与 parseAttachment 相同的接口，改用 XMLHttpRequest 以获取真实上传进度，
 * 并在请求体发送完毕后回调“解析中”状态。
 */
export function parseAttachmentWithProgress(
  input: ParseAttachmentInput,
  handlers: ParseAttachmentHandlers = {},
): Promise<ParsedAttachment> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/attachments/parse');
    xhr.setRequestHeader('Content-Type', 'application/json');
    xhr.setRequestHeader('Accept', 'application/json');
    xhr.timeout = 15000;

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        handlers.onProgress?.(
          Math.min(99, Math.round((event.loaded / event.total) * 100)),
        );
      }
    };
    xhr.upload.onload = () => {
      handlers.onParsing?.();
    };

    xhr.onload = () => {
      let data: unknown;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(
          new RealPlanApiError(
            attachmentErrorMessage(data) ||
              `附件解析失败（HTTP ${xhr.status}）`,
            xhr.status,
          ),
        );
        return;
      }
      try {
        resolve(normalizeParsedAttachment(data));
      } catch (error) {
        reject(error);
      }
    };
    xhr.onerror = () => {
      reject(new RealPlanApiError('网络连接失败，请检查网络后重试。'));
    };
    xhr.ontimeout = () => {
      reject(new RealPlanApiError('解析超时（15 秒），请稍后重试。'));
    };

    xhr.send(JSON.stringify(input));
  });
}
