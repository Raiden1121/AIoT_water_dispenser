"""Application data types and UTC timestamp conversion helpers."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import Enum
import re


class SessionStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"
    FAILED = "failed"


class StopReason(str, Enum):
    LEVEL_REACHED = "level_reached"
    CUP_REMOVED = "cup_removed"
    SENSOR_FAULT = "sensor_fault"
    FLOW_SENSOR_FAULT = "flow_sensor_fault"
    NO_FLOW = "no_flow"
    FLOW_LIMIT = "flow_limit"
    TIMEOUT = "timeout"
    EMERGENCY_STOP = "emergency_stop"
    SHUTDOWN = "shutdown"
    RESTART = "restart"
    DATABASE_ERROR = "database_error"


class FaultResolutionStatus(str, Enum):
    OPEN = "open"
    RESOLVED = "resolved"


_UTC = timezone.utc
_CANONICAL_UTC_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z"
)


def parse_utc_timestamp(value: str) -> datetime:
    """Parse canonical ``YYYY-MM-DDTHH:MM:SS.ffffffZ`` text into UTC."""
    if not isinstance(value, str):
        raise TypeError("UTC 時間戳必須是文字")
    if _CANONICAL_UTC_TIMESTAMP.fullmatch(value) is None:
        raise ValueError("UTC 時間戳必須符合固定格式 YYYY-MM-DDTHH:MM:SS.ffffffZ")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError(f"UTC 時間戳格式無效：{value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValueError("UTC 時間戳必須是 UTC")
    return parsed.astimezone(_UTC)


def format_utc_timestamp(value: datetime) -> str:
    """Normalize an aware datetime to ISO 8601 UTC text ending in ``Z``."""
    if not isinstance(value, datetime):
        raise TypeError("時間戳必須是 datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("時間戳必須包含時區")

    normalized = value.astimezone(_UTC)
    return normalized.isoformat(timespec="microseconds").replace("+00:00", "Z")
