import { useEffect, useState } from 'react';
import type { TaskStatus } from '../types';

interface DeadlineCountdownProps {
  deadline: string;
  status: TaskStatus;
}

function formatDuration(milliseconds: number): string {
  const totalMinutes = Math.max(1, Math.floor(milliseconds / 60000));
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor((totalMinutes % 1440) / 60);
  const minutes = totalMinutes % 60;

  if (days > 0) {
    return `${days} 天 ${hours} 小时`;
  }
  if (hours > 0) {
    return `${hours} 小时 ${minutes} 分`;
  }
  return `${minutes} 分钟`;
}

export default function DeadlineCountdown({
  deadline,
  status,
}: DeadlineCountdownProps) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (status === 'done') {
      return;
    }

    const timer = window.setInterval(() => {
      setNow(Date.now());
    }, 60000);

    return () => {
      window.clearInterval(timer);
    };
  }, [status]);

  if (status === 'done') {
    return <span className="deadline-countdown is-done">已完成</span>;
  }

  if (status === 'overdue') {
    return <span className="deadline-countdown is-overdue">已超时</span>;
  }

  const target = new Date(deadline).getTime();
  if (Number.isNaN(target)) {
    return null;
  }

  const remaining = target - now;
  if (remaining <= 0) {
    return (
      <span className="deadline-countdown is-overdue">
        已超时 {formatDuration(Math.abs(remaining))}
      </span>
    );
  }

  return (
    <span className="deadline-countdown">
      剩余 {formatDuration(remaining)}
    </span>
  );
}
