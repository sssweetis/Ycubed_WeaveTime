"""日期与周规则：统一“今天 / 本周 / 任务状态”的口径。

规则（后端唯一来源）：
1. 所有“今天”都取 Asia/Shanghai 的真实日期，不用客户端传的日期；
2. 未显式指定 `week_start` 时，**永远使用真实当天所在的周一**；
3. 显式传入的 `week_start` 会被归一化到那一周的周一，并在响应里注明来源
   （`explicit` / `today`），方便排查“为什么排到了别的周”；
4. 任务状态统一为 `todo / doing / done / overdue`，其中 `overdue` 是派生值：
   未完成且截止时间早于当前时间。旧数据里的 `pending` 读入时视为 `todo`。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .timeutil import TZ, parse_dt

STATUS_TODO = "todo"
STATUS_DOING = "doing"
STATUS_DONE = "done"
STATUS_OVERDUE = "overdue"
VALID_STATUS = {STATUS_TODO, STATUS_DOING, STATUS_DONE}
LEGACY_STATUS = {"pending": STATUS_TODO}


class WeekRuleError(ValueError):
    def __init__(self, message: str, path: str = "$.week_start"):
        super().__init__(message)
        self.message = message
        self.path = path


def now() -> datetime:
    """当前时间（东八区）。测试可 monkeypatch。"""
    return datetime.now(TZ)


def today() -> date:
    return now().date()


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def current_week_start() -> date:
    return monday_of(today())


def resolve_week(week_start: str | None) -> tuple[date, str]:
    """返回 (该周周一, 来源)。来源用于健康检查与响应字段。"""
    if not week_start:
        return current_week_start(), "today"
    try:
        parsed = datetime.strptime(week_start.strip()[:10], "%Y-%m-%d").date()
    except ValueError as exc:
        raise WeekRuleError(f"week_start 必须是 YYYY-MM-DD，收到 '{week_start}'") from exc
    return monday_of(parsed), "explicit"


def week_end(week_start: date) -> date:
    return week_start + timedelta(days=6)


def week_days(week_start: date) -> list[date]:
    return [week_start + timedelta(days=offset) for offset in range(7)]


def normalise_status(value: str | None, *, done_at_any_time: bool = False) -> str:
    """把旧状态归一化到 todo/doing/done；overdue 由 derive_status 计算。"""
    text = (value or STATUS_TODO).strip().lower()
    text = LEGACY_STATUS.get(text, text)
    if text not in VALID_STATUS:
        raise WeekRuleError(f"status 只能是 todo / doing / done，收到 '{value}'", "$.status")
    return text


def derive_status(status: str, deadline: str | None, *, reference: datetime | None = None) -> str:
    """在返回给前端前派生 overdue；已完成为 done 的不算逾期。"""
    if status == STATUS_DONE:
        return STATUS_DONE
    if not deadline:
        return status
    try:
        due = parse_dt(deadline)
    except Exception:  # noqa: BLE001
        return status
    if due < (reference or now()):
        return STATUS_OVERDUE
    return status


def week_context() -> dict:
    """给 /healthz 与响应使用的统一上下文。"""
    current = current_week_start()
    return {
        "today": today().isoformat(),
        "currentWeekStart": current.isoformat(),
        "currentWeekEnd": week_end(current).isoformat(),
        "timezone": "Asia/Shanghai",
    }
