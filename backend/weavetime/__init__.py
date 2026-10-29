"""织时 WeaveTime 后端包。

- models：数据结构与 JSON 解析
- scheduler：确定性排程器 v1
- validator：确定性校验器
- service：本地 HTTP 服务（纯标准库，零依赖）
- cli：命令行入口，用于跑测试样例与稳定性检查
"""

from .models import (  # noqa: F401
    SCHEMA_VERSION,
    TOOL_VERSION,
    Event,
    Issue,
    Plan,
    PlanBlock,
    ScheduleRequest,
    SchemaError,
    Task,
    UnscheduledTask,
)
from .scheduler import schedule  # noqa: F401
from .timeutil import SchemaError as _SchemaError  # noqa: F401
from .validator import validate  # noqa: F401

__all__ = [
    "SCHEMA_VERSION",
    "TOOL_VERSION",
    "Event",
    "Issue",
    "Plan",
    "PlanBlock",
    "ScheduleRequest",
    "SchemaError",
    "Task",
    "UnscheduledTask",
    "schedule",
    "validate",
]

__version__ = "1.0.0"
