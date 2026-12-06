"""织时 WeaveTime 数据结构定义（v1）。

对应文档：docs/06-scheduler-tool-and-agentarts.md 第 2 节。
这一层只做"结构 + 基本合法性"校验，不做排程可行性判断（那是在 scheduler / validator）。

规则：
- 未知字段直接报错，便于发现 LLM 工具调用时的字段拼写错误；
- 所有时间统一为带时区 datetime，内部按分钟整数运算；
- 默认值全部显式写在这里，保证不同机器解析结果一致。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .timeutil import (
    DAY_MINUTES,
    SchemaError,
    TZ,
    at_minutes,
    day_str,
    iso,
    monday_of,
    parse_dt,
    parse_hhmm,
)

SCHEMA_VERSION = "1.0.0"
TOOL_VERSION = "weavetime-scheduler/1.0.0"

PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
PRIORITY_CN = {"high": "高", "medium": "中", "low": "低"}

_RECURRENCE = {"none", "daily", "weekly"}
_ESTIMATE_SOURCE = {"user", "model", "history"}
_CONSTRAINT_LEVEL = {"hard", "soft"}
_TASK_TYPE = {"task", "event"}


def _require(obj: dict, key: str, path: str) -> Any:
    if key not in obj or obj[key] is None:
        raise SchemaError(f"缺少必填字段 '{key}'", f"{path}.{key}")
    return obj[key]


def _check_keys(obj: dict, allowed: set[str], path: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise SchemaError(f"存在未定义字段：{', '.join(unknown)}", path)


def _as_bool(value: Any, path: str) -> bool:
    if not isinstance(value, bool):
        raise SchemaError("必须是 true/false", path)
    return value


def _as_int(value: Any, path: str, minimum: int | None = None, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaError("必须是整数", path)
    if minimum is not None and value < minimum:
        raise SchemaError(f"不能小于 {minimum}", path)
    if maximum is not None and value > maximum:
        raise SchemaError(f"不能大于 {maximum}", path)
    return value


def _as_str(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SchemaError("必须是非空字符串", path)
    return value.strip()


def _as_list(value: Any, path: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise SchemaError("必须是数组", path)
    return value


# ---------------------------------------------------------------- 任务


@dataclass
class Task:
    id: str
    title: str
    deadline: datetime | None
    estimate_minutes: int
    priority: str = "medium"
    type: str = "task"
    estimate_source: str = "user"
    splittable: bool = True
    min_chunk_minutes: int = 30
    max_chunk_minutes: int | None = None
    depends_on: list[str] = field(default_factory=list)
    constraint_level: str = "hard"
    locked: bool = False
    start: datetime | None = None
    end: datetime | None = None
    source_text: str | None = None
    missing: list[str] = field(default_factory=list)
    confidence: float | None = None
    schedule_window_start: datetime | None = None
    schedule_window_end: datetime | None = None
    allowed_dates: list[str] = field(default_factory=list)
    day_window_start_minutes: int | None = None
    day_window_end_minutes: int | None = None
    daily_cap_minutes: int | None = None

    @property
    def priority_rank(self) -> int:
        return PRIORITY_RANK[self.priority]

    def to_dict(self) -> dict:
        data: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "type": self.type,
            "deadline": iso(self.deadline) if self.deadline else None,
            "estimateMinutes": self.estimate_minutes,
            "estimateSource": self.estimate_source,
            "priority": self.priority,
            "splittable": self.splittable,
            "minChunkMinutes": self.min_chunk_minutes,
            "maxChunkMinutes": self.max_chunk_minutes,
            "dependsOn": list(self.depends_on),
            "constraintLevel": self.constraint_level,
            "locked": self.locked,
            "sourceText": self.source_text,
            "missing": list(self.missing),
        }
        if self.start:
            data["start"] = iso(self.start)
        if self.end:
            data["end"] = iso(self.end)
        if self.confidence is not None:
            data["confidence"] = self.confidence
        if self.schedule_window_start:
            data["windowStart"] = iso(self.schedule_window_start)
        if self.schedule_window_end:
            data["windowEnd"] = iso(self.schedule_window_end)
        if self.allowed_dates:
            data["allowedDates"] = list(self.allowed_dates)
        if self.day_window_start_minutes is not None:
            data["dayWindowStart"] = fmt_hhmm(self.day_window_start_minutes)
        if self.day_window_end_minutes is not None:
            data["dayWindowEnd"] = fmt_hhmm(self.day_window_end_minutes)
        if self.daily_cap_minutes is not None:
            data["dailyCapMinutes"] = self.daily_cap_minutes
        return data

    @classmethod
    def parse(cls, raw: Any, path: str) -> "Task":
        if not isinstance(raw, dict):
            raise SchemaError("任务必须是对象", path)
        allowed = {
            "id", "title", "type", "deadline", "estimateMinutes", "estimateSource",
            "priority", "splittable", "minChunkMinutes", "maxChunkMinutes",
            "dependsOn", "constraintLevel", "locked", "start", "end",
            "sourceText", "missing", "confidence", "windowStart", "windowEnd",
            "allowedDates", "dayWindowStart", "dayWindowEnd", "dailyCapMinutes",
        }
        _check_keys(raw, allowed, path)
        task_id = _as_str(_require(raw, "id", path), f"{path}.id")
        p = f"{path}[{task_id}]"

        priority = raw.get("priority", "medium")
        if priority not in PRIORITY_RANK:
            raise SchemaError(f"priority 只能是 high/medium/low，收到 '{priority}'", f"{p}.priority")

        task_type = raw.get("type", "task")
        if task_type not in _TASK_TYPE:
            raise SchemaError(f"type 只能是 task/event，收到 '{task_type}'", f"{p}.type")

        estimate_source = raw.get("estimateSource", "user")
        if estimate_source not in _ESTIMATE_SOURCE:
            raise SchemaError(
                f"estimateSource 只能是 user/model/history，收到 '{estimate_source}'", f"{p}.estimateSource"
            )

        level = raw.get("constraintLevel", "hard")
        if level not in _CONSTRAINT_LEVEL:
            raise SchemaError(f"constraintLevel 只能是 hard/soft，收到 '{level}'", f"{p}.constraintLevel")

        deadline = parse_dt(raw["deadline"], f"{p}.deadline") if raw.get("deadline") else None
        estimate = _as_int(_require(raw, "estimateMinutes", p), f"{p}.estimateMinutes", minimum=15, maximum=1440)
        min_chunk = _as_int(raw.get("minChunkMinutes", 30), f"{p}.minChunkMinutes", minimum=15, maximum=240)
        max_chunk_raw = raw.get("maxChunkMinutes")
        max_chunk = _as_int(max_chunk_raw, f"{p}.maxChunkMinutes", minimum=15, maximum=240) if max_chunk_raw else None
        if max_chunk is not None and max_chunk < min_chunk:
            raise SchemaError("maxChunkMinutes 不能小于 minChunkMinutes", f"{p}.maxChunkMinutes")

        depends_on = [_as_str(x, f"{p}.dependsOn[]") for x in _as_list(raw.get("dependsOn"), f"{p}.dependsOn")]
        missing = [_as_str(x, f"{p}.missing[]") for x in _as_list(raw.get("missing"), f"{p}.missing")]

        start = parse_dt(raw["start"], f"{p}.start") if raw.get("start") else None
        end = parse_dt(raw["end"], f"{p}.end") if raw.get("end") else None
        if (start is None) != (end is None):
            raise SchemaError("start 与 end 必须同时提供", p)
        if start and end and end <= start:
            raise SchemaError("end 必须晚于 start", p)

        window_start = parse_dt(raw["windowStart"], f"{p}.windowStart") if raw.get("windowStart") else None
        window_end = parse_dt(raw["windowEnd"], f"{p}.windowEnd") if raw.get("windowEnd") else None
        if (window_start is None) != (window_end is None):
            raise SchemaError("windowStart 与 windowEnd 必须同时提供", p)
        if window_start and window_end and window_end <= window_start:
            raise SchemaError("windowEnd 必须晚于 windowStart", p)

        allowed_dates: list[str] = []
        for index, value in enumerate(_as_list(raw.get("allowedDates"), f"{p}.allowedDates")):
            text = _as_str(value, f"{p}.allowedDates[{index}]")
            try:
                allowed_dates.append(datetime.fromisoformat(text[:10]).date().isoformat())
            except ValueError as exc:
                raise SchemaError("allowedDates 必须是 YYYY-MM-DD", f"{p}.allowedDates[{index}]") from exc
        day_window_start = parse_hhmm(raw["dayWindowStart"], f"{p}.dayWindowStart") if raw.get("dayWindowStart") else None
        day_window_end = parse_hhmm(raw["dayWindowEnd"], f"{p}.dayWindowEnd") if raw.get("dayWindowEnd") else None
        if (day_window_start is None) != (day_window_end is None):
            raise SchemaError("dayWindowStart 与 dayWindowEnd 必须同时提供", p)
        if day_window_start is not None and day_window_end is not None and day_window_end <= day_window_start:
            raise SchemaError("dayWindowEnd 必须晚于 dayWindowStart", p)

        daily_cap_raw = raw.get("dailyCapMinutes")
        daily_cap = _as_int(daily_cap_raw, f"{p}.dailyCapMinutes", minimum=15, maximum=1440) if daily_cap_raw else None

        confidence = raw.get("confidence")
        if confidence is not None and not isinstance(confidence, (int, float)):
            raise SchemaError("confidence 必须是 0~1 的数字", f"{p}.confidence")

        return cls(
            id=task_id,
            title=_as_str(_require(raw, "title", path), f"{p}.title"),
            deadline=deadline,
            estimate_minutes=estimate,
            priority=priority,
            type=task_type,
            estimate_source=estimate_source,
            splittable=_as_bool(raw.get("splittable", True), f"{p}.splittable"),
            min_chunk_minutes=min_chunk,
            max_chunk_minutes=max_chunk,
            depends_on=depends_on,
            constraint_level=level,
            locked=_as_bool(raw.get("locked", False), f"{p}.locked"),
            start=start,
            end=end,
            source_text=raw.get("sourceText"),
            missing=missing,
            confidence=float(confidence) if confidence is not None else None,
            schedule_window_start=window_start,
            schedule_window_end=window_end,
            allowed_dates=allowed_dates,
            day_window_start_minutes=day_window_start,
            day_window_end_minutes=day_window_end,
            daily_cap_minutes=daily_cap,
        )


# ---------------------------------------------------------------- 固定事件


@dataclass
class Event:
    id: str
    title: str
    start: datetime
    end: datetime
    recurrence: str = "none"
    locked: bool = True

    def occurrences(self, horizon_start: datetime, horizon_end: datetime) -> list[tuple[datetime, datetime]]:
        """在规划周期内展开该事件的所有发生时间。"""
        span = self.end - self.start
        result: list[tuple[datetime, datetime]] = []
        if self.recurrence == "none":
            if self.end > horizon_start and self.start < horizon_end:
                result.append((self.start, self.end))
            return result

        step = {"daily": 1, "weekly": 7}[self.recurrence]
        cursor = self.start
        # 从周期起点之前第一次发生开始扫描，保证周期内所有次数都被覆盖
        while cursor > horizon_start:
            cursor = cursor - _days(step)
        while cursor < horizon_end:
            occurrence = (cursor, cursor + span)
            if occurrence[1] > horizon_start and occurrence[0] < horizon_end:
                result.append(occurrence)
            cursor = cursor + _days(step)
        return result

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "start": iso(self.start),
            "end": iso(self.end),
            "recurrence": self.recurrence,
            "locked": self.locked,
        }

    @classmethod
    def parse(cls, raw: Any, path: str) -> "Event":
        if not isinstance(raw, dict):
            raise SchemaError("事件必须是对象", path)
        allowed = {"id", "title", "start", "end", "recurrence", "locked"}
        _check_keys(raw, allowed, path)
        event_id = _as_str(_require(raw, "id", path), f"{path}.id")
        p = f"{path}[{event_id}]"
        recurrence = raw.get("recurrence", "none")
        if recurrence not in _RECURRENCE:
            raise SchemaError(f"recurrence 只能是 none/daily/weekly，收到 '{recurrence}'", f"{p}.recurrence")
        start = parse_dt(_require(raw, "start", p), f"{p}.start")
        end = parse_dt(_require(raw, "end", p), f"{p}.end")
        if end <= start:
            raise SchemaError("end 必须晚于 start", p)
        return cls(
            id=event_id,
            title=_as_str(_require(raw, "title", path), f"{p}.title"),
            start=start,
            end=end,
            recurrence=recurrence,
            locked=_as_bool(raw.get("locked", True), f"{p}.locked"),
        )


def _days(count: int):
    from datetime import timedelta

    return timedelta(days=count)


# ---------------------------------------------------------------- 约束与偏好


@dataclass
class Constraints:
    horizon_start: datetime
    horizon_days: int = 7
    sleep_start: int = 23 * 60 + 30
    sleep_end: int = 7 * 60 + 30
    work_window_start: int = 8 * 60
    work_window_end: int = 23 * 60
    daily_task_limit_minutes: int = 360
    focus_block_minutes: int = 90
    buffer_minutes: int = 15
    preferred_focus_windows: list[tuple[int, int]] = field(default_factory=list)
    no_work_days: list[int] = field(default_factory=list)
    granularity_minutes: int = 15
    not_before: datetime | None = None

    @property
    def horizon_end(self) -> datetime:
        from datetime import timedelta

        return self.horizon_start + timedelta(days=self.horizon_days)

    def to_dict(self) -> dict:
        from .timeutil import fmt_hhmm

        return {
            "horizonStart": iso(self.horizon_start),
            "horizonDays": self.horizon_days,
            "sleepStart": fmt_hhmm(self.sleep_start),
            "sleepEnd": fmt_hhmm(self.sleep_end),
            "workWindowStart": fmt_hhmm(self.work_window_start),
            "workWindowEnd": fmt_hhmm(self.work_window_end),
            "dailyTaskLimitMinutes": self.daily_task_limit_minutes,
            "focusBlockMinutes": self.focus_block_minutes,
            "bufferMinutes": self.buffer_minutes,
            "preferredFocusWindows": [[fmt_hhmm(a), fmt_hhmm(b)] for a, b in self.preferred_focus_windows],
            "noWorkDays": list(self.no_work_days),
            "granularityMinutes": self.granularity_minutes,
            **({"notBefore": iso(self.not_before)} if self.not_before else {}),
        }

    @classmethod
    def parse(cls, raw: Any, path: str, fallback_start: datetime | None = None) -> "Constraints":
        raw = raw or {}
        if not isinstance(raw, dict):
            raise SchemaError("constraints 必须是对象", path)
        allowed = {
            "horizonStart", "horizonDays", "sleepStart", "sleepEnd", "workWindowStart",
            "workWindowEnd", "dailyTaskLimitMinutes", "focusBlockMinutes", "bufferMinutes",
            "preferredFocusWindows", "noWorkDays", "granularityMinutes", "notBefore",
        }
        _check_keys(raw, allowed, path)

        if raw.get("horizonStart"):
            horizon_start = parse_dt(raw["horizonStart"], f"{path}.horizonStart").replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        elif fallback_start is not None:
            horizon_start = fallback_start
        else:
            raise SchemaError("缺少 horizonStart（规划周期起点，建议传周一）", f"{path}.horizonStart")

        windows: list[tuple[int, int]] = []
        for idx, item in enumerate(_as_list(raw.get("preferredFocusWindows"), f"{path}.preferredFocusWindows")):
            if not isinstance(item, list) or len(item) != 2:
                raise SchemaError("preferredFocusWindows 元素应为 ['09:00','11:30']", f"{path}.preferredFocusWindows[{idx}]")
            start = parse_hhmm(item[0], f"{path}.preferredFocusWindows[{idx}][0]")
            end = parse_hhmm(item[1], f"{path}.preferredFocusWindows[{idx}][1]")
            if end <= start:
                raise SchemaError("偏好时段结束必须晚于开始", f"{path}.preferredFocusWindows[{idx}]")
            windows.append((start, end))

        no_work_days = []
        for value in _as_list(raw.get("noWorkDays"), f"{path}.noWorkDays"):
            day = _as_int(value, f"{path}.noWorkDays[]", minimum=1, maximum=7)
            if day not in no_work_days:
                no_work_days.append(day)

        constraints = cls(
            horizon_start=horizon_start,
            horizon_days=_as_int(raw.get("horizonDays", 7), f"{path}.horizonDays", minimum=1, maximum=31),
            sleep_start=parse_hhmm(raw.get("sleepStart", "23:30"), f"{path}.sleepStart"),
            sleep_end=parse_hhmm(raw.get("sleepEnd", "07:30"), f"{path}.sleepEnd"),
            work_window_start=parse_hhmm(raw.get("workWindowStart", "08:00"), f"{path}.workWindowStart"),
            work_window_end=parse_hhmm(raw.get("workWindowEnd", "23:00"), f"{path}.workWindowEnd"),
            daily_task_limit_minutes=_as_int(
                raw.get("dailyTaskLimitMinutes", 360), f"{path}.dailyTaskLimitMinutes", minimum=30, maximum=1440
            ),
            focus_block_minutes=_as_int(
                raw.get("focusBlockMinutes", 90), f"{path}.focusBlockMinutes", minimum=15, maximum=480
            ),
            buffer_minutes=_as_int(raw.get("bufferMinutes", 15), f"{path}.bufferMinutes", minimum=0, maximum=120),
            preferred_focus_windows=sorted(windows),
            no_work_days=sorted(no_work_days),
            granularity_minutes=_as_int(
                raw.get("granularityMinutes", 15), f"{path}.granularityMinutes", minimum=5, maximum=60
            ),
            not_before=parse_dt(raw["notBefore"], f"{path}.notBefore") if raw.get("notBefore") else None,
        )
        if constraints.work_window_end <= constraints.work_window_start:
            raise SchemaError("workWindowEnd 必须晚于 workWindowStart", f"{path}.workWindowEnd")
        return constraints


# ---------------------------------------------------------------- 请求与结果


@dataclass
class ScheduleRequest:
    tasks: list[Task]
    events: list[Event]
    constraints: Constraints

    def to_dict(self) -> dict:
        return {
            "schemaVersion": SCHEMA_VERSION,
            "constraints": self.constraints.to_dict(),
            "events": [e.to_dict() for e in self.events],
            "tasks": [t.to_dict() for t in self.tasks],
        }

    @classmethod
    def parse(cls, raw: Any, path: str = "$") -> "ScheduleRequest":
        if not isinstance(raw, dict):
            raise SchemaError("请求体必须是 JSON 对象", path)
        allowed = {"schemaVersion", "tasks", "events", "constraints", "meta"}
        _check_keys(raw, allowed, path)

        tasks_raw = _as_list(_require(raw, "tasks", path), f"{path}.tasks")
        events_raw = _as_list(raw.get("events"), f"{path}.events")

        # 先用所有已知时间推断默认周期起点（周一），保证缺省行为可复现
        known: list[datetime] = []
        for item in tasks_raw + events_raw:
            if isinstance(item, dict):
                for key in ("deadline", "start"):
                    if item.get(key):
                        try:
                            known.append(parse_dt(item[key], f"{path}.{key}"))
                        except SchemaError:
                            continue
        fallback = monday_of(min(known)) if known else None

        constraints = Constraints.parse(raw.get("constraints"), f"{path}.constraints", fallback)
        tasks = [Task.parse(item, f"{path}.tasks") for item in tasks_raw]
        events = [Event.parse(item, f"{path}.events") for item in events_raw]

        ids = [t.id for t in tasks] + [e.id for e in events]
        duplicated = sorted({i for i in ids if ids.count(i) > 1})
        if duplicated:
            raise SchemaError(f"id 重复：{', '.join(duplicated)}", f"{path}.id")

        task_ids = {t.id for t in tasks}
        for task in tasks:
            unknown_dep = sorted(set(task.depends_on) - task_ids)
            if unknown_dep:
                raise SchemaError(
                    f"任务 {task.id} 依赖了不存在的任务：{', '.join(unknown_dep)}", f"{path}.tasks[{task.id}].dependsOn"
                )
            if task.id in task.depends_on:
                raise SchemaError(f"任务 {task.id} 不能依赖自己", f"{path}.tasks[{task.id}].dependsOn")

        return cls(tasks=tasks, events=events, constraints=constraints)


@dataclass
class PlanBlock:
    task_id: str
    task_title: str
    start: datetime
    end: datetime
    chunk_index: int
    chunk_minutes: int
    reason: str
    evidence: str
    confidence: str

    def to_dict(self) -> dict:
        return {
            "taskId": self.task_id,
            "taskTitle": self.task_title,
            "start": iso(self.start),
            "end": iso(self.end),
            "chunkIndex": self.chunk_index,
            "chunkMinutes": self.chunk_minutes,
            "reason": self.reason,
            "evidence": self.evidence,
            "confidence": self.confidence,
        }


@dataclass
class UnscheduledTask:
    task_id: str
    task_title: str
    reason_code: str
    reason: str
    placed_minutes: int
    remaining_minutes: int
    options: list[str]

    def to_dict(self) -> dict:
        return {
            "taskId": self.task_id,
            "taskTitle": self.task_title,
            "reasonCode": self.reason_code,
            "reason": self.reason,
            "placedMinutes": self.placed_minutes,
            "remainingMinutes": self.remaining_minutes,
            "options": list(self.options),
        }


@dataclass
class Issue:
    code: str
    severity: str
    message: str
    task_ids: list[str] = field(default_factory=list)
    start: datetime | None = None
    end: datetime | None = None

    def to_dict(self) -> dict:
        data: dict[str, Any] = {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "taskIds": list(self.task_ids),
        }
        if self.start:
            data["start"] = iso(self.start)
        if self.end:
            data["end"] = iso(self.end)
        return data


@dataclass
class Plan:
    blocks: list[PlanBlock]
    unscheduled: list[UnscheduledTask]
    issues: list[Issue]
    summary: dict

    def to_dict(self) -> dict:
        return {
            "blocks": [b.to_dict() for b in self.blocks],
            "unscheduled": [u.to_dict() for u in self.unscheduled],
            "issues": [i.to_dict() for i in self.issues],
            "summary": self.summary,
        }
