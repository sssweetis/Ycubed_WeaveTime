import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import type { ChangeEvent, DragEvent, ReactNode } from 'react';
import { Button, Progress, Tooltip, message as antdMessage } from 'antd';
import {
  CheckCircleFilled,
  CloseCircleFilled,
  CloseOutlined,
  DeleteOutlined,
  InboxOutlined,
  LoadingOutlined,
  PaperClipOutlined,
} from '@ant-design/icons';
import type {
  AttachmentCandidateStage,
  AttachmentTaskCandidate,
} from '../types';
import {
  RealPlanApiError,
  parseAttachmentWithProgress,
} from '../api/realPlanApi';

interface AttachmentButtonProps {
  className?: string;
  disabled?: boolean;
}

interface AttachmentDropZoneProps {
  types: string[];
  maxBytes?: number;
  disabled?: boolean;
  className?: string;
  onConfirmTasks: (
    tasks: AttachmentTaskCandidate[],
    promptText: string,
  ) => void;
  children: ReactNode;
}

interface AttachmentContextValue {
  types: string[];
  maxBytes: number;
  disabled: boolean;
  busy: boolean;
  openPicker: () => void;
}

type AttachmentPhase = 'uploading' | 'parsing' | 'success' | 'failed';

interface AttachmentStatus {
  id: string;
  name: string;
  phase: AttachmentPhase;
  progress: number;
  message: string;
}

const TEXT_TYPES = new Set(['txt', 'md', 'markdown', 'csv']);

/** 后端已规划但尚未接入解析的格式，统一提示“该格式待接入”。 */
const PENDING_TYPES = new Set([
  'doc',
  'pptx',
  'ppt',
  'xlsx',
  'xls',
  'gif',
  'bmp',
  'webp',
  'heic',
  'mp4',
  'mov',
  'avi',
  'mkv',
  'webm',
  'mp3',
  'wav',
  'm4a',
  'zip',
  'rar',
]);

const MAX_STATUS_ITEMS = 3;

const AttachmentContext = createContext<AttachmentContextValue | null>(null);

function toBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  const chunk = 0x8000;
  let binary = '';
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return window.btoa(binary);
}

function fileExtension(name: string): string {
  return name.includes('.')
    ? name.split('.').pop()?.toLowerCase() ?? ''
    : '';
}

function defaultDeadline(): string {
  const value = new Date();
  value.setDate(value.getDate() + 7);
  value.setHours(23, 59, 0, 0);
  const pad = (input: number) => String(input).padStart(2, '0');
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(
    value.getDate(),
  )}T${pad(value.getHours())}:${pad(value.getMinutes())}`;
}

function toDateTimeLocal(value?: string | null): string {
  if (!value) {
    return '';
  }
  const matched = value.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
  if (matched) {
    return `${matched[1]}T${matched[2]}`;
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return '';
  }
  const pad = (input: number) => String(input).padStart(2, '0');
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(
    parsed.getDate(),
  )}T${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`;
}


function parseDurationMinutes(line: string): number | null {
  const hour = line.match(/(\d+(?:\.\d+)?)\s*(?:小时|h|钟头)/i);
  if (hour) {
    return Math.max(1, Math.round(Number(hour[1]) * 60));
  }
  const minute = line.match(/(\d+)\s*(?:分钟|min)/i);
  if (minute) {
    return Math.max(1, Number(minute[1]));
  }
  return null;
}

function parseDeadline(line: string, fallback: string): {
  value: string;
  guessed: boolean;
} {
  const full = line.match(/(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})/);
  const short = line.match(/(?<!\d)(\d{1,2})[月./-](\d{1,2})日?/);
  const match = full ?? short;
  if (!match) {
    return { value: fallback, guessed: true };
  }
  const year = full ? Number(full[1]) : new Date().getFullYear();
  const month = Number(full ? full[2] : match[1]);
  const day = Number(full ? full[3] : match[2]);
  const pad = (input: number) => String(input).padStart(2, '0');
  return {
    value: `${year}-${pad(month)}-${pad(day)}T23:59`,
    guessed: false,
  };
}

