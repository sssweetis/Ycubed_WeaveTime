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
    typeof value.need_confirmation === 'boolean'
  );
}

/**
 * 真实模式请求入口。
 *
 * 前端只请求后端适配层 /api/plan，不直接调用 AgentArts 工具接口。
 * 请求体目前约定为 { message }，后端确定字段后只需修改这里。
 */
export async function requestRealPlan(message: string, existingTasks: Task[] = []): Promise<PlanResponse> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  try {
    const response = await fetch('/api/plan', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ message, existing_tasks: existingTasks }),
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
