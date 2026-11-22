"""Transactional persistence for idempotent dispense-session lifecycles."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import math
import sqlite3
from typing import Iterator
import uuid

from .models import SessionStatus, StopReason, parse_utc_timestamp


class SessionRepositoryError(RuntimeError):
    """Base class for dispense-session repository conflicts."""


class SessionConflictError(SessionRepositoryError):
    """Raised when a session ID is reused with different request data."""


class UserNotEligibleError(SessionRepositoryError):
    """Raised when the requested user does not exist or is inactive."""


class SessionNotFoundError(LookupError):
    """Raised when a completion is requested for an unknown session ID."""


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    user_id: int
    started_at_utc: str
    ended_at_utc: str | None
    status: SessionStatus
    pulses: int
    volume_ml: float | None
    stop_reason: StopReason | None


_FAULT_STOP_REASONS = frozenset(
    {
        StopReason.SENSOR_FAULT,
        StopReason.FLOW_SENSOR_FAULT,
        StopReason.NO_FLOW,
        StopReason.FLOW_LIMIT,
        StopReason.TIMEOUT,
        StopReason.EMERGENCY_STOP,
        StopReason.DATABASE_ERROR,
    }
)


class SessionRepository:
    """Write dispense sessions using short, serialized SQLite transactions.

    ``begin_session`` returns ``True`` only when it inserts a new running
    session. An identical retry returns ``False`` so a caller can avoid
    treating a replay as a new authorization to start the pump.

    The caller owns the SQLite connection and must not leave another
    transaction open while calling this repository.
    """

    def __init__(
        self,
        connection: sqlite3.Connection,
        *,
        busy_timeout_ms: int = 250,
    ) -> None:
        if not isinstance(connection, sqlite3.Connection):
            raise TypeError("connection 必須是 sqlite3.Connection")
        if (
            isinstance(busy_timeout_ms, bool)
            or not isinstance(busy_timeout_ms, int)
            or busy_timeout_ms < 0
            or busy_timeout_ms > 10_000
        ):
            raise ValueError("busy_timeout_ms 必須是 0 到 10000 的整數")

        self._connection = connection
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")

    @contextmanager
    def _write_transaction(self) -> Iterator[None]:
        if self._connection.in_transaction:
            raise RuntimeError("SessionRepository 呼叫前不得有未結束的 SQLite 交易")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._connection.commit()
        except BaseException:
            if self._connection.in_transaction:
                self._connection.rollback()
            raise

    @staticmethod
    def _validate_session_id(session_id: str) -> str:
        if not isinstance(session_id, str):
            raise TypeError("session_id 必須是 UUID 文字")
        try:
            parsed = uuid.UUID(session_id)
        except (ValueError, AttributeError) as exc:
            raise ValueError("session_id 必須是標準小寫 UUID") from exc
        if str(parsed) != session_id:
            raise ValueError("session_id 必須是標準小寫 UUID")
        return session_id

    @staticmethod
    def _validate_user_id(user_id: int) -> int:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValueError("user_id 必須是正整數")
        return user_id

    @staticmethod
    def _validate_pulses(pulses: int) -> int:
        if isinstance(pulses, bool) or not isinstance(pulses, int) or pulses < 0:
            raise ValueError("pulses 必須是非負整數")
        return pulses

    @staticmethod
    def _validate_volume(volume_ml: float | None) -> float | None:
        if volume_ml is None:
            return None
        if isinstance(volume_ml, bool) or not isinstance(volume_ml, (int, float)):
            raise TypeError("volume_ml 必須是非負有限數值或 None")
        normalized = float(volume_ml)
        if not math.isfinite(normalized) or normalized < 0:
            raise ValueError("volume_ml 必須是非負有限數值或 None")
        return normalized

    @staticmethod
    def _normalize_stop_reason(stop_reason: StopReason | str) -> StopReason:
        if isinstance(stop_reason, StopReason):
            return stop_reason
        try:
            return StopReason(stop_reason)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"未知的停泵原因：{stop_reason!r}") from exc

    @staticmethod
    def _record(row: sqlite3.Row) -> SessionRecord:
        return SessionRecord(
            session_id=row["session_id"],
            user_id=row["user_id"],
            started_at_utc=row["started_at_utc"],
            ended_at_utc=row["ended_at_utc"],
            status=SessionStatus(row["status"]),
            pulses=row["pulses"],
            volume_ml=row["volume_ml"],
            stop_reason=(
                StopReason(row["stop_reason"]) if row["stop_reason"] is not None else None
            ),
        )

    def begin_session(
        self,
        session_id: str,
        user_id: int,
        started_at_utc: str,
    ) -> bool:
        """Insert a running session, returning whether this call created it."""
        session_id = self._validate_session_id(session_id)
        user_id = self._validate_user_id(user_id)
        parse_utc_timestamp(started_at_utc)

        with self._write_transaction():
            existing = self._connection.execute(
                "SELECT user_id, started_at_utc FROM dispense_sessions "
                "WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if existing is not None:
                if (
                    existing["user_id"] != user_id
                    or existing["started_at_utc"] != started_at_utc
                ):
                    raise SessionConflictError(
                        f"session_id={session_id} 已存在，但使用者或開始時間不同。"
                    )
                return False

            # An exact retry only confirms an earlier committed request; it
            # never authorizes a new pump start. Check eligibility only when
            # this call would insert a new running session.
            user = self._connection.execute(
                "SELECT active FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if user is None or user["active"] != 1:
                raise UserNotEligibleError(
                    f"user_id={user_id} 不存在或已停用，不能開始出水。"
                )

            self._connection.execute(
                "INSERT INTO dispense_sessions "
                "(session_id, user_id, started_at_utc, status) "
                "VALUES (?, ?, ?, 'running')",
                (session_id, user_id, started_at_utc),
            )
            return True

    def get_session(self, session_id: str) -> SessionRecord | None:
        """Read one session to confirm the outcome of an uncertain write."""
        session_id = self._validate_session_id(session_id)
        row = self._connection.execute(
            "SELECT * FROM dispense_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        return None if row is None else self._record(row)

    def finish_session(
        self,
        session_id: str,
        ended_at_utc: str,
        pulses: int,
        volume_ml: float | None,
        stop_reason: StopReason | str,
    ) -> SessionRecord:
        """Finish one running session, allowing only exact terminal retries."""
        session_id = self._validate_session_id(session_id)
        ended_at = parse_utc_timestamp(ended_at_utc)
        pulses = self._validate_pulses(pulses)
        volume_ml = self._validate_volume(volume_ml)
        reason = self._normalize_stop_reason(stop_reason)
        status = (
            SessionStatus.COMPLETED
            if reason is StopReason.LEVEL_REACHED
            else SessionStatus.FAILED
            if reason is StopReason.DATABASE_ERROR
            else SessionStatus.INTERRUPTED
        )

        with self._write_transaction():
            existing = self._connection.execute(
                "SELECT * FROM dispense_sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if existing is None:
                raise SessionNotFoundError(f"找不到 session_id={session_id}")

            started_at = parse_utc_timestamp(existing["started_at_utc"])
            if ended_at < started_at:
                raise ValueError("ended_at_utc 不得早於 started_at_utc")

            if existing["status"] != SessionStatus.RUNNING.value:
                exact_retry = (
                    existing["ended_at_utc"] == ended_at_utc
                    and existing["pulses"] == pulses
                    and existing["volume_ml"] == volume_ml
                    and existing["stop_reason"] == reason.value
                    and existing["status"] == status.value
                )
                if not exact_retry:
                    raise SessionConflictError(
                        f"session_id={session_id} 已結算，但重送內容不同。"
                    )
                return self._record(existing)

            cursor = self._connection.execute(
                "UPDATE dispense_sessions SET ended_at_utc=?, status=?, pulses=?, "
                "volume_ml=?, stop_reason=? WHERE session_id=? AND status='running'",
                (ended_at_utc, status.value, pulses, volume_ml, reason.value, session_id),
            )
            if cursor.rowcount != 1:
                raise SessionConflictError(
                    f"session_id={session_id} 在結算期間狀態已改變。"
                )

            if reason in _FAULT_STOP_REASONS:
                self._connection.execute(
                    "INSERT INTO fault_events "
                    "(occurred_at_utc, fault_code, session_id, summary) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        ended_at_utc,
                        reason.value,
                        session_id,
                        f"Dispense stopped because {reason.value}.",
                    ),
                )

            completed = self._connection.execute(
                "SELECT * FROM dispense_sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            return self._record(completed)

    def recover_incomplete_sessions(self, recovered_at_utc: str) -> int:
        """Interrupt sessions left running by a previous process instance."""
        recovered_at = parse_utc_timestamp(recovered_at_utc)

        with self._write_transaction():
            running_rows = self._connection.execute(
                "SELECT session_id, started_at_utc FROM dispense_sessions "
                "WHERE status = 'running' ORDER BY started_at_utc, session_id"
            ).fetchall()

            for row in running_rows:
                if recovered_at < parse_utc_timestamp(row["started_at_utc"]):
                    raise ValueError(
                        "recovered_at_utc 不得早於未完成 session 的開始時間"
                    )

            for row in running_rows:
                session_id = row["session_id"]
                cursor = self._connection.execute(
                    "UPDATE dispense_sessions SET ended_at_utc=?, status='interrupted', "
                    "volume_ml=NULL, stop_reason='restart' "
                    "WHERE session_id=? AND status='running'",
                    (recovered_at_utc, session_id),
                )
                if cursor.rowcount != 1:
                    raise SessionConflictError(
                        f"session_id={session_id} 在重啟恢復期間狀態已改變。"
                    )
                self._connection.execute(
                    "INSERT INTO fault_events "
                    "(occurred_at_utc, fault_code, session_id, summary) "
                    "VALUES (?, 'restart', ?, ?)",
                    (
                        recovered_at_utc,
                        session_id,
                        "A session was still running when the service restarted.",
                    ),
                )

            return len(running_rows)
