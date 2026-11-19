import type {
  ClarifyingQuestion,
  PlanResponse,
  ScheduleBlock,
  Task,
} from '../types';

export interface PlanRequest {
  text: string;
  current: PlanResponse;
  /** 重试时跳过模拟错误，验证错误态可恢复 */
  bypassError?: boolean;
}

export type MockApiErrorCode = 'NETWORK' | 'TIMEOUT' | 'SERVER';

export class MockApiError extends Error {
  code: MockApiErrorCode;

  constructor(code: MockApiErrorCode, message: string) {
    super(message);
    this.name = 'MockApiError';
    this.code = code;
  }
}

const DEMO_WEEK_START = '2026-10-31';
const WORK_START = 7 * 60;
const WORK_END = 23 * 60 + 30;

const WEEKDAY_INDEX: Record<string, number> = {
  日: 0,
  一: 1,
  二: 2,
  三: 3,
  四: 4,
  五: 5,
  六: 6,
  天: 0,
};

const wait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

function toMinutes(time: string): number {
  const [hour, minute] = time.split(':').map(Number);
  return hour * 60 + minute;
}

function toClock(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(
    minutes % 60,
  ).padStart(2, '0')}`;
}

function addDays(date: string, days: number): string {
  const value = new Date(`${date}T00:00:00`);
  value.setDate(value.getDate() + days);
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(
    value.getDate(),
  ).padStart(2, '0')}`;
}

function resolveDate(text: string): string | null {
  const weekday = text.match(/(?:周|星期)([一二三四五六日天])/);
  if (weekday) {
    const target = WEEKDAY_INDEX[weekday[1]];
    const startWeekday = new Date(`${DEMO_WEEK_START}T00:00:00`).getDay();
    return addDays(DEMO_WEEK_START, (target - startWeekday + 7) % 7);
  }
  if (/今天|今晚/.test(text)) {
    return DEMO_WEEK_START;
  }
  if (/明天|明晚/.test(text)) {
    return addDays(DEMO_WEEK_START, 1);
  }
  if (/后天/.test(text)) {
    return addDays(DEMO_WEEK_START, 2);
  }
  return null;
}

function parseTitle(text: string): string {
  if (/人工智能实验报告|AI\s*实验报告/i.test(text)) {
    return 'AI 实验报告';
  }
  if (/开会|会议/.test(text)) {
    return '会议';
  }
  if (/健身|运动|跑步/.test(text)) {
    return '健身';
  }
  if (/实验报告|报告/.test(text)) {
    return '报告';
  }
  if (/论文/.test(text)) {
    return '论文';
  }
  if (/作业/.test(text)) {
    return '作业';
  }
  if (/面试/.test(text)) {
    return '面试';
  }

  return text
    .replace(/今天|明天|后天|今晚|明晚/g, '')
    .replace(/(?:周|星期)[一二三四五六日天]/g, '')
    .replace(/上午|下午|晚上|中午|早上|傍晚/g, '')
    .replace(/\d{1,2}\s*[:：点]\s*\d{0,2}/g, '')
    .replace(/\d+(?:\.\d+)?\s*个?\s*小时/g, '')
    .replace(/半小时/g, '')
    .replace(/帮我|请|需要|要|得|安排|排一下|排|交|完成|做|写|准备|一个|一下|之前|前/g, '')
    .replace(/[，。！？、,.!?]/g, '')
    .trim()
    .slice(0, 14);
}

function parseDuration(text: string): { minutes: number; estimated: boolean } {
  if (/半小时/.test(text)) {
    return { minutes: 30, estimated: false };
  }
  const matched = text.match(/(\d+(?:\.\d+)?)\s*个?\s*小时/);
  if (matched) {
    return {
      minutes: Math.min(240, Math.max(15, Math.round(Number(matched[1]) * 60))),
      estimated: false,
    };
  }
  if (/报告|论文/.test(text)) {
    return { minutes: 120, estimated: true };
  }
  if (/复习|作业/.test(text)) {
    return { minutes: 90, estimated: true };
  }
  if (/会议|开会|面试/.test(text)) {
    return { minutes: 60, estimated: true };
  }
  if (/健身|运动|跑步/.test(text)) {
    return { minutes: 60, estimated: true };
  }
  return { minutes: 60, estimated: true };
}