function candidateTitle(line: string): string {
  return line
    .replace(/^\s*(?:\d+[.、)）]|[-*•])\s*/, '')
    .replace(/20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}日?/g, '')
    .replace(/(?<!\d)\d{1,2}[月./-]\d{1,2}日?/g, '')
    .replace(/\d+(?:\.\d+)?\s*(?:小时|h|钟头|分钟|min)/gi, '')
    .replace(/[，,]?\s*(?:小时|钟头|分钟)\b/gi, '')
    .replace(/(截止|之前|前完成|前交|前提交|完成|提交|交付|deadline)/gi, '')
    .replace(/[：:；;，,。.]+$/g, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function extractTaskCandidates(
  text: string,
  pagesDetected?: number,
): AttachmentTaskCandidate[] {
  const fallbackDeadline = defaultDeadline();
  const normalized = text
    .replace(/(\d{4}[-/]\d{1,2}[-/]\d{1,2})(\d{1,2}[.、])/g, '$1\n$2')
    .replace(/(?<!\d)(?=\d{1,2}[.、)）]\s*[\u4e00-\u9fff])/g, '\n')
    .replace(/[。；;]/g, '\n');
  const lines = normalized
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line.length >= 4);
  const candidates: AttachmentTaskCandidate[] = [];
  const seen = new Set<string>();

  lines.forEach((line, index) => {
    if (candidates.length >= 12) {
      return;
    }
    const numbered = /^\s*(?:\d+[.、)）]|[-*•])/.test(line);
    const signal =
      numbered ||
      /截止|完成|提交|交付|交|报告|论文|作业|复习|准备|会议|开会|实验|比赛|答辩|考试|上课|项目|计划|安排/.test(
        line,
      ) ||
      /20\d{2}[-/.年]\d{1,2}[-/.月]\d{1,2}/.test(line) ||
      /(?<!\d)\d{1,2}[月./-]\d{1,2}日?/.test(line);
    if (!signal) {
      return;
    }
    const title = candidateTitle(line);
    if (title.length < 2 || seen.has(title)) {
      return;
    }
    seen.add(title);

    const duration = parseDurationMinutes(line);
    const deadline = parseDeadline(line, fallbackDeadline);
    const pages = pagesDetected && pagesDetected > 0 ? pagesDetected : 0;
    const page = pages > 0
      ? Math.min(
          pages,
          Math.floor((index / Math.max(1, lines.length)) * pages) + 1,
        )
      : undefined;
    const warnings: string[] = [];
    if (!duration) {
      warnings.push('未识别时长，默认 60 分钟');
    }
    if (deadline.guessed) {
      warnings.push('未识别截止日期，使用默认日期');
    }
    if (page) {
      warnings.push('来源页码为估算');
    }

    candidates.push({
      id: `candidate-${index}-${Math.random().toString(16).slice(2, 8)}`,
      title: title.slice(0, 40),
      durationMinutes: duration ?? 60,
      deadline: deadline.value,
      sourcePage: page,
      snippet: line.slice(0, 120),
      lowConfidence: warnings.length > 0,
      warnings,
      selected: true,
    });
  });

  return candidates;
}

function phaseIcon(phase: AttachmentPhase) {
  if (phase === 'success') {
    return <CheckCircleFilled />;
  }
  if (phase === 'failed') {
    return <CloseCircleFilled />;
  }
  return <LoadingOutlined spin />;
}

/**
 * 附件拖拽区：负责拖拽高亮、文件校验、上传进度、解析状态与结果反馈。
 * 首页与工作台共用同一套逻辑，保证入口、文案和状态完全一致。
 */
