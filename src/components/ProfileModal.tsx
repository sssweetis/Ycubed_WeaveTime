import { useRef } from 'react';
import type { ChangeEvent } from 'react';
import { Avatar, Button, Input, Modal, message as antdMessage } from 'antd';
import { UploadOutlined, UserOutlined } from '@ant-design/icons';

interface ProfileModalProps {
  open: boolean;
  nickname: string;
  avatar: string | null;
  onNicknameChange: (value: string) => void;
  onAvatarChange: (value: string | null) => void;
  onCancel: () => void;
  onSave: () => void;
}

export default function ProfileModal({
  open,
  nickname,
  avatar,
  onNicknameChange,
  onAvatarChange,
  onCancel,
  onSave,
}: ProfileModalProps) {
  const fileRef = useRef<HTMLInputElement>(null);

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) {
      return;
    }
    if (!file.type.startsWith('image/')) {
      antdMessage.error('请选择图片文件');
      return;
    }
    if (file.size > 8 * 1024 * 1024) {
      antdMessage.error('图片不能超过 8MB');
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      const image = new Image();
      image.onload = () => {
        const size = 128;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const context = canvas.getContext('2d');
        if (!context) {
          antdMessage.error('图片处理失败');
          return;
        }
        const scale = Math.max(size / image.width, size / image.height);
        const width = image.width * scale;
        const height = image.height * scale;
        context.drawImage(
          image,
          (size - width) / 2,
          (size - height) / 2,
          width,
          height,
        );
        onAvatarChange(canvas.toDataURL('image/jpeg', 0.85));
      };
      image.onerror = () => antdMessage.error('图片读取失败');
      image.src = String(reader.result);
    };
    reader.onerror = () => antdMessage.error('图片读取失败');
    reader.readAsDataURL(file);
  };

  return (
    <Modal
      title="修改个人信息"
      open={open}
      onCancel={onCancel}
      onOk={onSave}
      okText="保存"
      cancelText="取消"
      okButtonProps={{ disabled: !nickname.trim() }}
    >
      <div className="profile-editor">
        <div className="profile-avatar-editor">
          <Avatar
            size={72}
            className="profile-avatar"
            src={avatar ?? undefined}
            icon={avatar ? undefined : <UserOutlined />}
          />
          <div className="profile-avatar-actions">
            <Button
              icon={<UploadOutlined />}
              onClick={() => fileRef.current?.click()}
            >
              上传本地图片
            </Button>
            {avatar && (
              <Button type="text" danger onClick={() => onAvatarChange(null)}>
                恢复默认头像
              </Button>
            )}
          </div>
        </div>

        <label className="profile-field">
          <span>昵称</span>
          <Input
            value={nickname}
            onChange={(event) => onNicknameChange(event.target.value)}
            placeholder="请输入昵称"
            maxLength={20}
            showCount
          />
        </label>

        <p className="profile-hint">
          头像和昵称只保存在当前浏览器本地，不会上传到服务器。
        </p>

        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          hidden
          onChange={handleFile}
        />
      </div>
    </Modal>
  );
}