function preferredStart(text: string, title: string): number {
  const matched = text.match(/(\d{1,2})\s*[:：点]\s*(\d{1,2})?/);
  if (matched) {
    let hour = Number(matched[1]);
    const minute = Number(matched[2] ?? 0);
    if (/下午|晚上|傍晚|今晚|明晚/.test(text) && hour < 12) {
      hour += 12;
    }
    return hour * 60 + minute;
  }

  if (/上午|早上/.test(text)) {
    return 9 * 60;
  }
  if (/会议/.test(title)) {
    return /晚上|今晚|明晚|傍晚/.test(text) ? 19 * 60 : 14 * 60;
  }
  if (/健身/.test(title)) {
    return /晚上|今晚|明晚|傍晚/.test(text) ? 19 * 60 : 15 * 60;
  }
  if (/交|截止|报告|论文/.test(text)) {
    return 9 * 60;
  }
  return 19 * 60;
}

function findFreeSlot(
  blocks: ScheduleBlock[],
  date: string,
  preferred: number,
  duration: number,
): { start: number; conflict?: ScheduleBlock } | null {
  const busy = blocks.filter((block) => block.date === date);

  const fits = (start: number) =>
    start >= WORK_START &&
    start + duration <= WORK_END &&
    busy.every(
      (block) =>
        start + duration <= toMinutes(block.start_time) ||
        start >= toMinutes(block.end_time),
    );

  if (fits(preferred)) {
    return { start: preferred };
  }

  const conflict = busy.find((block) => {
    const start = preferred;
    const end = preferred + duration;
    return (
      start < toMinutes(block.end_time) && toMinutes(block.start_time) < end
    );
  });

  for (let start = preferred + 30; start + duration <= WORK_END; start += 30) {
    if (fits(start)) {
      return { start, conflict };
    }
  }
  for (let start = WORK_START; start < preferred; start += 30) {
    if (fits(start)) {
      return { start, conflict };
    }
  }
  return null;
}

function nextTaskId(tasks: Task[]): string {
  const numbers = tasks
    .map((task) => Number(task.task_id.replace(/^T/i, '')))
    .filter((value) => Number.isFinite(value));
  return `T${Math.max(0, ...numbers) + 1}`;
}

function questionForMissingTask(): ClarifyingQuestion {
  return {
    id: 'q-task',
    question: '你想安排的是什么事呢？',
    options: [
      { id: 'q-task-a', label: '开会' },
      { id: 'q-task-b', label: '交报告' },
      { id: 'q-task-c', label: '复习' },
    ],
    free_input: true,
  };
}

