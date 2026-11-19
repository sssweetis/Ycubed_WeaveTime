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
  InboxOutlined,
  LoadingOutlined,
  PaperClipOutlined,
} from '@ant-design/icons';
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
  onText: (text: string) => void;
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
  onText,
  children,
}: AttachmentDropZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);
  const [statuses, setStatuses] = useState<AttachmentStatus[]>([]);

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
      patchStatus(id, {
        phase: 'success',
        progress: 100,
        message: parsed.text ? '解析成功 · 已加入输入框' : '解析成功',
      });
      if (parsed.text) {
        onText(parsed.text);
      }
      antdMessage.success(parsed.message || '附件解析成功');
    } catch (error) {
      if (settled) {
        return;
      }
      settled = true;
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
