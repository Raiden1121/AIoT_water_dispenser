"""Coordinate the pure controller, bounded queues, and session persistence.

This is the only software component in Phase 3 that sends pump commands. The
control tick never runs camera inference, queries identity SQLite, or calls the
LCD renderer. Database begin writes happen while the pump is off; terminal
writes happen only after the pump-off command has succeeded.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
import queue
import time
from typing import Callable, Protocol
import uuid

from raspberry_pi.api.models import (
    SessionStatus,
    StopReason,
    format_utc_timestamp,
    parse_utc_timestamp,
)
from raspberry_pi.api.repository import (
    SessionConflictError,
    SessionRecord,
    UserNotEligibleError,
)
from raspberry_pi.recognition.provider import IdentityDecision

from .config import ControlConfig
from .models import (
    ControlDecision,
    ControlInput,
    ControlState,
    DisplayState,
    SensorSnapshot,
)
from .ports import HardwarePort
from .state_machine import Controller


class SessionStore(Protocol):
    """Small persistence contract implemented by ``SessionRepository``."""

    def begin_session(
        self, session_id: str, user_id: int, started_at_utc: str
    ) -> bool: ...

    def get_session(self, session_id: str) -> SessionRecord | None: ...

    def finish_session(
        self,
        session_id: str,
        ended_at_utc: str,
        pulses: int,
        volume_ml: float | None,
        stop_reason: StopReason | str,
    ) -> SessionRecord: ...


@dataclass(frozen=True, slots=True)
class ControlServiceResult:
    """Observable result of one control tick."""

    decision: ControlDecision
    session_id: str | None
    persisted_record: SessionRecord | None
    service_fault: str | None
    pending_finalize: bool


@dataclass(slots=True)
class _ActiveSession:
    session_id: str
    user_id: int
    started_at_utc: str
    ready_after_monotonic: float | None = None
    start_pulses: int | None = None
    last_valid_pulses: int | None = None


@dataclass(frozen=True, slots=True)
class _FinishRequest:
    session_id: str
    ended_at_utc: str
    pulses: int
    volume_ml: float | None
    stop_reason: StopReason


@dataclass(frozen=True, slots=True)
class _BeginRequest:
    session_id: str
    user_id: int
    started_at_utc: str


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _new_session_id() -> str:
    return str(uuid.uuid4())


class ControlService:
    """Run bounded control ticks and serialize session transitions.

    Sensor acquisition and identity recognition run outside ``tick`` and
    publish into bounded queues. A sensor adapter may block while sampling,
    but that cannot hold up a control tick or an emergency stop. LCD updates
    are placed in a one-item queue; a separate renderer owns
    ``HardwarePort.render``.
    """

    def __init__(
        self,
        *,
        controller: Controller,
        hardware: HardwarePort,
        sessions: SessionStore,
        monotonic: Callable[[], float] = time.monotonic,
        utc_now: Callable[[], datetime] = _utc_now,
        session_id_factory: Callable[[], str] = _new_session_id,
    ) -> None:
        if not callable(monotonic) or not callable(utc_now) or not callable(session_id_factory):
            raise TypeError("clock 與 session_id_factory 必須是 callable")
        if not isinstance(controller.config, ControlConfig):
            raise TypeError("controller.config 必須是 ControlConfig")

        self.controller = controller
        self.hardware = hardware
        self.sessions = sessions
        self._monotonic = monotonic
        self._utc_now = utc_now
        self._session_id_factory = session_id_factory

        self._identity_inbox: queue.Queue[IdentityDecision] = queue.Queue(maxsize=1)
        self._sensor_inbox: queue.Queue[SensorSnapshot] = queue.Queue(maxsize=1)
        self._display_outbox: queue.Queue[DisplayState] = queue.Queue(maxsize=1)
        self._latest_identity: IdentityDecision | None = None
        self._last_snapshot: SensorSnapshot | None = None
        self._session: _ActiveSession | None = None
        self._pending_begin: _BeginRequest | None = None
        self._pending_finish: _FinishRequest | None = None
        self._service_fault: str | None = None
        self._pump_commanded: bool | None = None

        if not self._command_pump(False):
            self._latch_fault("pump_command_error")

    @property
    def display_queue(self) -> queue.Queue[DisplayState]:
        """Bounded queue for an independent, non-safety-critical LCD worker."""
        return self._display_outbox

    def publish_identity(self, identity: IdentityDecision) -> bool:
        """Offer one identity result without waiting for the control loop.

        When full, discard the queued older result and try once more. ``False``
        means a concurrent producer won the race; no call blocks on the queue.
        """
        if not isinstance(identity, IdentityDecision):
            raise TypeError("identity 必須是 IdentityDecision")
        return self._offer_latest(self._identity_inbox, identity)

    def publish_sensor_snapshot(self, snapshot: SensorSnapshot) -> bool:
        """Offer a sampled snapshot without waiting for the control tick."""
        if not isinstance(snapshot, SensorSnapshot):
            raise TypeError("snapshot 必須是 SensorSnapshot")
        return self._offer_latest(self._sensor_inbox, snapshot)

    def sample_hardware(self) -> bool:
        """Read HardwarePort outside the control thread and publish its result.

        Call this from a dedicated sensor-acquisition worker. ``tick`` never
        calls ``read_snapshot``; if this worker blocks, the last sample ages
        out and the state machine stops a running session.
        """
        try:
            snapshot = self.hardware.read_snapshot()
        except Exception:
            snapshot = self._sensor_error_snapshot()
        if not isinstance(snapshot, SensorSnapshot):
            snapshot = self._sensor_error_snapshot()
        return self.publish_sensor_snapshot(snapshot)

    def get_display_update(self) -> DisplayState | None:
        """Return the latest display update without waiting."""
        try:
            return self._display_outbox.get_nowait()
        except queue.Empty:
            return None

    def reset_fault(self) -> bool:
        """Manually clear a service-level fault after persistence is recovered.

        A new controller starts in SAFE_OFF, so the next tick must pass its
        ordinary safety checks and confirm that the cup is removed.
        """
        if self._service_fault is None:
            return True
        if (
            self._session is not None
            or self._pending_begin is not None
            or self._pending_finish is not None
        ):
            return False
        if not self._command_pump(False):
            return False
        self.controller = Controller(self.controller.config)
        self._latest_identity = None
        self._service_fault = None
        return True

    def tick(
        self,
        *,
        safety_ready: bool = True,
        emergency_stop: bool = False,
        reset_requested: bool = False,
    ) -> ControlServiceResult:
        """Consume queued data, decide, apply pump intent, then persist.

        Emergency stop is handled before reading clocks, queues, sensors, or
        persistence, so a slow sensor acquisition cannot delay pump-off.
        """
        if emergency_stop is True:
            return self._handle_emergency_stop()
        if self._service_fault is not None:
            return self._tick_latched_fault()

        try:
            now = self._read_monotonic()
        except Exception:
            self._latch_fault("clock_error")
            self._command_pump(False)
            return self._fault_result(snapshot=self._last_snapshot)

        snapshot = self._take_latest_snapshot(now)

        identity = self._take_latest_identity(now)
        session_ready = self._session is not None
        fresh_after_session_begin = self._fresh_after_session_begin(snapshot)
        control_input = ControlInput(
            identity=identity,
            sensors=snapshot,
            now_monotonic=now,
            safety_ready=safety_ready,
            session_ready=session_ready,
            emergency_stop=emergency_stop,
            reset_requested=reset_requested,
            fresh_after_session_begin=fresh_after_session_begin,
        )

        try:
            decision = self.controller.step(control_input)
        except Exception:
            self._latch_fault("controller_error")
            if not self._command_pump(False):
                return self._fault_result(snapshot=snapshot)
            record = self._finalize_active(
                StopReason.SENSOR_FAULT,
                snapshot=snapshot,
                now=now,
                volume_known=False,
            )
            return self._fault_result(snapshot=snapshot, persisted_record=record)

        if not self._valid_decision(decision):
            self._latch_fault("invalid_controller_output")
            if not self._command_pump(False):
                return self._fault_result(snapshot=snapshot)
            record = self._finalize_active(
                StopReason.SENSOR_FAULT,
                snapshot=snapshot,
                now=now,
                volume_known=False,
            )
            return self._fault_result(snapshot=snapshot, persisted_record=record)

        self._track_session_flow(snapshot, now, decision)

        if decision.pump_on and (
            self._session is None
            or self.controller.active_user_id != self._session.user_id
        ):
            self._latch_fault("pump_without_session")
            self._command_pump(False)
            record = self._finalize_active(
                StopReason.SENSOR_FAULT,
                snapshot=snapshot,
                now=now,
                volume_known=False,
            )
            return self._fault_result(snapshot=snapshot, persisted_record=record)

        if not self._command_pump(decision.pump_on):
            self._latch_fault("pump_command_error")
            self._command_pump(False)
            record = self._finalize_active(
                StopReason.SENSOR_FAULT,
                snapshot=snapshot,
                now=now,
                volume_known=False,
            )
            return self._fault_result(snapshot=snapshot, persisted_record=record)

        if decision.pump_on and self._session is not None:
            if self._session.start_pulses is None:
                self._session.start_pulses = snapshot.flow_pulses_total
                self._session.last_valid_pulses = snapshot.flow_pulses_total

        result_session_id = self._session.session_id if self._session else None
        if decision.begin_user_id is not None:
            if self._session is not None or self._pending_finish is not None:
                self._latch_fault("session_already_active")
                self._command_pump(False)
                return self._fault_result(snapshot=snapshot)
            result_session_id = self._begin_session(decision.begin_user_id, now=now)
            if self._service_fault is not None:
                return self._fault_result(
                    snapshot=snapshot, session_id=result_session_id
                )

        persisted_record = None
        if not decision.pump_on and self._session is not None and (
            decision.stop_reason is not None
            or decision.state in {ControlState.FAULT, ControlState.COOLDOWN}
        ):
            reason = self._coerce_stop_reason(decision.stop_reason)
            persisted_record = self._finalize_active(
                reason,
                snapshot=snapshot,
                now=now,
                volume_known=self._snapshot_flow_is_trustworthy(snapshot, now),
            )
            result_session_id = (
                persisted_record.session_id
                if persisted_record is not None
                else (self._pending_finish.session_id if self._pending_finish else result_session_id)
            )
            if self._service_fault is not None:
                return self._fault_result(
                    snapshot=snapshot,
                    session_id=result_session_id,
                    persisted_record=persisted_record,
                )

        if decision.watchdog_healthy and self._service_fault is None:
            try:
                self.hardware.pulse_watchdog()
            except Exception:
                self._latch_fault("watchdog_error")
                self._command_pump(False)
                if self._session is not None:
                    persisted_record = self._finalize_active(
                        StopReason.SENSOR_FAULT,
                        snapshot=snapshot,
                        now=now,
                        volume_known=False,
                    )
            if self._service_fault is not None:
                return self._fault_result(
                    snapshot=snapshot,
                    session_id=result_session_id,
                    persisted_record=persisted_record,
                )

        self._publish_display(snapshot, decision, persisted_record)
        return ControlServiceResult(
            decision=decision,
            session_id=result_session_id,
            persisted_record=persisted_record,
            service_fault=None,
            pending_finalize=self._pending_finish is not None,
        )

    def _begin_session(self, user_id: int, *, now: float) -> str | None:
        session_id: str | None = None
        try:
            session_id = self._session_id_factory()
            started_at_utc = format_utc_timestamp(self._utc_now())
            request = _BeginRequest(session_id, user_id, started_at_utc)
            self._pending_begin = request
            created = self.sessions.begin_session(
                session_id, user_id, started_at_utc
            )
        except UserNotEligibleError:
            # Repository validation is a known rollback. Do not retain a
            # begin request that can never be created or reconciled.
            self._pending_begin = None
            self._latch_fault("user_not_eligible")
            return session_id
        except SessionConflictError:
            # The UUID belongs to a different request; never adopt that row.
            self._pending_begin = None
            self._latch_fault("session_conflict")
            return session_id
        except Exception:
            self._latch_fault("database_begin_error")
            return session_id

        if created is not True:
            self._pending_begin = None
            self._latch_fault("session_replay")
            return session_id

        self._session = self._active_session_from_request(request)
        self._pending_begin = None
        try:
            ready_after = self._read_monotonic()
            if ready_after < now:
                raise ValueError("monotonic clock 在 session 建立後倒退")
        except Exception:
            # The database commit is known, so retain the row and fail closed.
            # The latched-fault path will finalize it without enabling the pump.
            self._latch_fault("clock_error")
            return session_id
        self._session.ready_after_monotonic = ready_after
        return session_id

    def _fresh_after_session_begin(self, snapshot: SensorSnapshot) -> bool:
        session = self._session
        if session is None:
            return True
        barrier = session.ready_after_monotonic
        sample_time = getattr(snapshot, "sampled_monotonic", None)
        if (
            barrier is None
            or isinstance(sample_time, bool)
            or not isinstance(sample_time, (int, float))
        ):
            return False
        try:
            return math.isfinite(sample_time) and sample_time > barrier
        except (TypeError, ValueError, OverflowError):
            return False

    def _active_session_from_request(self, request: _BeginRequest) -> _ActiveSession:
        return _ActiveSession(
            session_id=request.session_id,
            user_id=request.user_id,
            started_at_utc=request.started_at_utc,
        )

    def _finalize_active(
        self,
        stop_reason: StopReason,
        *,
        snapshot: SensorSnapshot,
        now: float,
        volume_known: bool,
    ) -> SessionRecord | None:
        if self._session is None:
            return None

        if self._pending_finish is None:
            pulses, volume_ml = self._session_measurement(
                stop_reason, snapshot, now, volume_known=volume_known
            )
            try:
                end_time = self._utc_now()
                started_time = parse_utc_timestamp(self._session.started_at_utc)
                if not isinstance(end_time, datetime) or end_time.tzinfo is None:
                    raise ValueError("utc_now 必須回傳含時區的 datetime")
                ended_at_utc = format_utc_timestamp(max(end_time, started_time))
            except Exception:
                # A bad wall clock must not keep a live pump enabled. Reusing
                # the valid start timestamp is the safest terminal fallback.
                ended_at_utc = self._session.started_at_utc
                self._latch_fault("clock_error")
            self._pending_finish = _FinishRequest(
                session_id=self._session.session_id,
                ended_at_utc=ended_at_utc,
                pulses=pulses,
                volume_ml=volume_ml,
                stop_reason=stop_reason,
            )

        if self._pump_commanded is not False:
            if not self._command_pump(False):
                self._latch_fault("pump_command_error")
                return None

        return self._attempt_finish()

    def _attempt_finish(self) -> SessionRecord | None:
        request = self._pending_finish
        if request is None or self._session is None:
            return None
        try:
            record = self.sessions.finish_session(
                request.session_id,
                request.ended_at_utc,
                request.pulses,
                request.volume_ml,
                request.stop_reason,
            )
        except Exception:
            self._latch_fault("database_finish_error")
            return None

        self._pending_finish = None
        self._session = None
        return record

    def _session_measurement(
        self,
        stop_reason: StopReason,
        snapshot: SensorSnapshot,
        now: float,
        *,
        volume_known: bool,
    ) -> tuple[int, float | None]:
        session = self._session
        assert session is not None
        if session.start_pulses is None:
            # The state machine cannot start the pump before session_ready;
            # therefore a pre-start cancellation has known zero output.
            return 0, 0.0

        if self._snapshot_flow_is_trustworthy(snapshot, now):
            current = snapshot.flow_pulses_total
            if (
                session.last_valid_pulses is None
                or current >= session.last_valid_pulses
            ):
                session.last_valid_pulses = current

        last = session.last_valid_pulses
        if last is None or last < session.start_pulses:
            return 0, None
        pulses = last - session.start_pulses
        if not volume_known or stop_reason in {
            StopReason.SENSOR_FAULT,
            StopReason.FLOW_SENSOR_FAULT,
        }:
            return pulses, None
        pulses_per_liter = self.controller.config.pulses_per_liter
        if pulses_per_liter is None or not math.isfinite(pulses_per_liter):
            return pulses, None
        volume_ml = pulses * 1000.0 / pulses_per_liter
        return pulses, volume_ml

    def _track_session_flow(
        self, snapshot: SensorSnapshot, now: float, decision: ControlDecision
    ) -> None:
        session = self._session
        if session is None or not self._snapshot_flow_is_trustworthy(snapshot, now):
            return
        current = snapshot.flow_pulses_total
        if decision.pump_on and session.start_pulses is None:
            session.start_pulses = current
            session.last_valid_pulses = current
            return
        if session.start_pulses is not None and (
            session.last_valid_pulses is None or current >= session.last_valid_pulses
        ):
            session.last_valid_pulses = current

    def _snapshot_flow_is_trustworthy(
        self, snapshot: SensorSnapshot, now: float
    ) -> bool:
        try:
            return (
                isinstance(snapshot, SensorSnapshot)
                and not snapshot.faults
                and isinstance(snapshot.flow_pulses_total, int)
                and not isinstance(snapshot.flow_pulses_total, bool)
                and snapshot.flow_pulses_total >= 0
                and isinstance(snapshot.sampled_monotonic, (int, float))
                and not isinstance(snapshot.sampled_monotonic, bool)
                and math.isfinite(snapshot.sampled_monotonic)
                and 0 <= now - snapshot.sampled_monotonic
                <= self.controller.config.sensor_max_age_s
            )
        except (TypeError, ValueError, OverflowError):
            return False

    def _read_monotonic(self) -> float:
        value = self._monotonic()
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError("monotonic clock 必須回傳非負有限數值")
        return float(value)

    def _take_latest_identity(self, now: float) -> IdentityDecision:
        # The producer replaces an older queued value when full, so one
        # non-blocking read is enough to consume the freshest available item.
        try:
            self._latest_identity = self._identity_inbox.get_nowait()
        except queue.Empty:
            pass
        if self._latest_identity is None:
            return IdentityDecision(None, "missing_observation", now, now)
        return self._latest_identity

    def _take_latest_snapshot(self, now: float) -> SensorSnapshot:
        try:
            snapshot = self._sensor_inbox.get_nowait()
        except queue.Empty:
            snapshot = self._last_snapshot
        if snapshot is None:
            snapshot = SensorSnapshot(
                None,
                None,
                0,
                now,
                frozenset({"sensor_snapshot_unavailable"}),
            )
        self._last_snapshot = snapshot
        return snapshot

    def _sensor_error_snapshot(self) -> SensorSnapshot:
        sampled = self._safe_monotonic()
        pulses = 0
        last_snapshot = self._last_snapshot
        if (
            last_snapshot is not None
            and isinstance(last_snapshot.flow_pulses_total, int)
            and not isinstance(last_snapshot.flow_pulses_total, bool)
            and last_snapshot.flow_pulses_total >= 0
        ):
            pulses = last_snapshot.flow_pulses_total
        return SensorSnapshot(None, None, pulses, sampled, frozenset({"sensor_read_error"}))

    def _handle_emergency_stop(self) -> ControlServiceResult:
        pump_off_confirmed = self._command_pump(False)
        self._latch_fault(
            "emergency_stop" if pump_off_confirmed else "pump_command_error"
        )
        now = self._safe_monotonic()
        snapshot = self._last_snapshot or SensorSnapshot(
            None, None, 0, now, frozenset({"emergency_stop"})
        )
        persisted_record = None
        if self._session is not None:
            persisted_record = self._finalize_active(
                StopReason.EMERGENCY_STOP,
                snapshot=snapshot,
                now=now,
                volume_known=False,
            )
        return self._fault_result(
            snapshot=snapshot,
            persisted_record=persisted_record,
        )

    def _reconcile_pending_begin(
        self, *, snapshot: SensorSnapshot, now: float
    ) -> SessionRecord | None:
        request = self._pending_begin
        if request is None:
            return None

        try:
            created = self.sessions.begin_session(
                request.session_id,
                request.user_id,
                request.started_at_utc,
            )
            if created is True:
                self._session = self._active_session_from_request(request)
                self._pending_begin = None
            elif created is False:
                existing = self.sessions.get_session(request.session_id)
                if (
                    existing is None
                    or existing.user_id != request.user_id
                    or existing.started_at_utc != request.started_at_utc
                    or existing.status is not SessionStatus.RUNNING
                ):
                    # Do not attach to a missing, changed, or already terminal
                    # row just because it uses the same UUID.
                    self._pending_begin = None
                    return None
                self._session = self._active_session_from_request(request)
                self._pending_begin = None
            else:
                raise TypeError("begin_session 必須回傳 bool")
        except (UserNotEligibleError, SessionConflictError):
            # A domain rejection proves this request did not create a row we
            # can safely adopt. Keep the already-latched service fault, but
            # release the pending request so an operator can reset it.
            self._pending_begin = None
            return None
        except Exception:
            self._latch_fault("database_begin_error")
            return None

        return self._finalize_active(
            StopReason.SENSOR_FAULT,
            snapshot=snapshot,
            now=now,
            volume_known=False,
        )

    def _publish_display(
        self,
        snapshot: SensorSnapshot,
        decision: ControlDecision,
        persisted_record: SessionRecord | None = None,
    ) -> None:
        volume_ml = (
            persisted_record.volume_ml if persisted_record is not None else None
        )
        if persisted_record is None and self._session is not None and self._session.start_pulses is not None:
            last = self._session.last_valid_pulses
            pulses_per_liter = self.controller.config.pulses_per_liter
            if last is not None and pulses_per_liter:
                volume_ml = max(0, last - self._session.start_pulses) * 1000 / pulses_per_liter
        state = DisplayState(
            state=decision.state,
            cup_present=snapshot.cup_present,
            level_cm=snapshot.level_cm,
            volume_ml=volume_ml,
            fault_code=decision.fault_code,
        )
        self._offer_latest(self._display_outbox, state)

    def _tick_latched_fault(self) -> ControlServiceResult:
        pump_off_confirmed = self._command_pump(False)
        persisted_record = None
        snapshot = self._last_snapshot or SensorSnapshot(
            None, None, 0, self._safe_monotonic(), frozenset({"service_fault"})
        )
        now = self._safe_monotonic()
        if pump_off_confirmed:
            if self._pending_finish is not None:
                persisted_record = self._attempt_finish()
            elif self._pending_begin is not None:
                persisted_record = self._reconcile_pending_begin(
                    snapshot=snapshot, now=now
                )
            elif self._session is not None:
                persisted_record = self._finalize_active(
                    StopReason.SENSOR_FAULT,
                    snapshot=snapshot,
                    now=now,
                    volume_known=False,
                )
        session_id = (
            self._pending_finish.session_id
            if self._pending_finish is not None
            else self._pending_begin.session_id
            if self._pending_begin is not None
            else (self._session.session_id if self._session is not None else None)
        )
        if persisted_record is not None:
            session_id = persisted_record.session_id
        return self._fault_result(
            snapshot=snapshot,
            session_id=session_id,
            persisted_record=persisted_record,
        )

    def _fault_result(
        self,
        *,
        snapshot: SensorSnapshot | None = None,
        session_id: str | None = None,
        persisted_record: SessionRecord | None = None,
    ) -> ControlServiceResult:
        decision = self._fault_decision()
        if snapshot is not None:
            self._publish_display(snapshot, decision, persisted_record)
        if session_id is None:
            session_id = (
                self._pending_finish.session_id
                if self._pending_finish is not None
                else self._pending_begin.session_id
                if self._pending_begin is not None
                else (self._session.session_id if self._session is not None else None)
            )
        return ControlServiceResult(
            decision=decision,
            session_id=session_id,
            persisted_record=persisted_record,
            service_fault=self._service_fault,
            pending_finalize=(
                self._pending_finish is not None
                or self._pending_begin is not None
                or (self._service_fault is not None and self._session is not None)
            ),
        )

    def _fault_decision(self) -> ControlDecision:
        return ControlDecision(
            state=ControlState.FAULT,
            pump_on=False,
            begin_user_id=None,
            stop_reason=None,
            fault_code=self._service_fault or "service_fault",
            watchdog_healthy=False,
        )

    def _latch_fault(self, fault_code: str) -> None:
        if self._service_fault is None:
            self._service_fault = fault_code

    def _command_pump(self, enabled: bool) -> bool:
        if self._pump_commanded is enabled:
            return True
        try:
            self.hardware.set_pump(enabled)
        except Exception:
            self._pump_commanded = None
            if enabled:
                try:
                    self.hardware.set_pump(False)
                    self._pump_commanded = False
                except Exception:
                    pass
            return False
        self._pump_commanded = enabled
        return True

    def _safe_monotonic(self) -> float:
        try:
            return self._read_monotonic()
        except Exception:
            return 0.0

    @staticmethod
    def _valid_decision(decision: ControlDecision) -> bool:
        valid_stop_reasons = {reason.value for reason in StopReason}
        return (
            isinstance(decision, ControlDecision)
            and isinstance(decision.state, ControlState)
            and isinstance(decision.pump_on, bool)
            and decision.pump_on == (decision.state is ControlState.DISPENSING)
            and (
                decision.begin_user_id is None
                or (
                    isinstance(decision.begin_user_id, int)
                    and not isinstance(decision.begin_user_id, bool)
                    and decision.begin_user_id > 0
                )
            )
            and (
                decision.begin_user_id is None
                or decision.state is ControlState.ARMING
            )
            and (
                decision.stop_reason is None
                or (
                    isinstance(decision.stop_reason, str)
                    and decision.stop_reason in valid_stop_reasons
                    and not decision.pump_on
                    and decision.state in {ControlState.COOLDOWN, ControlState.FAULT}
                )
            )
            and (decision.fault_code is None or isinstance(decision.fault_code, str))
            and isinstance(decision.watchdog_healthy, bool)
            and (
                not decision.watchdog_healthy
                or decision.state
                not in {ControlState.SAFE_OFF, ControlState.COOLDOWN, ControlState.FAULT}
            )
        )

    @staticmethod
    def _coerce_stop_reason(value: str | None) -> StopReason:
        try:
            return StopReason(value)
        except (TypeError, ValueError):
            return StopReason.SENSOR_FAULT

    @staticmethod
    def _offer_latest(
        target: queue.Queue, value: object
    ) -> bool:
        try:
            target.put_nowait(value)
            return True
        except queue.Full:
            pass
        try:
            target.get_nowait()
        except queue.Empty:
            pass
        try:
            target.put_nowait(value)
            return True
        except queue.Full:
            return False
