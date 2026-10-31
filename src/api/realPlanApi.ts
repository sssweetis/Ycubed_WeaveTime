import type { PlanResponse } from '../types';

export class RealPlanApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.name = 'RealPlanApiError';
    this.status = status;
  }
}

function isPlanResponse(value: unknown): value is PlanResponse {
  if (!value || typeof value !== 'object') {
    return false;
  }

  const candidate = value as Partial<PlanResponse>;
  return (
    typeof candidate.assistant_message === 'string' &&
    Array.isArray(candidate.clarifying_questions) &&
    Array.isArray(candidate.tasks) &&
    Array.isArray(candidate.schedule_draft) &&
    Array.isArray(candidate.unscheduled) &&
    typeof candidate.validation_result === 'object' &&
    candidate.validation_result !== null &&
    typeof candidate.need_confirmation === 'boolean'
  );
}

/**
 * 真实模式请求入口。
 *
 * 前端只请求后端适配层 /api/plan，不直接调用 AgentArts 工具接口。
 * 请求体目前约定为 { message }，后端确定字段后只需修改这里。
 */
export async function requestRealPlan(message: string): Promise<PlanResponse> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 20000);

  try {
    const response = await fetch('/api/plan', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ message }),
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail = '';
      try {
        detail = (await response.text()).slice(0, 200);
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
