"""Authenticated, read-only API routes for records and device status."""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
import logging
import math
from pathlib import Path
import sqlite3
import time
from typing import Protocol, TypeVar
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import ValidationError

from .auth import AuthenticatedUser, get_current_user, require_role
from .db import DEFAULT_APP_DB_PATH
from .schemas import (
    DailySummaryResponse,
    DeviceStatusResponse,
    DeviceStatusSnapshot,
    DispensePageResponse,
    DispenseResponse,
)
from .statistics import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    DispenseRecord,
    get_admin_dispenses,
    get_daily_summary,
    get_user_dispenses,
)


DEFAULT_STATUS_MAX_AGE_SECONDS = 5.0
_TAIPEI = ZoneInfo("Asia/Taipei")
_ALLOWED_DEVICE_STATES = frozenset(
    {"safe_off", "idle", "arming", "dispensing", "cooldown", "fault"}
)
_LOGGER = logging.getLogger(__name__)
_AUTHENTICATED_RESPONSES = {
    401: {"description": "需要有效登入工作階段"},
    503: {"description": "資料服務暫時無法使用"},
}
_ADMIN_RESPONSES = {
    **_AUTHENTICATED_RESPONSES,
    403: {"description": "需要管理員權限"},
}
_Result = TypeVar("_Result")


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


class StatusReader(Protocol):
    """Read a current-boot control snapshot, or return None if unavailable."""

    def read(self) -> DeviceStatusSnapshot | Mapping[str, object] | None:
        ...


@contextmanager
def _readonly_connection(database_path: Path) -> Iterator[sqlite3.Connection]:
    connection: sqlite3.Connection | None = None
    try:
        database_uri = f"{database_path.resolve().as_uri()}?mode=ro"
        connection = sqlite3.connect(database_uri, uri=True, timeout=1.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        yield connection
    finally:
        if connection is not None:
            connection.close()


def _read_query(
    database_path: Path,
    query: Callable[[sqlite3.Connection], _Result],
) -> _Result:
    try:
        with _readonly_connection(database_path) as connection:
            return query(connection)
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail="取水資料暫時無法使用") from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _taipei_today() -> str:
    return datetime.now(_TAIPEI).date().isoformat()


def _dispense_response(record: DispenseRecord) -> DispenseResponse:
    return DispenseResponse(
        session_id=record.session_id,
        user_id=record.user_id,
        started_at_utc=record.started_at_utc,
        ended_at_utc=record.ended_at_utc,
        status=record.status,
        pulses=record.pulses,
        volume_ml=record.volume_ml,
        stop_reason=record.stop_reason,
    )


def _page_response(
    records: list[DispenseRecord],
    *,
    limit: int,
    offset: int,
) -> DispensePageResponse:
    return DispensePageResponse(
        items=[_dispense_response(record) for record in records],
        limit=limit,
        offset=offset,
    )


def _offline_status(
    reason: str,
    *,
    updated_at_utc: str | None = None,
) -> DeviceStatusResponse:
    return DeviceStatusResponse(
        is_online=False,
        state="offline",
        updated_at_utc=updated_at_utc,
        pump_commanded_on=False,
        fault_code=reason,
        current_volume_ml=None,
        active_user_id=None,
    )


