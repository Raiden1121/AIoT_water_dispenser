"""Read-only daily, dispense-history, and administrator fault queries."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import sqlite3
from zoneinfo import ZoneInfo

from .models import (
    FaultResolutionStatus,
    SessionStatus,
    StopReason,
    format_utc_timestamp,
)


MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 50
MAX_HISTORY_DAYS = 366
_SQLITE_INTEGER_MAX = (1 << 63) - 1
_TAIPEI = ZoneInfo("Asia/Taipei")


@dataclass(frozen=True)
class DailySummary:
    day: str
    count: int
    volume_ml: float


@dataclass(frozen=True)
class DispenseRecord:
    session_id: str
    user_id: int
    started_at_utc: str
    ended_at_utc: str
    status: SessionStatus
    pulses: int
    volume_ml: float | None
    stop_reason: StopReason | None


@dataclass(frozen=True)
class FaultEventRecord:
    id: int
    occurred_at_utc: str
    fault_code: str
    session_id: str | None
    summary: str
    resolution_status: FaultResolutionStatus
    resolved_at_utc: str | None


def _validate_connection(connection: sqlite3.Connection) -> None:
    if not isinstance(connection, sqlite3.Connection):
        raise TypeError("connection 必須是 sqlite3.Connection")


def _validate_user_id(user_id: int) -> int:
    if (
        isinstance(user_id, bool)
        or not isinstance(user_id, int)
        or user_id <= 0
        or user_id > _SQLITE_INTEGER_MAX
    ):
        raise ValueError("user_id 必須是 SQLite 可表示的正整數")
    return user_id


def _parse_day(value: str, name: str) -> date:
    if not isinstance(value, str):
        raise TypeError(f"{name} 必須是 YYYY-MM-DD 日期文字")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} 必須是有效的 YYYY-MM-DD 日期") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{name} 必須符合 YYYY-MM-DD 格式")
    return parsed


def _utc_bounds(start_day: str, end_day: str) -> tuple[str, str]:
    start = _parse_day(start_day, "start_day")
    end = _parse_day(end_day, "end_day")
    if end < start:
        raise ValueError("end_day 不得早於 start_day")
    if (end - start).days + 1 > MAX_HISTORY_DAYS:
        raise ValueError(f"日期範圍不得超過 {MAX_HISTORY_DAYS} 天")
    try:
        start_local = datetime.combine(start, time.min, tzinfo=_TAIPEI)
        end_local = datetime.combine(end + timedelta(days=1), time.min, tzinfo=_TAIPEI)
        start_utc = format_utc_timestamp(start_local)
        end_utc = format_utc_timestamp(end_local)
    except OverflowError as exc:
        raise ValueError("日期範圍超出支援的 UTC 日期範圍") from exc
    return start_utc, end_utc


def _validate_pagination(limit: int, offset: int) -> tuple[int, int]:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit 必須是整數")
    if limit < 1 or limit > MAX_PAGE_SIZE:
        raise ValueError(f"limit 必須介於 1 到 {MAX_PAGE_SIZE}")
    if isinstance(offset, bool) or not isinstance(offset, int):
        raise ValueError("offset 必須是非負整數")
    if offset < 0 or offset > _SQLITE_INTEGER_MAX:
        raise ValueError("offset 必須是 SQLite 可表示的非負整數")
    return limit, offset


def _session_record(row: sqlite3.Row) -> DispenseRecord:
    return DispenseRecord(
        session_id=row["session_id"],
        user_id=row["user_id"],
        started_at_utc=row["started_at_utc"],
        ended_at_utc=row["ended_at_utc"],
        status=SessionStatus(row["status"]),
        pulses=row["pulses"],
        volume_ml=row["volume_ml"],
        stop_reason=(StopReason(row["stop_reason"]) if row["stop_reason"] else None),
    )


def get_daily_summary(
    connection: sqlite3.Connection,
    user_id: int,
    day: str,
) -> DailySummary:
    """Return one user's positive completed volume for a Taiwan calendar day."""
    _validate_connection(connection)
    user_id = _validate_user_id(user_id)
    start_utc, end_utc = _utc_bounds(day, day)
    row = connection.execute(
        """
        SELECT COUNT(*) AS event_count, COALESCE(SUM(volume_ml), 0.0) AS volume_ml
        FROM dispense_sessions
        WHERE user_id = ?
          AND status = 'completed'
          AND volume_ml > 0
          AND ended_at_utc >= ?
          AND ended_at_utc < ?
        """,
        (user_id, start_utc, end_utc),
    ).fetchone()
    return DailySummary(
        day=day,
        count=row["event_count"],
        volume_ml=float(row["volume_ml"]),
    )


