import { useRef, useState } from 'react';
import type { ChangeEvent } from 'react';
import { Button, Tooltip, message as antdMessage } from 'antd';
import { PaperClipOutlined } from '@ant-design/icons';
import { RealPlanApiError, parseAttachment } from '../api/realPlanApi';

interface AttachmentButtonProps {
  types: string[];
  maxBytes?: number;
  disabled?: boolean;
  className?: string;
  onText: (text: string) => void;
}

const TEXT_TYPES = new Set(['txt', 'md', 'markdown', 'csv']);

function toBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  const chunk = 0x8000;
  let binary = '';
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return window.btoa(binary);
}

/**
 * 首页与工作台共用的附件入口，保证文件选择、格式校验、上传接口和
 * Tooltip 文案完全一致。
 */
export default function AttachmentButton({
  types,
  maxBytes = 64 * 1024,
  disabled = false,
  className,
  onText,
}: AttachmentButtonProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);

  if (types.length === 0) {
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

  const tooltip = `支持 ${types.join(
    ' / ',
  )} 附件（≤ ${Math.round(maxBytes / 1024)} KB）`;

  const handleChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) {
      return;
    }

    const ext = file.name.includes('.')
      ? file.name.split('.').pop()?.toLowerCase() ?? ''
      : '';
    if (!types.includes(ext)) {
      antdMessage.error(`仅支持 ${types.join(' / ')} 文件`);
      return;
    }
    if (maxBytes > 0 && file.size > maxBytes) {
      antdMessage.error(`文件不能超过 ${Math.round(maxBytes / 1024)} KB`);
      return;
    }

    setUploading(true);
    try {
      const isText = TEXT_TYPES.has(ext);
      const parsed = await parseAttachment({
        filename: file.name,
        ...(isText
          ? { content: await file.text() }
          : { content_base64: toBase64(await file.arrayBuffer()) }),
      });
      if (parsed.text) {
        onText(parsed.text);
      }
      antdMessage.success(parsed.message);
    } catch (error) {
      antdMessage.error(
        error instanceof RealPlanApiError
          ? error.message
          : '附件上传失败，请稍后重试',
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <>
      <Tooltip title={tooltip}>
        <Button
          type="text"
          size="small"
          icon={<PaperClipOutlined />}
          aria-label="上传附件"
          className={className}
          loading={uploading}
          disabled={disabled || uploading}
          onClick={() => inputRef.current?.click()}
        >
          附件
        </Button>
      </Tooltip>
      <input
        ref={inputRef}
        type="file"
        accept={types.map((type) => `.${type}`).join(',')}
        onChange={handleChange}
        className="compose-file-input"
        tabIndex={-1}
        aria-hidden="true"
      />
    </>
  );
}