def _device_status(
    reader: StatusReader | None,
    user: AuthenticatedUser,
    *,
    monotonic_clock: Callable[[], float],
    max_age_seconds: float,
) -> DeviceStatusResponse:
    if reader is None:
        return _offline_status("status_unavailable")

    try:
        raw_snapshot = reader.read()
    except Exception:
        _LOGGER.warning("Device status reader is unavailable")
        return _offline_status("status_unavailable")

    if raw_snapshot is None:
        return _offline_status("status_unavailable")

    try:
        if isinstance(raw_snapshot, DeviceStatusSnapshot):
            snapshot = raw_snapshot
        elif isinstance(raw_snapshot, Mapping):
            snapshot = DeviceStatusSnapshot(**raw_snapshot)
        else:
            return _offline_status("status_invalid")

        if snapshot.state not in _ALLOWED_DEVICE_STATES:
            return _offline_status("status_invalid", updated_at_utc=snapshot.updated_at_utc)
        if snapshot.pump_commanded_on != (snapshot.state == "dispensing"):
            return _offline_status("status_invalid", updated_at_utc=snapshot.updated_at_utc)

        now = monotonic_clock()
        if not math.isfinite(now):
            return _offline_status("status_invalid", updated_at_utc=snapshot.updated_at_utc)
        age_seconds = now - snapshot.updated_monotonic
    except (TypeError, ValueError, ValidationError, OverflowError):
        return _offline_status("status_invalid")

    if age_seconds < 0:
        return _offline_status("status_clock_skew", updated_at_utc=snapshot.updated_at_utc)
    if age_seconds > max_age_seconds:
        return _offline_status("status_stale", updated_at_utc=snapshot.updated_at_utc)

    visible_active_user_id = snapshot.active_user_id
    if user.role != "admin" and visible_active_user_id != user.id:
        visible_active_user_id = None

    return DeviceStatusResponse(
        is_online=True,
        state=snapshot.state,
        updated_at_utc=snapshot.updated_at_utc,
        pump_commanded_on=snapshot.pump_commanded_on,
        fault_code=snapshot.fault_code,
        current_volume_ml=snapshot.current_volume_ml,
        active_user_id=visible_active_user_id,
    )


def create_api_router(
    database_path: str | Path = DEFAULT_APP_DB_PATH,
    *,
    status_reader: StatusReader | None = None,
    status_max_age_seconds: float = DEFAULT_STATUS_MAX_AGE_SECONDS,
    monotonic_clock: Callable[[], float] | None = None,
) -> APIRouter:
    """Build authenticated routes over read-only DB access and an injected status reader."""
    if (
        isinstance(status_max_age_seconds, bool)
        or not isinstance(status_max_age_seconds, (int, float))
        or not math.isfinite(status_max_age_seconds)
        or status_max_age_seconds <= 0
    ):
        raise ValueError("status_max_age_seconds 必須是大於零的有限秒數")

    app_database = Path(database_path).expanduser()
    status_clock = time.monotonic if monotonic_clock is None else monotonic_clock
    router = APIRouter(prefix="/api", dependencies=[Depends(_set_no_store)])

    @router.get(
        "/device/status",
        response_model=DeviceStatusResponse,
        responses=_AUTHENTICATED_RESPONSES,
    )
    def device_status(
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> DeviceStatusResponse:
        return _device_status(
            status_reader,
            user,
            monotonic_clock=status_clock,
            max_age_seconds=float(status_max_age_seconds),
        )

    @router.get(
        "/me/summary",
        response_model=DailySummaryResponse,
        responses=_AUTHENTICATED_RESPONSES,
    )
    def user_summary(
        day: str | None = Query(default=None, min_length=10, max_length=10),
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> DailySummaryResponse:
        query_day = day or _taipei_today()
        summary = _read_query(
            app_database,
            lambda connection: get_daily_summary(connection, user.id, query_day),
        )
        return DailySummaryResponse(
            day=summary.day,
            count=summary.count,
            volume_ml=summary.volume_ml,
        )

    @router.get(
        "/me/dispenses",
        response_model=DispensePageResponse,
        responses=_AUTHENTICATED_RESPONSES,
    )
    def user_dispenses(
        start: str = Query(..., min_length=10, max_length=10),
        end: str = Query(..., min_length=10, max_length=10),
        limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
        offset: int = Query(0, ge=0),
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> DispensePageResponse:
        records = _read_query(
            app_database,
            lambda connection: get_user_dispenses(
                connection,
                user.id,
                start,
                end,
                limit=limit,
                offset=offset,
            ),
        )
        return _page_response(records, limit=limit, offset=offset)

    @router.get(
        "/admin/dispenses",
        response_model=DispensePageResponse,
        responses=_ADMIN_RESPONSES,
    )
    def admin_dispenses(
        start: str = Query(..., min_length=10, max_length=10),
        end: str = Query(..., min_length=10, max_length=10),
        user_id: int | None = Query(default=None, ge=1),
        limit: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
        offset: int = Query(0, ge=0),
        _admin: AuthenticatedUser = Depends(require_role("admin")),
    ) -> DispensePageResponse:
        records = _read_query(
            app_database,
            lambda connection: get_admin_dispenses(
                connection,
                start,
                end,
                user_id=user_id,
                limit=limit,
                offset=offset,
            ),
        )
        return _page_response(records, limit=limit, offset=offset)

    return router