function hasSubstantiveTask(text: string): boolean {
  const core = text
    .replace(/[0-9，。！？、,.!?：:；;"“”‘’\-—…（）()【】[\]]/g, '')
    .replace(/今天|明天|后天|今晚|明晚|上午|下午|晚上|傍晚|中午|早上|预计|大概|左右|开始|结束/g, '')
    .replace(/星期[一二三四五六日天]|周[一二三四五六日天]/g, '')
    .replace(/[零一二三四五六七八九十\d]+点|[零一二三四五六七八九十\d]+分钟|[零一二三四五六七八九十\d]+个?小时/g, '')
    .replace(/可以|好的|行|嗯|安排|我要|我想|请|帮我|麻烦|一个|一下/g, '')
    .trim();
  return core.length >= 2 && /[A-Za-z\u4e00-\u9fff]/.test(core);
}

function questionForMissingDate(): ClarifyingQuestion {
  return {
    id: 'q1',
    question: '这件事想安排在哪一天？',
    options: [
      { id: 'q1a', label: '周五' },
      { id: 'q1b', label: '周六' },
      { id: 'q1c', label: '周日' },
    ],
    free_input: true,
  };
}

function baseResponse(
  current: PlanResponse,
  assistantMessage: string,
  questions: ClarifyingQuestion[] = [],
): PlanResponse {
  return {
    ...current,
    assistant_message: assistantMessage,
    clarifying_questions: questions,
  };
}

function unchangedMessage(current: PlanResponse, text: string): PlanResponse {
  if (/每天|上限|最多|别.*排|太满/.test(text)) {
    return baseResponse(
      current,
      '好呀，我记下啦：每天尽量不超过 4 小时，超了我会先提醒你，不会硬把任务塞到凌晨。',
    );
  }
  if (/^(你好|您好|hi|hello|谢谢|在吗)/i.test(text.trim())) {
    return baseResponse(
      current,
      '你好呀，我是织时。告诉我「哪天、做什么、大概多久」，我就能帮你把日程安排明白。',
    );
  }
  return baseResponse(
    current,
    '你可以告诉我具体想安排什么，比如「周五交报告，大概 2 小时」，我来帮你排。',
  );
}

function addUnscheduledTask(current: PlanResponse, text: string): PlanResponse {
  const title = /学习\s*20\s*小时/.test(text)
    ? '学习20小时'
    : parseTitle(text) || '学习20小时';
  const taskId = nextTaskId(current.tasks);
  const task: Task = {
    task_id: taskId,
    title,
    deadline: `${addDays(DEMO_WEEK_START, 6)}T23:59:00+08:00`,
    priority: 'high',
    estimated_minutes: 240,
    constraint_type: 'hard',
    dependencies: [],
    assumed: false,
  };

  return {
    ...current,
    assistant_message: `「${title}」这周可能排不下啦，每天的时间毕竟有限。我先把它放进「还没排下」里，你可以缩短一点，或者换到下周。`,
    clarifying_questions: [],
    tasks: [...current.tasks, task],
    unscheduled: [
      ...current.unscheduled,
      {
        task_id: taskId,
        task_title: title,
        reason_code: 'DAILY_LIMIT',
        reason: '预计 20 小时，超出每日负荷上限，无法在截止前排入本周计划。',
        placed_minutes: 0,
        remaining_minutes: 1200,
        options: ['拆分为每天 1–2 小时', '降低其他任务负荷', '延长截止时间'],
      },
    ],
    validation_result: {
      status: 'fail',
      reason: '存在未排任务，需要用户确认或调整计划。',
      errors: [
        {
          code: 'DAILY_OVERLOAD',
          message: `${title} 超出每日负荷上限`,
          task_ids: [taskId],
        },
      ],
      warnings: [],
    },
    need_confirmation: true,
  };
}

function addTask(
  current: PlanResponse,
  text: string,
  date: string,
): PlanResponse {
  const title = parseTitle(text);
  if (!title) {
    return baseResponse(current, '时间我记下啦，不过还没听清你想安排什么事，可以再具体说一点吗？', [
      {
        id: 'q1',
        question: '这件事具体是什么？',
        options: [
          { id: 'q1a', label: '交报告' },
          { id: 'q1b', label: '开会' },
        ],
        free_input: true,
      },
    ]);
  }

  const duplicate = current.tasks.find((task) => task.title === title);
  if (duplicate) {
    return baseResponse(
      current,
      `这件事已经在计划里啦，我就不重复添加了。`,
    );
  }

  const { minutes, estimated } = parseDuration(text);
  const preferred = preferredStart(text, title);
  const slot = findFreeSlot(current.schedule_draft, date, preferred, minutes);

  if (!slot) {
    return baseResponse(current, `${date} 这天的时间已经排满了。要换一天，还是把它缩短一点？`, [
      {
        id: 'q1',
        question: '你想怎么调整呢？',
        options: [
          { id: 'q1a', label: '换到周六' },
          { id: 'q1b', label: '缩短为 1 小时' },
        ],
        free_input: true,
      },
    ]);
  }

  const start = toClock(slot.start);
  const end = toClock(slot.start + minutes);
  const priority = /紧急|必须|一定|截止|ddl|交|考试/.test(text)
    ? 'high'
    : 'medium';
  const constraintType = /截止|ddl|交|考试/.test(text) ? 'hard' : 'soft';
  const deadline = `${date}T${/交|截止/.test(text) ? '18:00' : '23:59'}:00+08:00`;
  const conflictText = slot.conflict
    ? `原定 ${toClock(preferred)} 和你已有的安排撞上了，我帮你挪到了 ${start}。`
    : `我特意避开了你已有的安排。`;

  const task: Task = {
    task_id: nextTaskId(current.tasks),
    title,
    deadline,
    priority,
    estimated_minutes: minutes,
    constraint_type: constraintType,
    dependencies: [],
    assumed: estimated,
  };

  const block: ScheduleBlock = {
    task_id: task.task_id,
    date,
    start_time: start,
    end_time: end,
    reason: `${date} ${start}–${end} 为可用空档；${conflictText} 按截止时间优先排入。`,
    evidence: [`用户输入：${text}`],
    confidence: estimated || slot.conflict ? 'medium' : 'high',
  };

  const friendlyDate = `${Number(date.slice(5, 7))}/${Number(date.slice(8, 10))}`;

  return {
    ...current,
    assistant_message: `我给你安排上「${title}」啦：${friendlyDate} ${start}–${end}。${conflictText} 你看这样可以吗？确认后我就写进日历。`,
    clarifying_questions: [],
    tasks: [...current.tasks, task],
    schedule_draft: [...current.schedule_draft, block],
    validation_result: {
      status: 'not_run',
      reason: '计划刚调整过，我还没再检查一遍。',
      errors: [],
      warnings: [],
    },
    need_confirmation: true,
  };
}

/**
 * Mock 版 Agent 响应。
 *
 * - 返回严格符合 docs/05-data-contract.md 的顶层字段；
 * - 至少延迟 1 秒，保证前端能稳定展示 Loading；
 * - 输入“模拟报错 / 网络错误 / 断网 / error / fail”时抛出网络错误；
 * - 输入“超时 / timeout”时抛出超时错误。
 */
export async function generatePlan(request: PlanRequest): Promise<PlanResponse> {
  const latency = 1000 + Math.floor(Math.random() * 400);
  await wait(latency);

  const { text, current } = request;

  if (!request.bypassError && /模拟报错|网络错误|断网|error|fail/i.test(text)) {
    throw new MockApiError(
      'NETWORK',
      '网络开小差了：Mock API 没有返回数据，请检查网络后重试。',
    );
  }

  if (!request.bypassError && /超时|timeout/i.test(text)) {
    throw new MockApiError(
      'TIMEOUT',
      '请求超时：Mock API 响应超过 10 秒，请稍后重试。',
    );
  }

  if (/^(你好|您好|hi|hello|谢谢|在吗)/i.test(text.trim())) {
    return unchangedMessage(current, text);
  }

  if (/^(4|四)\s*小时|^(6|六)\s*小时|不确定|帮我估|按\s*5\s*小时/.test(text)) {
    return baseResponse(
      current,
      '收到，我按这个时长重新想了想。当前是演示模式，暂时不会改动真实日历。',
    );
  }

  if (/每天|上限|最多|别.*排|太满/.test(text)) {
    return unchangedMessage(current, text);
  }

  if (/学习\s*20\s*小时|20\s*小时|排不开|超负荷|超出.*负荷/.test(text)) {
    return addUnscheduledTask(current, text);
  }

  if (!hasSubstantiveTask(text)) {
    return baseResponse(
      current,
      '没有识别到具体任务。你可以告诉我想做什么，比如「周五下午 3 点开会 1 小时」。',
      [questionForMissingTask()],
    );
  }

  const date = resolveDate(text);
  if (!date) {
    return baseResponse(
      current,
      '我还差一个时间信息：这件事想安排在哪一天？',
      [questionForMissingDate()],
    );
  }

  return addTask(current, text, date);
}
