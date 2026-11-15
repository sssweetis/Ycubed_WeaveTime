import {
  CheckOutlined,
  CloseOutlined,
  LoadingOutlined,
} from '@ant-design/icons';
import type { ConversationPhase, ValidationStatus } from '../types';

interface AgentTraceProps {
  activeStep: number;
  running: boolean;
  validationStatus: ValidationStatus;
  needConfirmation: boolean;
  hasError: boolean;
  confirmed: boolean;
  phase?: ConversationPhase;
  planStale?: boolean;
}

type TraceState = 'pending' | 'active' | 'done' | 'failed';

const steps = [
  { label: '理解需求', short: '理解', hint: '解析需求与约束' },
  { label: '抽取任务', short: '抽取', hint: '抽取任务与估时' },
  { label: '调用 schedule_week', short: '排程', hint: '调用排程工具' },
  { label: '校验', short: '校验', hint: '检查冲突与负荷' },
  { label: '等待确认', short: '确认', hint: '等待用户确认' },
];

export default function AgentTrace({
  activeStep,
  running,
  validationStatus,
  needConfirmation,
  hasError,
  confirmed,
  phase = 'negotiation',
  planStale = false,
}: AgentTraceProps) {
  const stepState = (index: number): TraceState => {
    if (index === 4 && confirmed) {
      return 'done';
    }
    if (index === 3 && (hasError || validationStatus === 'fail')) {
      return 'failed';
    }
    if (activeStep < 0) {
      return 'pending';
    }
    if (index < activeStep) {
      return 'done';
    }
    if (index === activeStep) {
      return 'active';
    }
    return 'pending';
  };

  const hintFor = (index: number): string => {
    if (index === 3) {
      if (hasError || validationStatus === 'fail') {
        return '校验失败';
      }
      if (planStale) {
        return '需要重新校验';
      }
      if (validationStatus === 'not_run') {
        return '尚未校验';
      }
      return '校验通过';
    }
    if (index === 4) {
      if (phase === 'clarification') {
        return '等待补充信息';
      }
      if (phase === 'proposal') {
        return '等待用户确认';
      }
      if (phase === 'negotiation') {
        return '继续协商';
      }
      if (phase === 'confirmed') {
        return '已确认';
      }
      return needConfirmation ? '需要用户确认' : '无需确认';
    }
    return steps[index].hint;
  };

  const failed = hasError || validationStatus === 'fail';
  const statusLabel = running
    ? '运行中'
    : hasError
      ? '请求失败'
      : planStale
        ? '计划已变化'
        : phase === 'clarification'
          ? '等待补充信息'
          : validationStatus === 'fail'
            ? '校验失败'
            : phase === 'proposal'
              ? '方案待确认'
              : phase === 'negotiation'
                ? '协商中'
                : phase === 'confirmed'
                  ? '已确认'
                  : activeStep < 0
                    ? '等待输入'
                    : '已完成';

  return (
    <section className="agent-trace" aria-labelledby="agent-trace-title">
      <div className="trace-head">
        <div>
          <p className="panel-kicker">AGENT TRACE</p>
          <h2 id="agent-trace-title">Agent 运行轨迹</h2>
        </div>
        <span
          className={`trace-status${running ? ' is-running' : ''}${
            failed && !running ? ' is-failed' : ''
          }`}
        >
          {running && <LoadingOutlined />}
          {statusLabel}
        </span>
      </div>

      <ol className="trace-steps">
        {steps.map((step, index) => {
          const state = stepState(index);
          return (
            <li className={`trace-step trace-${state}`} key={step.label}>
              <span className="trace-node" aria-hidden="true">
                {state === 'done' && <CheckOutlined />}
                {state === 'failed' && <CloseOutlined />}
                {state === 'active' && <span className="trace-dot" />}
                {state === 'pending' && index + 1}
              </span>
              <strong>
                <span className="trace-label-full">{step.label}</span>
                <span className="trace-label-short">{step.short}</span>
              </strong>
              <span className="trace-hint">{hintFor(index)}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
