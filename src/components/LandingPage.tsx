import { Button } from 'antd';
import {
  ArrowRightOutlined,
  CommentOutlined,
  HistoryOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons';
import { adaptPlanResponse } from '../api/contractAdapter';
import { demoPlanResponse, samplePrompts } from '../data/mockData';
import { mockBlockState } from '../data/mockCardState';

const demoPlan = adaptPlanResponse(demoPlanResponse, mockBlockState);

interface LandingPageProps {
  onStart: () => void;
  onPickPrompt: (prompt: string) => void;
}

const features = [
  {
    icon: <CommentOutlined />,
    index: '01',
    title: '会协商',
    text: '信息不足时主动追问，每次只问 2–3 个真正卡住排程的问题，不擅自假设。',
  },
  {
    icon: <SafetyCertificateOutlined />,
    index: '02',
    title: '会守约束',
    text: '上课、考试、截止时间是不可动的硬约束；运动、休息、专注时段由确定性代码校验。',
  },
  {
    icon: <HistoryOutlined />,
    index: '03',
    title: '会复盘',
    text: '记录预计与实际耗时，用真实执行数据修正下一次估时，而不是每周从零开始。',
  },
];

const steps = [
  { step: '输入', text: '一段大白话，或粘贴课程通知' },
  { step: '追问', text: '只补影响可行性的关键信息' },
  { step: '排程', text: '生成 7 天计划并做约束校验' },
  { step: '变更', text: '打断发生时只改必须改的部分' },
];

const helpTopics = [
  {
    title: '1. 如何输入任务',
    text: '直接说清“哪天、做什么、大概多久”，例如：“周五下午交实验报告，大概 2 小时”。信息不全时系统会追问截止时间或时长。',
  },
  {
    title: '2. 如何上传文档',
    text: '点击回形针，或把 PDF、Word、图片拖到输入框。PDF / Word 会提取文字并拆成候选任务；图片和扫描件会尝试 OCR；无法识别时会提示用户手动补充，不会自动创建任务。',
  },
  {
    title: '3. 如何确认候选任务',
    text: '解析完成后先出现“从文件中找到 N 件事”。逐条勾选、改名、补充时长和截止日期，删除误识别项，最后点“确认这些任务”才会进入排程。',
  },
  {
    title: '4. 删除时间段的区别',
    text: '“只删除这个时间段”会保留任务，少排的时间进入未排项；“缩短任务总时长”会直接从任务总时长里扣除该时间块，不进入未排项；“删除整个任务”会移除全部时间段。',
  },
  {
    title: '5. 如何修改最后一条消息',
    text: '在最后一条用户消息上点“修改并重新生成”，原文会回到输入框，修改后发送即可重新规划；任务相关消息删除时会提示回退后续对话和未确认方案。',
  },
];

export function HelpContent() {
  return (
    <div className="help-content">
      {helpTopics.map((topic) => (
        <section className="help-topic" key={topic.title}>
          <h3>{topic.title}</h3>
          <p>{topic.text}</p>
        </section>
      ))}
    </div>
  );
}

export default function LandingPage({ onStart, onPickPrompt }: LandingPageProps) {
  return (
    <main className="landing">
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow">HUAWEI ICT · 赛题 2 · AgentArts</p>
          <h1>
            把这一周，织成
            <br />
            一份<span className="hero-em">能执行</span>的计划。
          </h1>
          <p className="hero-lead">
            课程、DDL、会议和个人目标，常常散落在聊天记录里。织时先把它们理清、问清，
            再排成一张守住硬约束、说得清理由的周计划；被打断时，只做最小调整。
          </p>
          <div className="hero-actions">
            <Button type="primary" size="large" onClick={onStart}>
              开始规划这一周
              <ArrowRightOutlined />
            </Button>
            <Button size="large" className="ghost-button" onClick={onStart}>
              查看线框工作台
            </Button>
          </div>
          <p className="hero-note">
            当前为 10/31 契约 v1 Mock · 数据来源 examples/demo-response-1031.json
          </p>
        </div>

        <div className="hero-preview" aria-label="一周计划缩略预览">
          <div className="preview-head">
            <span>本周计划</span>
            <span className="preview-range">{demoPlan.rangeLabel}</span>
          </div>
          <div className="preview-grid">
            {demoPlan.days.map((day) => (
              <div className="preview-day" key={day.date}>
                <span className="preview-day-label">{day.label}</span>
                <div className="preview-blocks">
                  {day.blocks.map((item) => (
                    <span
                      key={item.key}
                      className={`preview-block kind-${item.kind}`}
                      title={`${item.start_time} ${item.taskTitle}`}
                    >
                      {item.start_time}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <div className="preview-foot">
            <span>
              <i className="dot dot-task" /> 硬约束任务
            </span>
            <span>
              <i className="dot dot-soft" /> 软约束任务
            </span>
          </div>
        </div>
      </section>

      <section className="feature-section" aria-labelledby="feature-title">
        <div className="section-heading">
          <p className="eyebrow">WHY WEAVETIME</p>
          <h2 id="feature-title">不是又一个日历，而是会协商、会守约束、会复盘的规划 Agent</h2>
        </div>
        <div className="feature-grid">
          {features.map((feature) => (
            <article className="feature-card" key={feature.title}>
              <div className="feature-top">
                <span className="feature-icon">{feature.icon}</span>
                <span className="feature-index">{feature.index}</span>
              </div>
              <h3>{feature.title}</h3>
              <p>{feature.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="flow-section" aria-labelledby="flow-title">
        <div className="section-heading">
          <p className="eyebrow">HOW IT WORKS</p>
          <h2 id="flow-title">四步走完一次规划闭环</h2>
        </div>
        <ol className="flow-list">
          {steps.map((item, index) => (
            <li key={item.step} className="flow-item">
              <span className="flow-step">{String(index + 1).padStart(2, '0')}</span>
              <div>
                <strong>{item.step}</strong>
                <p>{item.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="prompt-section" aria-labelledby="prompt-title">
        <div className="prompt-copy">
          <p className="eyebrow">TRY A PROMPT</p>
          <h2 id="prompt-title">先看看别人会怎么开口</h2>
          <p>点一句示例，直接带进对话区。真实 Agent 接入后，这就是一次完整规划的开始。</p>
        </div>
        <div className="prompt-list">
          {samplePrompts.map((prompt) => (
            <button
              type="button"
              className="prompt-chip"
              key={prompt}
              onClick={() => onPickPrompt(prompt)}
            >
              <span>{prompt}</span>
              <ArrowRightOutlined />
            </button>
          ))}
        </div>
      </section>

      <footer className="landing-footer">
        <span>Y_Cubed · 织时 WeaveTime</span>
        <span>前端线框 · 2026-10-29</span>
      </footer>
    </main>
  );
}