export function AttachmentDropZone({
  types,
  maxBytes = 64 * 1024,
  disabled = false,
  className,
  onConfirmTasks,
  children,
}: AttachmentDropZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const [statuses, setStatuses] = useState<AttachmentStatus[]>([]);
  const [candidates, setCandidates] = useState<AttachmentTaskCandidate[]>(
    [],
  );
  const [candidateStage, setCandidateStage] =
    useState<AttachmentCandidateStage | null>(null);
  const [candidateMessage, setCandidateMessage] = useState('');

  const busy = statuses.some(
    (item) => item.phase === 'uploading' || item.phase === 'parsing',
  );

  useEffect(() => {
    if (!dragging) {
      return;
    }
    const reset = () => {
      dragDepth.current = 0;
      setDragging(false);
    };
    window.addEventListener('dragend', reset);
    window.addEventListener('drop', reset);
    window.addEventListener('blur', reset);
    return () => {
      window.removeEventListener('dragend', reset);
      window.removeEventListener('drop', reset);
      window.removeEventListener('blur', reset);
    };
  }, [dragging]);

  const pushStatus = (status: AttachmentStatus) => {
    setStatuses((previous) => {
      const next = [...previous, status];
      return next.length > MAX_STATUS_ITEMS
        ? next.slice(next.length - MAX_STATUS_ITEMS)
        : next;
    });
  };

  const patchStatus = (id: string, patch: Partial<AttachmentStatus>) => {
    setStatuses((previous) =>
      previous.map((item) => (item.id === id ? { ...item, ...patch } : item)),
    );
  };

  const dismissStatus = (id: string) => {
    setStatuses((previous) => previous.filter((item) => item.id !== id));
  };

  const uploadFile = async (file: File) => {
    const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    const ext = fileExtension(file.name);

    if (!types.includes(ext)) {
      const pending = types.length === 0 || PENDING_TYPES.has(ext);
      const message = pending
        ? `该格式待接入${ext ? `（.${ext}）` : ''}`
        : ext
          ? `暂不支持 .${ext} 格式`
          : '暂不支持该文件格式';
      pushStatus({
        id,
        name: file.name,
        phase: 'failed',
        progress: 0,
        message,
      });
      setCandidates([]);
      setCandidateStage('failed');
      setCandidateMessage(message);
      antdMessage.warning(message);
      return;
    }

    if (maxBytes > 0 && file.size > maxBytes) {
      const message = `文件不能超过 ${Math.round(maxBytes / 1024)} KB`;
      pushStatus({
        id,
        name: file.name,
        phase: 'failed',
        progress: 0,
        message,
      });
      setCandidates([]);
      setCandidateStage('failed');
      setCandidateMessage(message);
      antdMessage.error(message);
      return;
    }

    pushStatus({
      id,
      name: file.name,
      phase: 'uploading',
      progress: 0,
      message: '上传中… 0%',
    });
    setCandidates([]);
    setCandidateStage('parsing');
    setCandidateMessage('正在读取文件内容…');

    const startedAt = Date.now();
    const wait = (ms: number) =>
      new Promise<void>((resolve) => window.setTimeout(resolve, ms));
    let settled = false;
    let parsingShown: Promise<void> = Promise.resolve();

    try {
      const isText = TEXT_TYPES.has(ext);
      const parsed = await parseAttachmentWithProgress(
        {
          filename: file.name,
          ...(isText
            ? { content: await file.text() }
            : { content_base64: toBase64(await file.arrayBuffer()) }),
        },
        {
          onProgress: (percent) =>
            patchStatus(id, {
              progress: percent,
              message: `上传中… ${percent}%`,
            }),
          onParsing: () => {
            // 本地小文件上传几乎瞬时，给“上传中 / 解析中”保留可感知的展示时间。
            parsingShown = (async () => {
              await wait(Math.max(0, 350 - (Date.now() - startedAt)));
              if (settled) {
                return;
              }
              patchStatus(id, {
                phase: 'parsing',
                progress: 100,
                message: '解析中…',
              });
              await wait(450);
            })();
          },
        },
      );

      await parsingShown;
      if (settled) {
        return;
      }
      settled = true;

      if (parsed.parseStatus === 'metadata_only') {
        setCandidates([]);
        setCandidateStage('unreadable');
        setCandidateMessage(
          '图片或扫描件暂不能自动识别文字。请上传可复制文字的 PDF/Word，或手动补充任务。',
        );
        patchStatus(id, {
          phase: 'failed',
          progress: 100,
          message: '无法识别图片文字',
        });
        antdMessage.warning('图片文字暂不能自动识别，请上传文本版文件或手动补充。');
        return;
      }

      if (
        parsed.ocrRequired ||
        (parsed.candidates && parsed.candidates.length === 0 && parsed.parseStatus !== 'parsed')
      ) {
        setCandidates([]);
        setCandidateStage('unreadable');
        setCandidateMessage(
          '文档需要 OCR 或视觉模型才能识别，当前无法自动提取文字。请上传文本版，或手动补充任务。',
        );
        patchStatus(id, {
          phase: 'failed',
          progress: 100,
          message: '扫描件无法识别，请手动补充',
        });
        antdMessage.warning('扫描件无法自动识别，未生成候选任务，请手动补充。');
        return;
      }

      const backendCandidates: AttachmentTaskCandidate[] = (parsed.candidates ?? [])
        .filter((item) => item.title)
        .map((item, index) => {
          const warnings = (item.missing ?? []).map((field) =>
            field === 'deadline'
              ? '未识别截止日期，请确认'
              : field === 'estimated_minutes'
                ? '未识别时长，请确认'
                : `缺少 ${field}`,
          );
          if (
            typeof item.confidence === 'number' &&
            item.confidence < 0.8 &&
            warnings.length === 0
          ) {
            warnings.push('置信度较低，请确认');
          }
          return {
            id: item.candidate_id ?? `candidate-${index}`,
            title: item.title.slice(0, 40),
            durationMinutes:
              typeof item.estimated_minutes === 'number'
                ? item.estimated_minutes
                : 0,
            deadline: toDateTimeLocal(item.resolved_deadline),
            sourcePage: item.source_page,
            snippet: item.source_quote ?? item.deadline_text ?? '',
            lowConfidence: warnings.length > 0,
            warnings,
            selected: true,
          };
        });
      const extracted = backendCandidates.length > 0
        ? backendCandidates
        : extractTaskCandidates(
            parsed.text,
            typeof parsed.meta?.pages_detected === 'number'
              ? parsed.meta.pages_detected
              : undefined,
          );
      if (extracted.length === 0) {
        setCandidates([]);
        setCandidateStage('no_tasks');
        setCandidateMessage('文件已解析，但没有找到可排程任务。');
        patchStatus(id, {
          phase: 'success',
          progress: 100,
          message: '解析完成 · 未找到任务',
        });
        antdMessage.info('文件已解析，但没有识别到可排程任务。');
        return;
      }

      const partial = extracted.some((item) => item.lowConfidence);
      setCandidates(extracted);
      setCandidateStage(partial ? 'partial' : 'parsed');
      setCandidateMessage(
        `从文件中找到 ${extracted.length} 件事${
          partial ? '，部分字段需要确认' : ''
        }。`,
      );
      patchStatus(id, {
        phase: 'success',
        progress: 100,
        message: `解析完成 · 找到 ${extracted.length} 件事`,
      });
      antdMessage.success(`从文件中找到 ${extracted.length} 件事，请确认后安排。`);
    } catch (error) {
      if (settled) {
        return;
      }
      settled = true;
      setCandidates([]);
      setCandidateStage('failed');
      setCandidateMessage(
        error instanceof RealPlanApiError
          ? error.message
          : '附件解析失败，请检查文件或网络后重试。',
      );
      const message =
        error instanceof RealPlanApiError
          ? error.message
          : '附件上传失败，请检查网络后重试';
      patchStatus(id, { phase: 'failed', message });
      antdMessage.error(message);
    }
  };

  const isFileDrag = (event: DragEvent<HTMLDivElement>) =>
    Array.from(event.dataTransfer?.types ?? []).includes('Files');

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    if (disabled || !isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    dragDepth.current += 1;
    setDragging(true);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    if (disabled || !isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = 'copy';
    if (!dragging) {
      setDragging(true);
    }
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    if (disabled) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (dragDepth.current === 0) {
      setDragging(false);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    if (disabled || !isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    dragDepth.current = 0;
    setDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file) {
      void uploadFile(file);
    }
  };

  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file) {
      void uploadFile(file);
    }
  };

  const updateCandidate = (
    id: string,
    patch: Partial<AttachmentTaskCandidate>,
  ) => {
    setCandidates((previous) =>
      previous.map((item) => (item.id === id ? { ...item, ...patch } : item)),
    );
  };

  const confirmCandidates = () => {
    const selected = candidates.filter((item) => item.selected);
    if (selected.length === 0) {
      antdMessage.warning('请至少勾选一件事。');
      return;
    }
    if (selected.some((task) => task.durationMinutes <= 0)) {
      antdMessage.warning('还有候选任务没有时长，请填写“待确认”的分钟数。');
      return;
    }
    if (selected.some((task) => !task.deadline)) {
      antdMessage.warning('还有候选任务没有截止时间，请补全后再确认。');
      return;
    }
    const promptText = selected
      .map(
        (task) =>
          `请安排：${task.title}，预计 ${task.durationMinutes} 分钟，截止 ${task.deadline.replace('T', ' ')}。`,
      )
      .join('\n');
    onConfirmTasks(selected, promptText);
    setCandidates([]);
    setCandidateStage(null);
    setCandidateMessage('');
    setStatuses([]);
  };

  const contextValue: AttachmentContextValue = {
    types,
    maxBytes,
    disabled,
    busy,
    openPicker: () => inputRef.current?.click(),
  };

  return (
    <AttachmentContext.Provider value={contextValue}>
      <div
        className={`attachment-dropzone${dragging ? ' is-dragging' : ''}${
          className ? ` ${className}` : ''
        }`}
        onDragEnter={handleDragEnter}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {statuses.length > 0 && (
          <ul className="attachment-status-list" aria-live="polite">
            {statuses.map((item) => (
              <li
                key={item.id}
                className={`attachment-status is-${item.phase}`}
              >
                <span className="attachment-status-icon" aria-hidden="true">
                  {phaseIcon(item.phase)}
                </span>
                <div className="attachment-status-body">
                  <div className="attachment-status-head">
                    <strong title={item.name}>{item.name}</strong>
                    <span className="attachment-status-text">
                      {item.message}
                    </span>
                  </div>
                  {item.phase === 'uploading' && (
                    <Progress
                      percent={item.progress}
                      size="small"
                      showInfo={false}
                      strokeColor="#355d54"
                      railColor="#e7e2d7"
                    />
                  )}
                </div>
                {(item.phase === 'success' || item.phase === 'failed') && (
                  <button
                    type="button"
                    className="attachment-status-dismiss"
                    aria-label={`移除 ${item.name} 的上传状态`}
                    onClick={() => dismissStatus(item.id)}
                  >
                    <CloseOutlined />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        {candidateStage && (
          <section
            aria-live="polite"
            style={{
              marginBottom: 8,
              padding: '10px 12px',
              border: '1px solid #e2dccd',
              borderRadius: 12,
              background: '#fffefa',
              fontSize: 11,
            }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
              }}
            >
              <strong style={{ fontSize: 12 }}>
                {candidateStage === 'parsing'
                  ? '正在解析文件…'
                  : candidateStage === 'parsed' ||
                      candidateStage === 'partial'
                    ? `从文件中找到 ${candidates.length} 件事`
                    : candidateStage === 'unreadable'
                      ? '无法识别文件内容'
                      : candidateStage === 'no_tasks'
                        ? '没有找到可排程任务'
                        : '解析失败'}
              </strong>
              {candidateStage === 'partial' && (
                <span style={{ color: '#8a6a2f', fontSize: 10 }}>
                  部分字段为低置信，请确认
                </span>
              )}
            </div>

            {candidateMessage && (
              <p style={{ margin: '4px 0 0', color: '#7c8a85' }}>
                {candidateMessage}
              </p>
            )}

            {candidates.length > 0 && (
              <ul
                style={{
                  listStyle: 'none',
                  margin: '8px 0 0',
                  padding: 0,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 8,
                  maxHeight: 300,
                  overflowY: 'auto',
                }}
              >
                {candidates.map((candidate) => (
                  <li
                    key={candidate.id}
                    style={{
                      padding: '8px 10px',
                      border: '1px solid #e7e2d7',
                      borderRadius: 9,
                      background: candidate.selected
                        ? '#fbfcf9'
                        : '#f5f4ef',
                      opacity: candidate.selected ? 1 : 0.6,
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 6,
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={candidate.selected}
                        aria-label="选择这个任务"
                        onChange={(event) =>
                          updateCandidate(candidate.id, {
                            selected: event.target.checked,
                          })
                        }
                      />
                      <input
                        value={candidate.title}
                        aria-label="任务名称"
                        onChange={(event) =>
                          updateCandidate(candidate.id, {
                            title: event.target.value,
                          })
                        }
                        style={{
                          flex: 1,
                          minWidth: 0,
                          padding: '3px 6px',
                          border: '1px solid #e2dccd',
                          borderRadius: 6,
                          background: '#fff',
                          fontSize: 11,
                        }}
                      />
                      <input
                        type="number"
                        min={1}
                        value={candidate.durationMinutes > 0 ? candidate.durationMinutes : ''}
                        placeholder="待确认"
                        aria-label="预计分钟数"
                        onChange={(event) =>
                          updateCandidate(candidate.id, {
                            durationMinutes: Math.max(
                              1,
                              Number(event.target.value) || 1,
                            ),
                          })
                        }
                        style={{
                          width: 64,
                          padding: '3px 4px',
                          border: '1px solid #e2dccd',
                          borderRadius: 6,
                          fontSize: 11,
                        }}
                      />
                      <span style={{ fontSize: 10, color: '#7c8a85' }}>分钟</span>
                      <button
                        type="button"
                        className="attachment-status-dismiss"
                        aria-label="删除误识别项"
                        title="删除误识别项"
                        onClick={() =>
                          setCandidates((previous) =>
                            previous.filter(
                              (item) => item.id !== candidate.id,
                            ),
                          )
                        }
                      >
                        <DeleteOutlined />
                      </button>
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 6,
                        marginTop: 5,
                        flexWrap: 'wrap',
                      }}
                    >
                      <span style={{ fontSize: 10, color: '#7c8a85' }}>
                        截止
                      </span>
                      <input
                        type="datetime-local"
                        value={candidate.deadline}
                        aria-label="截止日期"
                        onChange={(event) =>
                          updateCandidate(candidate.id, {
                            deadline: event.target.value,
                          })
                        }
                        style={{
                          padding: '2px 4px',
                          border: '1px solid #e2dccd',
                          borderRadius: 6,
                          fontSize: 10.5,
                        }}
                      />
                      <span style={{ fontSize: 10, color: '#9aa0a8' }}>
                        {candidate.sourcePage
                          ? `来源：第 ${candidate.sourcePage} 页`
                          : '来源页码未知'}
                      </span>
                    </div>

                    <p
                      style={{
                        margin: '4px 0 0',
                        fontSize: 10,
                        color: '#9aa0a8',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      原文：{candidate.snippet}
                    </p>
                    {candidate.lowConfidence && (
                      <p
                        style={{
                          margin: '3px 0 0',
                          fontSize: 10,
                          color: '#8a6a2f',
                        }}
                      >
                        低置信：{candidate.warnings.join('；')}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}

            {candidates.length > 0 && (
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'flex-end',
                  marginTop: 8,
                }}
              >
                <Button
                  size="small"
                  type="primary"
                  disabled={!candidates.some((item) => item.selected)}
                  onClick={confirmCandidates}
                >
                  确认这些任务（
                  {candidates.filter((item) => item.selected).length}）
                </Button>
              </div>
            )}
          </section>
        )}

        {children}

        <input
          ref={inputRef}
          type="file"
          accept={
            types.length > 0
              ? types.map((type) => `.${type}`).join(',')
              : undefined
          }
          onChange={handleChange}
          className="compose-file-input"
          tabIndex={-1}
          aria-hidden="true"
        />

        {dragging && (
          <div className="attachment-drop-overlay" aria-hidden="true">
            <InboxOutlined />
            <span>松开即可添加附件</span>
            <em>
              {types.length > 0
                ? `支持 ${types.join(' / ')}`
                : '附件解析待接入'}
            </em>
          </div>
        )}
      </div>
    </AttachmentContext.Provider>
  );
}

/**
 * 附件按钮只负责触发文件选择；上传、进度和状态由外层 AttachmentDropZone 提供。
 */
export default function AttachmentButton({
  className,
  disabled = false,
}: AttachmentButtonProps) {
  const context = useContext(AttachmentContext);

  if (!context) {
    return (
      <Tooltip title="附件上传尚未初始化，请刷新页面后重试">
        <span className="compose-disabled-wrap">
          <Button
            type="text"
            size="small"
            icon={<PaperClipOutlined />}
            aria-label="附件待接入"
            className={className}
            disabled
          >
            附件待接入
          </Button>
        </span>
      </Tooltip>
    );
  }

  if (context.types.length === 0) {
    return (
      <Tooltip title="后端 capabilities 未返回可用附件类型">
        <span className="compose-disabled-wrap">
          <Button
            type="text"
            size="small"
            icon={<PaperClipOutlined />}
            aria-label="附件待接入"
            className={className}
            disabled
          >
            附件待接入
          </Button>
        </span>
      </Tooltip>
    );
  }

  const tooltip = `支持 ${context.types.join(
    ' / ',
  )} 附件（≤ ${Math.round(context.maxBytes / 1024)} KB），也可以直接拖拽到输入框`;

  return (
    <Tooltip title={tooltip}>
      <Button
        type="text"
        size="small"
        icon={<PaperClipOutlined />}
        aria-label="上传附件"
        className={className}
        loading={context.busy}
        disabled={disabled || context.disabled || context.busy}
        onClick={context.openPicker}
      >
        附件
      </Button>
    </Tooltip>
  );
}
