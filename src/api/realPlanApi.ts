import type { PlanResponse, Task } from '../types';

export class RealPlanApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = 'RealPlanApiError';
    this.status = status;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === 'string');
}

function isTask(value: unknown): boolean {
  if (!isRecord(value)) {
    return false;
  }
  return (
    typeof value.task_id === 'string' &&
    typeof value.title === 'string' &&
    typeof value.deadline === 'string' &&
    typeof value.estimated_minutes === 'number' &&
    ['low', 'medium', 'high', 'urgent'].includes(String(value.priority)) &&
    ['hard', 'soft'].includes(String(value.constraint_type)) &&
    (value.dependencies === undefined || isStringArray(value.dependencies))
  );
}

function isScheduleBlock(value: unknown): boolean {
  if (!isRecord(value)) {
    return false;
  }
  return (
    typeof value.task_id === 'string' &&
    typeof value.date === 'string' &&
    typeof value.start_time === 'string' &&
    typeof value.end_time === 'string' &&
    typeof value.reason === 'string' &&
    isStringArray(value.evidence) &&
    ['high', 'medium', 'low'].includes(String(value.confidence))
  );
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

function isPlanResponse(value: unknown): value is PlanResponse {
  if (!isRecord(value)) {
    return false;
  }

  return (
    typeof value.assistant_message === 'string' &&
    Array.isArray(value.clarifying_questions) &&
    value.clarifying_questions.every(isQuestion) &&
    Array.isArray(value.tasks) &&
    value.tasks.every(isTask) &&
    Array.isArray(value.schedule_draft) &&
    value.schedule_draft.every(isScheduleBlock) &&
    Array.isArray(value.unscheduled) &&
    value.unscheduled.every(isRecord) &&
    isValidationResult(value.validation_result) &&
    typeof value.need_confirmation === 'boolean' &&
    (value.plan_stale === undefined || typeof value.plan_stale === 'boolean')
  );
}

/**
 * 真实模式请求入口。
 *
 * 前端只请求后端适配层 /api/plan，不直接调用 AgentArts 工具接口。
 * 请求体目前约定为 { message }，后端确定字段后只需修改这里。
 */
export async function requestRealPlan(
  message: string,
  existingTasks: Task[] = [],
  sessionId?: string,
): Promise<PlanResponse> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  try {
    const response = await fetch('/api/plan', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        message,
        session_id: sessionId ?? null,
        existing_tasks: existingTasks,
        current_tasks: existingTasks,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = '';
      try {
        const raw = (await response.text()).slice(0, 500);
        try {
          const parsed: unknown = JSON.parse(raw);
          if (isRecord(parsed)) {
            const error = parsed.error;
            if (isRecord(error) && typeof error.message === 'string') {
              detail = error.message;
            } else if (typeof parsed.message === 'string') {
              detail = parsed.message;
            }
          }
        } catch {
          detail = raw.slice(0, 200);
        }
      } catch {
        detail = '';
      }
      throw new RealPlanApiError(
        `真实模式请求失败（HTTP ${response.status}）${detail ? `：${detail}` : ''}`,
        response.status,
      );
    }

    const data: unknown = await response.json();
    if (!isPlanResponse(data)) {
      throw new RealPlanApiError('真实模式返回的数据不符合 PlanResponse 契约。');
    }
    return data;
  } catch (error) {
    if (error instanceof RealPlanApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new RealPlanApiError('真实模式请求超时（20 秒），请稍后重试。');
    }
    throw new RealPlanApiError(
      '真实模式请求失败：无法连接 /api/plan，请确认后端适配层已启动。',
    );
  } finally {
    window.clearTimeout(timeout);
  }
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

export interface PlanState {
  committed: boolean;
  planStale: boolean;
}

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
 * 任务被编辑/删除/合并后，后端通过 plan_stale 告知计划已变化。
 * 只读取状态，不修改后端数据。
 */
export async function fetchPlanState(weekStart: string): Promise<PlanState | null> {
  try {
    const response = await fetch(
      `/api/plan?week_start=${encodeURIComponent(weekStart)}`,
      { headers: { Accept: 'application/json' } },
    );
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

export interface ParsedAttachment {
  filename: string;
  chars: number;
  text: string;
  preview: string;
}

async function readApiError(
  response: Response,
  fallback: string,
): Promise<RealPlanApiError> {
  let detail = '';
  try {
    const data: unknown = await response.json();
    if (isRecord(data)) {
      if (isRecord(data.error) && typeof data.error.message === 'string') {
        detail = data.error.message;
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
  patch: Partial<Pick<Task, 'title' | 'deadline' | 'priority' | 'status'>>,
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

/** DELETE /api/calendar/tasks/{task_id}，等待后端成功后再更新前端状态。 */
export async function deleteCalendarTask(
  taskId: string,
  weekStart?: string,
): Promise<void> {
  const query = weekStart
    ? `?week_start=${encodeURIComponent(weekStart)}`
    : '';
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
}

/**
 * POST /api/attachments/parse
 *
 * 后端只解析文本内容，不自动创建任务；解析结果由前端放入输入框，
 * 用户确认后再走正常的计划生成流程。
 */
export async function parseAttachment(input: {
  filename: string;
  content: string;
}): Promise<ParsedAttachment> {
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
        const data: unknown = await response.json();
        if (isRecord(data)) {
          if (isRecord(data.error) && typeof data.error.message === 'string') {
            detail = data.error.message;
          } else if (typeof data.message === 'string') {
            detail = data.message;
          }
        }
      } catch {
        detail = '';
      }
      throw new RealPlanApiError(
        detail || `附件解析失败（HTTP ${response.status}）`,
        response.status,
      );
    }

    const data: unknown = await response.json();
    if (
      !isRecord(data) ||
      typeof data.text !== 'string' ||
      typeof data.filename !== 'string'
    ) {
      throw new RealPlanApiError('附件解析返回的数据格式不正确。');
    }
    return {
      filename: data.filename,
      chars:
        typeof data.chars === 'number' ? data.chars : data.text.length,
      text: data.text,
      preview:
        typeof data.preview === 'string'
          ? data.preview
          : data.text.slice(0, 200),
    };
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