def get_user_dispenses(
    connection: sqlite3.Connection,
    user_id: int,
    start_day: str,
    end_day: str,
    *,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> list[DispenseRecord]:
    """List one user's ended sessions for an inclusive Taiwan date range."""
    _validate_connection(connection)
    user_id = _validate_user_id(user_id)
    start_utc, end_utc = _utc_bounds(start_day, end_day)
    limit, offset = _validate_pagination(limit, offset)
    rows = connection.execute(
        """
        SELECT session_id, user_id, started_at_utc, ended_at_utc, status,
               pulses, volume_ml, stop_reason
        FROM dispense_sessions
        WHERE user_id = ?
          AND ended_at_utc IS NOT NULL
          AND ended_at_utc >= ?
          AND ended_at_utc < ?
        ORDER BY ended_at_utc DESC, session_id DESC
        LIMIT ? OFFSET ?
        """,
        (user_id, start_utc, end_utc, limit, offset),
    ).fetchall()
    return [_session_record(row) for row in rows]


def get_admin_dispenses(
    connection: sqlite3.Connection,
    start_day: str,
    end_day: str,
    *,
    user_id: int | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> list[DispenseRecord]:
    """List ended sessions for an administrator, optionally filtered by user.

    The caller must enforce administrator authorization before calling this
    data-layer query.
    """
    _validate_connection(connection)
    if user_id is not None:
        user_id = _validate_user_id(user_id)
    start_utc, end_utc = _utc_bounds(start_day, end_day)
    limit, offset = _validate_pagination(limit, offset)

    query = """
        SELECT session_id, user_id, started_at_utc, ended_at_utc, status,
               pulses, volume_ml, stop_reason
        FROM dispense_sessions
        WHERE ended_at_utc IS NOT NULL
          AND ended_at_utc >= ?
          AND ended_at_utc < ?
    """
    parameters: list[object] = [start_utc, end_utc]
    if user_id is not None:
        query += " AND user_id = ?"
        parameters.append(user_id)
    query += " ORDER BY ended_at_utc DESC, session_id DESC LIMIT ? OFFSET ?"
    parameters.extend((limit, offset))

    rows = connection.execute(query, parameters).fetchall()
    return [_session_record(row) for row in rows]


def get_admin_fault_events(
    connection: sqlite3.Connection,
    start_day: str,
    end_day: str,
    *,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> list[FaultEventRecord]:
    """List fault events for an administrator without adding them to totals.

    The caller must enforce administrator authorization before calling this
    data-layer query.
    """
    _validate_connection(connection)
    start_utc, end_utc = _utc_bounds(start_day, end_day)
    limit, offset = _validate_pagination(limit, offset)
    rows = connection.execute(
        """
        SELECT id, occurred_at_utc, fault_code, session_id, summary,
               resolution_status, resolved_at_utc
        FROM fault_events
        WHERE occurred_at_utc >= ?
          AND occurred_at_utc < ?
        ORDER BY occurred_at_utc DESC, id DESC
        LIMIT ? OFFSET ?
        """,
        (start_utc, end_utc, limit, offset),
    ).fetchall()
    return [
        FaultEventRecord(
            id=row["id"],
            occurred_at_utc=row["occurred_at_utc"],
            fault_code=row["fault_code"],
            session_id=row["session_id"],
            summary=row["summary"],
            resolution_status=FaultResolutionStatus(row["resolution_status"]),
            resolved_at_utc=row["resolved_at_utc"],
        )
        for row in rows
    ]
