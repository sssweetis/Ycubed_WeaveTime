import { useRef } from 'react';
import type { ChangeEvent } from 'react';
import {
  Avatar,
  Button,
  Divider,
  Input,
  InputNumber,
  Modal,
  Popover,
  Select,
  Switch,
  message as antdMessage,
} from 'antd';
import {
  QuestionCircleOutlined,
  UploadOutlined,
  UserOutlined,
} from '@ant-design/icons';
import type { UserProfile } from '../data/profileStore';

interface ProfileModalProps {
  open: boolean;
  profile: UserProfile;
  onChange: (profile: UserProfile) => void;
  onCancel: () => void;
  onSave: () => void;
}

const genderOptions = [
  { value: 'male', label: '男' },
  { value: 'female', label: '女' },
  { value: 'other', label: '其他' },
  { value: 'prefer_not_to_say', label: '不愿透露' },
];

const gradeOptions = [
  { value: '大一', label: '大一' },
  { value: '大二', label: '大二' },
  { value: '大三', label: '大三' },
  { value: '大四', label: '大四' },
  { value: '研一', label: '研一' },
  { value: '研二', label: '研二' },
  { value: '研三', label: '研三' },
  { value: '已毕业', label: '已毕业' },
  { value: '其他', label: '其他' },
];

const usageContent = (
  <div className="profile-usage-popover">
    <p><strong>头像和昵称</strong>只保存在当前浏览器，不会上传服务器。</p>
    <p><strong>学校、年级、专业和年龄</strong>会在你开启“用于个性化排程”后，随对话发送给排程服务，用来理解学制、学期和校园场景。</p>
    <p><strong>性别、年龄段等信息</strong>只用于个人资料展示，不决定任务优先级，也不会影响任务是否被安排。</p>
    <p>你可以随时关闭开关或清空学习资料。</p>
  </div>
);

export default function ProfileModal({
  open,
  profile,
  onChange,
  onCancel,
  onSave,
}: ProfileModalProps) {
  const fileRef = useRef<HTMLInputElement>(null);

  const patch = (next: Partial<UserProfile>) => onChange({ ...profile, ...next });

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
        patch({ avatar: canvas.toDataURL('image/jpeg', 0.85) });
      };
      image.onerror = () => antdMessage.error('图片读取失败');
      image.src = String(reader.result);
    };
    reader.onerror = () => antdMessage.error('图片读取失败');
    reader.readAsDataURL(file);
  };

  const clearStudyProfile = () => {
    patch({
      gender: '',
      age: null,
      school: '',
      grade: '',
      major: '',
      personalizationEnabled: false,
    });
  };

  return (
    <Modal
      title="个人资料"
      open={open}
      width={640}
      onCancel={onCancel}
      onOk={onSave}
      okText="保存"
      cancelText="取消"
      okButtonProps={{ disabled: !profile.nickname.trim() }}
    >
      <div className="profile-editor">
        <div className="profile-avatar-editor">
          <Avatar
            size={72}
            className="profile-avatar"
            src={profile.avatar ?? undefined}
            icon={profile.avatar ? undefined : <UserOutlined />}
          />
          <div className="profile-avatar-actions">
            <Button
              icon={<UploadOutlined />}
              onClick={() => fileRef.current?.click()}
            >
              上传本地图片
            </Button>
            {profile.avatar && (
              <Button type="text" danger onClick={() => patch({ avatar: null })}>
                恢复默认头像
              </Button>
            )}
          </div>
        </div>

        <div className="profile-field-grid">
          <label className="profile-field profile-field-wide">
            <span>昵称</span>
            <Input
              value={profile.nickname}
              onChange={(event) => patch({ nickname: event.target.value })}
              placeholder="请输入昵称"
              maxLength={20}
              showCount
            />
          </label>

          <label className="profile-field">
            <span>性别（可不填）</span>
            <Select
              allowClear
              placeholder="可不填"
              value={profile.gender || undefined}
              options={genderOptions}
              onChange={(value) => patch({ gender: value ?? '' })}
            />
          </label>

          <label className="profile-field">
            <span>年龄</span>
            <InputNumber
              min={1}
              max={120}
              precision={0}
              placeholder="可不填"
              value={profile.age}
              onChange={(value) => patch({ age: typeof value === 'number' ? value : null })}
            />
          </label>

          <label className="profile-field">
            <span>学校</span>
            <Input
              value={profile.school}
              onChange={(event) => patch({ school: event.target.value })}
              placeholder="例如：陕西师范大学"
              maxLength={60}
            />
          </label>

          <label className="profile-field">
            <span>年级</span>
            <Select
              allowClear
              placeholder="可不填"
              value={profile.grade || undefined}
              options={gradeOptions}
              onChange={(value) => patch({ grade: value ?? '' })}
            />
          </label>

          <label className="profile-field profile-field-wide">
            <span>专业 / 学院</span>
            <Input
              value={profile.major}
              onChange={(event) => patch({ major: event.target.value })}
              placeholder="例如：计算机科学学院"
              maxLength={60}
            />
          </label>
        </div>

        <Divider className="profile-divider">个性化与隐私</Divider>

        <div className="profile-personalization-row">
          <div>
            <strong>允许用于个性化排程</strong>
            <p>开启后，仅将学校、年级、专业和年龄作为上下文，用于理解学期、课程与校园场景。</p>
          </div>
          <Switch
            checked={profile.personalizationEnabled}
            onChange={(checked) => patch({ personalizationEnabled: checked })}
          />
        </div>

        <div className="profile-usage-row">
          <span>资料如何使用？</span>
          <Popover
            trigger="click"
            placement="topLeft"
            title="资料用途与隐私"
            content={usageContent}
          >
            <Button
              type="text"
              size="small"
              shape="circle"
              icon={<QuestionCircleOutlined />}
              aria-label="查看资料用途与隐私说明"
              title="查看资料用途与隐私说明"
            />
          </Popover>
          <Button type="link" danger size="small" onClick={clearStudyProfile}>
            清空学习资料
          </Button>
        </div>

        <p className="profile-hint">
          所有字段除昵称外均可留空。头像和昵称只保存在当前浏览器；关闭个性化后，资料不会随对话发送。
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
