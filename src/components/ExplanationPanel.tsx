import {
  BulbOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  LinkOutlined,
  WarningFilled,
} from '@ant-design/icons';
import type { CheckItem, PlanBlock } from '../types';

interface ExplanationPanelProps {
  block: PlanBlock | null;
  checks: CheckItem[];
}

const kindText: Record<PlanBlock['kind'], string> = {
  hard: '固定安排 · 硬约束',
  task: '可排任务',
  soft: '软偏好',
};

const confidenceText: Record<PlanBlock['confidence'], string> = {
  high: '高置信',
  medium: '中置信',
  low: '低置信',
};

const priorityText: Record<NonNullable<PlanBlock['priority']>, string> = {
  high: '高优先级',
  medium: '中优先级',
  low: '低优先级',
};

function formatDate(date: string): string {
  const [year, month, day] = date.split('-').map(Number);
  const weekday = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][
    new Date(year, month - 1, day).getDay()
  ];
  return `${month}/${day} ${weekday}`;
}

export default function ExplanationPanel({ block, checks }: ExplanationPanelProps) {
  return (
    <aside className="panel explain-panel" aria-labelledby="explain-title">
      <div className="panel-head">
        <div>
          <p className="panel-kicker">EXPLAIN</p>
          <h2 id="explain-title">解释区</h2>
        </div>
        <BulbOutlined className="head-icon" aria-hidden="true" />
      </div>

      {block ? (
        <>
          <div className="explain-card">
            <div className="explain-tags">
              <span className={`kind-pill kind-${block.kind}`}>{kindText[block.kind]}</span>
              <span className={`confidence confidence-${block.confidence}`}>
                {confidenceText[block.confidence]}
              </span>
            </div>
            <h3>{block.title}</h3>
            <p className="explain-time">
              <ClockCircleOutlined /> {formatDate(block.date)} · {block.start}–{block.end}
            </p>
          </div>

          <div className="explain-section">
            <h4>为什么排在这里</h4>
            <p className="reason-text">{block.reason}</p>
          </div>

          {(block.priority || block.conflictNote) && (
            <div className="explain-section">
              <h4>优先级与冲突</h4>
              <div className="meta-list">
                {block.priority && (
                  <div className="meta-row">
                    <span>优先级</span>
                    <strong className={`priority-${block.priority}`}>
                      {priorityText[block.priority]}
                    </strong>
                  </div>
                )}
                {block.conflictNote && (
                  <div className="meta-row">
                    <span>冲突检查</span>
                    <p>{block.conflictNote}</p>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="explain-section">
            <h4>依据来源</h4>
            <ul className="evidence-list">
              {block.evidence.map((item) => (
                <li key={`${item.source}-${item.detail}`}>
                  <span className="evidence-source">
                    <LinkOutlined /> {item.source}
                  </span>
                  <p>{item.detail}</p>
                </li>
              ))}
            </ul>
          </div>

          <div className="explain-section">
            <h4>整周约束校验</h4>
            <ul className="check-list">
              {checks.map((check) => (
                <li className={`check-item is-${check.state}`} key={check.label}>
                  {check.state === 'pass' ? (
                    <CheckCircleFilled aria-label="通过" />
                  ) : (
                    <WarningFilled aria-label="提示" />
                  )}
                  <div>
                    <strong>{check.label}</strong>
                    <p>{check.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <p className="explain-note">
            理由由规划 Agent 生成；重叠、依赖、截止与负荷由确定性代码校验，不交给模型“感觉”。
          </p>
        </>
      ) : (
        <div className="explain-empty">
          <span className="empty-mark" aria-hidden="true">
            ✳
          </span>
          <h3>选一个时间块</h3>
          <p>点击周计划里的任意色块，这里会显示安排理由、依据来源、置信度和约束校验结果。</p>
        </div>
      )}
    </aside>
  );
}
