import type { ClarificationPartial, ClarifyingQuestion, PlanResponse } from '../types';

/**
 * 聊天文案兜底：把接口里的工程化表达替换成用户能直接读懂的自然语言。
 * 真实接口、Mock 数据和历史消息都会经过这里。
 */
const ENGINEERING_PATTERN =
  /时间块|硬约束|软约束|validate_schedule|schedule_week|系统估计|置信|未排项|覆盖\s*\d+\s*个任务|已生成\s*\d+|排成\s*\d+\s*段|\d+\s*个时间块|\d+\s*段时间/i;

export function needsFriendlyCopy(text: string): boolean {
  return !text.trim() || ENGINEERING_PATTERN.test(text);
}

/** 对保留的 Agent 文案做轻量去工程化替换。 */
export function humanizeAgentText(text: string): string {
  return text
    .replace(/当前计划尚未校验，请确认后继续。/g, '你看这样安排可以吗？确认后我就写进日历。')
    .replace(/计划已变更，尚未重新调用 validate_schedule。/g, '计划刚调整过，我还没再检查一遍。')
    .replace(/计划已变更，尚未重新校验。/g, '计划刚调整过，我还没再检查一遍。')
    .replace(/尚未重新校验/g, '还没再检查')
    .replace(/校验通过/g, '时间没有冲突')
    .replace(/校验未通过/g, '还有冲突要调整')
    .replace(/尚未校验/g, '还没检查')
    .replace(/校验失败/g, '发现冲突')
    .replace(/校验/g, '检查')
    .replace(/未排项/g, '还没排下的任务')
    .replace(/时间块/g, '段安排')
    .replace(/硬约束/g, '时间要求')
    .replace(/软约束/g, '偏好')
    .replace(/覆盖\s*\d+\s*个任务[，,]?\s*/g, '')
    .replace(/validate_schedule/g, '自动检查')
    .replace(/schedule_week/g, '排程')
    .replace(/已生成/g, '已经排好');
}

const QUESTION_TOPICS: Array<[RegExp, string]> = [
  [/duration|时长|多久/i, '大概需要多久'],
  [/deadline|截止|最晚|完成/i, '最晚什么时候要完成'],
  [/date|日期|周几|哪一天|哪天/i, '想安排在哪一天'],
  [/time|几点|开始/i, '希望安排在几点'],
  [/priority|优先|着急/i, '这件事有多着急'],
  [/task|title|做什么|内容|具体/i, '具体要做什么'],
];

function formatPartialWhen(partial?: ClarificationPartial): string {
  if (!partial) {
    return '';
  }
  const raw = partial.explicit_start || partial.target_date;
  if (!raw) {
    return '';
  }
  const date = new Date(raw);
  if (!Number.isFinite(date.getTime())) {
    return '';
  }
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const dateText = `${date.getMonth() + 1}月${date.getDate()}日${weekdays[date.getDay()]}`;
  if (partial.explicit_start) {
    return `${dateText} ${partial.explicit_start.slice(11, 16)}`;
  }
  return dateText;
}

/** 澄清状态：只问真正缺少的信息，避免每轮都重复固定开场。 */
export function friendlyClarification(
  questions: ClarifyingQuestion[],
  partial?: ClarificationPartial,
): string {
  const missing = new Set(partial?.missing ?? []);
  const title = partial?.title?.trim();
  const duration = partial?.duration_minutes;
  const whenText = formatPartialWhen(partial);

  if (missing.size === 1 && missing.has('duration')) {
    return `${title ? `「${title}」` : '这件事'}${whenText ? `按${whenText}` : ''}先记下了，大概需要多久？`;
  }
  if (missing.size === 1 && missing.has('target_date_range')) {
    return `${title ? `「${title}」` : '这件事'}${duration ? `预计 ${duration} 分钟` : ''}，你希望放在哪一天、几点？`;
  }
  if (missing.size === 1 && missing.has('task_name')) {
    return `${whenText || (duration ? `${duration} 分钟` : '时间')}我记下了，这次具体要安排什么事？`;
  }
  if (missing.has('duration') && missing.has('target_date_range')) {
    return `${title ? `「${title}」` : '这件事'}还差两个信息：大概需要多久，以及想安排在什么时候？`;
  }
  const topics: string[] = [];
  questions.forEach((question) => {
    const matched = QUESTION_TOPICS.find(([pattern]) =>
      pattern.test(`${question.id} ${question.question}`),
    );
    if (matched && !topics.includes(matched[1])) {
      topics.push(matched[1]);
    }
  });

  if (topics.length === 0) {
    return '我想再确认一点细节，你可以再具体说说吗？';
  }
  return `我还需要知道${topics
    .slice(0, 3)
    .join('、')}，你可以告诉我吗？`;
}

/** 方案生成后的温度文案；按任务、冲突和未排情况给出不同说法。 */
export function friendlyPlanCopy(
  plan: Pick<PlanResponse, 'tasks' | 'unscheduled' | 'validation_result'>,
  options: { hasOverlap?: boolean } = {},
): string {
  const titles = plan.tasks
    .slice(0, 3)
    .map((task) => `「${task.title}」`)
    .join('、');
  const subject = titles
    ? `把${titles}安排进这周的日程`
    : '把这周的任务安排进日程';

  if (plan.unscheduled.length > 0) {
    const count = plan.unscheduled.length;
    return `好的，能排的我都先排好啦。不过还有 ${count} 件事这周放不下，你可以点开计划看看，要不要缩短一点，或者换到下周？`;
  }

  if (options.hasOverlap || plan.validation_result.status === 'fail') {
    return `好的，我先帮你${subject}啦。不过还有两段时间撞在一起，你可以拖动调整一下，或者让我重新排一遍。`;
  }

  return `好的，我已经帮你${subject}啦，时间没有冲突，安排得很合理哦。你可以点开计划看看，确认没问题就点「确认写入」。`;
}
