"""织时 WeaveTime 后端：时间与序列化工具。

设计约束（与答辩口径一致）：
- 全部运算基于整数分钟与带时区的 datetime，不使用浮点时间戳；
- 不使用 random / time.time / uuid 等不确定来源；
- JSON 输出使用固定排序的 canonical 形式，保证"相同输入 -> 相同输出"。
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

# 比赛与演示统一使用东八区
TZ = timezone(timedelta(hours=8))
DAY_MINUTES = 24 * 60


class SchemaError(ValueError):
    """输入 JSON 不符合结构定义。"""

    def __init__(self, message: str, path: str = "$", details: list | None = None):
        super().__init__(f"{path}: {message}")
        self.message = message
        self.path = path
        self.details = details or [{"path": path, "message": message}]


# ---------------------------------------------------------------- 时间解析


def parse_dt(value: Any, path: str = "$") -> datetime:
    """解析 ISO8601 时间；缺少时区时按东八区处理（避免不同机器结果不同）。"""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:  # noqa: PERF203
            raise SchemaError(f"无法解析时间 '{value}'，应为 ISO8601，如 2026-10-30T18:00:00+08:00", path) from exc
    else:
        raise SchemaError("时间必须是 ISO8601 字符串", path)

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def parse_hhmm(value: Any, path: str = "$") -> int:
    """解析 'HH:MM' 为当天分钟数。"""
    if not isinstance(value, str):
        raise SchemaError("时刻必须是 'HH:MM' 字符串", path)
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise SchemaError(f"时刻格式应为 'HH:MM'，收到 '{value}'", path)
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise SchemaError(f"时刻格式应为 'HH:MM'，收到 '{value}'", path) from exc
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise SchemaError(f"时刻超出范围：'{value}'", path)
    return hour * 60 + minute


def fmt_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def iso(dt: datetime) -> str:
    """统一输出格式，秒为 00，避免同一时刻出现两种字符串。"""
    return dt.replace(second=0, microsecond=0).isoformat()


def fmt_dt(dt: datetime) -> str:
    """MM-DD HH:MM，用于人可读的提示信息。"""
    return dt.strftime("%m-%d %H:%M")


def fmt_time(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def day_str(dt: datetime) -> str:
    return dt.date().isoformat()


def weekday_cn(dt: datetime) -> str:
    return "一二三四五六日"[dt.weekday()]


def monday_of(dt: datetime) -> datetime:
    """返回 dt 所在自然周的周一 00:00。"""
    d = dt.date() - timedelta(days=dt.weekday())
    return datetime(d.year, d.month, d.day, tzinfo=TZ)


def at_minutes(day: date, minutes: int) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=TZ) + timedelta(minutes=minutes)


# ---------------------------------------------------------------- 区间运算
# 区间统一表示为 (start_datetime, end_datetime)，start < end


def merge_intervals(intervals: Iterable[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """合并重叠或相邻区间，返回按开始时间排序的列表。"""
    items = sorted((s, e) for s, e in intervals if e > s)
    merged: list[tuple[datetime, datetime]] = []
    for start, end in items:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def subtract(base: tuple[datetime, datetime], blocks: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """从 base 中扣除 blocks，返回剩余区间列表。"""
    result = [base]
    for b_start, b_end in merge_intervals(blocks):
        next_result: list[tuple[datetime, datetime]] = []
        for r_start, r_end in result:
            if b_end <= r_start or b_start >= r_end:
                next_result.append((r_start, r_end))
                continue
            if r_start < b_start:
                next_result.append((r_start, b_start))
            if b_end < r_end:
                next_result.append((b_end, r_end))
        result = next_result
    return [(s, e) for s, e in result if e > s]


def overlaps(a: tuple[datetime, datetime], b: tuple[datetime, datetime]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def gap_minutes(a: tuple[datetime, datetime], b: tuple[datetime, datetime]) -> int:
    """两个区间之间的间隔分钟数；重叠时返回负值。"""
    if a[1] <= b[0]:
        return int((b[0] - a[1]).total_seconds() // 60)
    if b[1] <= a[0]:
        return int((a[0] - b[1]).total_seconds() // 60)
    return -int((min(a[1], b[1]) - max(a[0], b[0])).total_seconds() // 60)


def duration_minutes(interval: tuple[datetime, datetime]) -> int:
    return int((interval[1] - interval[0]).total_seconds() // 60)


# ---------------------------------------------------------------- 序列化


def canonical_json(obj: Any) -> str:
    """稳定 JSON：键排序、无空白、中文不转义。用于稳定性对比与请求指纹。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fingerprint(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()[:16]


def dumps_pretty(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)
