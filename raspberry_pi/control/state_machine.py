"""Pure, deterministic dispensing state machine with fail-closed transitions."""
from __future__ import annotations

import math

from .config import ControlConfig
from .models import (
    ControlDecision,
    ControlInput,
    ControlState,
    IdentityLease,
    SensorSnapshot,
)


_ACTIVE_STATES = {
    ControlState.IDLE,
    ControlState.ARMING,
    ControlState.DISPENSING,
}

_STOP_REASON_BY_FAULT = {
    "emergency_stop": "emergency_stop",
    "flow_limit": "flow_limit",
    "flow_sensor_fault": "flow_sensor_fault",
    "no_flow": "no_flow",
    "timeout": "timeout",
}


class Controller:
    """Advance one state transition from a timestamped, hardware-free input.

    This class owns no GPIO, database, camera, or thread resources. Each call
    consumes an immutable observation and returns only command intent.
    """

    def __init__(self, config: ControlConfig) -> None:
        if not isinstance(config, ControlConfig):
            raise TypeError("config 必須是 ControlConfig")
        self.config = config
        self._state = ControlState.SAFE_OFF
        self._fault_code: str | None = None
        self._cup_present_since: float | None = None
        self._pending_user_id: int | None = None
        self._active_user_id: int | None = None
        self._dispense_started_at: float | None = None
        self._dispense_start_pulses: int | None = None
        self._last_flow_at: float | None = None
        self._last_now: float | None = None
        self._last_sensor_sampled: float | None = None
        self._last_flow_pulses: int | None = None
        self._cooldown_until: float | None = None

    @property
    def state(self) -> ControlState:
        """Expose the current logical state without allowing callers to set it."""
        return self._state

    @property
    def active_user_id(self) -> int | None:
        """Return the user fixed for the current dispensing operation."""
        if self._state is ControlState.DISPENSING:
            return self._active_user_id
        return None

    def step(self, control_input: ControlInput) -> ControlDecision:
        """Evaluate one control tick and return a fail-closed decision."""
        if not isinstance(control_input, ControlInput):
            return self._enter_fault("invalid_control_input")

        now = control_input.now_monotonic
        if not self._valid_time(now):
            return self._enter_fault(
                "invalid_clock", session_ready=control_input.session_ready is True
            )
        now = float(now)
        if self._last_now is not None and now < self._last_now:
            return self._enter_fault(
                "clock_regressed", session_ready=control_input.session_ready is True
            )
        self._last_now = now

        if not all(
            isinstance(flag, bool)
            for flag in (
                control_input.safety_ready,
                control_input.session_ready,
                control_input.emergency_stop,
                control_input.reset_requested,
                control_input.fresh_after_session_begin,
            )
        ):
            return self._enter_fault(
                "invalid_control_input", session_ready=control_input.session_ready is True
            )

        if self._state is ControlState.FAULT:
            return self._handle_fault_reset(control_input, now)

        if control_input.emergency_stop:
            return self._enter_fault(
                "emergency_stop", session_ready=control_input.session_ready
            )

        if not self.config.ready_for_dispense:
            if self._state is ControlState.SAFE_OFF:
                return self._decision(fault_code="configuration_incomplete")
            return self._enter_fault(
                "configuration_incomplete", session_ready=control_input.session_ready
            )

        previous_flow_pulses = self._last_flow_pulses
        sensor_fault = self._validate_sensors(control_input.sensors, now)
        if sensor_fault is not None:
            if self._state is ControlState.SAFE_OFF:
                return self._decision(fault_code=sensor_fault)
            return self._enter_fault(
                sensor_fault, session_ready=control_input.session_ready
            )

        if not control_input.safety_ready:
            if self._state is ControlState.SAFE_OFF:
                return self._decision(fault_code="safety_not_ready")
            return self._enter_fault(
                "safety_not_ready", session_ready=control_input.session_ready
            )

        if self._state is ControlState.SAFE_OFF:
            return self._advance_safe_off(control_input.sensors)
        if self._state is ControlState.IDLE:
            return self._advance_idle(control_input, now)
        if self._state is ControlState.ARMING:
            return self._advance_arming(control_input, now)
        if self._state is ControlState.DISPENSING:
            return self._advance_dispensing(
                control_input, now, previous_flow_pulses
            )
        if self._state is ControlState.COOLDOWN:
            return self._advance_cooldown(control_input.sensors, now)

        return self._enter_fault("invalid_state")

    def _advance_safe_off(self, sensors: SensorSnapshot) -> ControlDecision:
        if sensors.cup_present is not False:
            return self._decision(fault_code="cup_must_be_removed")
        self._state = ControlState.IDLE
        self._fault_code = None
        return self._decision(watchdog_healthy=True)

    def _advance_idle(
        self, control_input: ControlInput, now: float
    ) -> ControlDecision:
        sensors = control_input.sensors
        if sensors.cup_present is False:
            self._cup_present_since = None
            return self._decision(watchdog_healthy=True)

        if self._cup_present_since is None:
            self._cup_present_since = now

        if sensors.level_cm <= self.config.level_stop_cm:
            return self._decision(watchdog_healthy=True)

        user_id = self._valid_user_id(control_input.identity, now)
        if user_id is None:
            return self._decision(watchdog_healthy=True)

        stable_for = now - self._cup_present_since
        if stable_for < self.config.cup_stable_s:
            return self._decision(watchdog_healthy=True)

        self._state = ControlState.ARMING
        self._pending_user_id = user_id
        return self._decision(begin_user_id=user_id, watchdog_healthy=True)

    def _advance_arming(
        self, control_input: ControlInput, now: float
    ) -> ControlDecision:
        sensors = control_input.sensors
        if sensors.cup_present is False:
            self._cancel_arming()
            self._cup_present_since = None
            if control_input.session_ready:
                return self._enter_fault(
                    "arming_cup_removed", session_ready=control_input.session_ready
                )
            self._state = ControlState.IDLE
            return self._decision(watchdog_healthy=True)

        if sensors.level_cm <= self.config.level_stop_cm:
            self._cancel_arming()
            if control_input.session_ready:
                return self._enter_fault(
                    "arming_level_reached", session_ready=control_input.session_ready
                )
            self._state = ControlState.IDLE
            return self._decision(watchdog_healthy=True)

        user_id = self._valid_user_id(control_input.identity, now)
        if user_id is None or user_id != self._pending_user_id:
            self._cancel_arming()
            if control_input.session_ready:
                return self._enter_fault(
                    "arming_identity_invalid", session_ready=control_input.session_ready
                )
            self._state = ControlState.IDLE
            return self._decision(watchdog_healthy=True)

        if not control_input.session_ready:
            return self._decision(watchdog_healthy=True)
        if not control_input.fresh_after_session_begin:
            return self._decision(watchdog_healthy=True)

        self._state = ControlState.DISPENSING
        self._active_user_id = self._pending_user_id
        self._pending_user_id = None
        self._dispense_started_at = now
        self._dispense_start_pulses = sensors.flow_pulses_total
        self._last_flow_at = now
        return self._decision(watchdog_healthy=True)

    def _advance_dispensing(
        self,
        control_input: ControlInput,
        now: float,
        previous_flow_pulses: int | None,
    ) -> ControlDecision:
        sensors = control_input.sensors
        assert self._dispense_started_at is not None
        assert self._dispense_start_pulses is not None
        assert self._last_flow_at is not None

        if (
            previous_flow_pulses is not None
            and sensors.flow_pulses_total > previous_flow_pulses
        ):
            self._last_flow_at = now

        session_pulses = sensors.flow_pulses_total - self._dispense_start_pulses
        elapsed = now - self._dispense_started_at

        if elapsed >= self.config.max_dispense_s:
            return self._enter_fault("timeout")
        if session_pulses >= self.config.max_pulses:
            return self._enter_fault("flow_limit")
        if now - self._last_flow_at >= self.config.no_flow_timeout_s:
            return self._enter_fault("no_flow")
        if sensors.cup_present is False:
            return self._enter_cooldown(now, "cup_removed")
        if sensors.level_cm <= self.config.level_stop_cm:
            return self._enter_cooldown(now, "level_reached")

        return self._decision(watchdog_healthy=True)

    def _advance_cooldown(
        self, sensors: SensorSnapshot, now: float
    ) -> ControlDecision:
        assert self._cooldown_until is not None
        if sensors.cup_present is False and now >= self._cooldown_until:
            self._state = ControlState.IDLE
            self._cooldown_until = None
            self._cup_present_since = None
            return self._decision(watchdog_healthy=True)
        return self._decision()

    def _handle_fault_reset(
        self, control_input: ControlInput, now: float
    ) -> ControlDecision:
        if not control_input.reset_requested:
            return self._decision(fault_code=self._fault_code)
        if control_input.emergency_stop or not control_input.safety_ready:
            return self._decision(fault_code=self._fault_code)
        if not self.config.ready_for_dispense:
            return self._decision(fault_code=self._fault_code)

        sensor_fault = self._validate_sensors(control_input.sensors, now)
        if sensor_fault is not None or control_input.sensors.cup_present is not False:
            return self._decision(fault_code=self._fault_code)

        self._state = ControlState.SAFE_OFF
        self._fault_code = None
        self._clear_dispense()
        self._cup_present_since = None
        self._cooldown_until = None
        return self._decision()

    def _validate_sensors(
        self,
        sensors: SensorSnapshot,
        now: float,
    ) -> str | None:
        if not isinstance(sensors, SensorSnapshot):
            return "sensor_fault"

        if sensors.faults:
            if any("flow" in fault.lower() or "pulse" in fault.lower() for fault in sensors.faults):
                return "flow_sensor_fault"
            return "sensor_fault"

        if type(sensors.cup_present) is not bool:
            return "sensor_fault"
        if not self._valid_finite_number(sensors.level_cm) or not (
            self.config.level_min_cm
            <= sensors.level_cm
            <= self.config.level_max_cm
        ):
            return "sensor_fault"
        if (
            isinstance(sensors.flow_pulses_total, bool)
            or not isinstance(sensors.flow_pulses_total, int)
            or sensors.flow_pulses_total < 0
        ):
            return "flow_sensor_fault"
        if not self._valid_time(sensors.sampled_monotonic):
            return "sensor_fault"

        sampled = float(sensors.sampled_monotonic)
        if sampled > now:
            return "sensor_fault"
        if (
            self._last_sensor_sampled is not None
            and sampled < self._last_sensor_sampled
        ):
            return "sensor_fault"
        if now - sampled > self.config.sensor_max_age_s:
            return "sensor_fault"
        if (
            self._state is ControlState.DISPENSING
            and self._last_flow_pulses is not None
            and sensors.flow_pulses_total < self._last_flow_pulses
        ):
            return "flow_sensor_fault"

        self._last_sensor_sampled = sampled
        self._last_flow_pulses = sensors.flow_pulses_total
        return None

    @staticmethod
    def _valid_finite_number(value: object) -> bool:
        try:
            return (
                not isinstance(value, bool)
                and isinstance(value, (int, float))
                and math.isfinite(value)
            )
        except (OverflowError, TypeError, ValueError):
            return False

    @classmethod
    def _valid_time(cls, value: object) -> bool:
        return cls._valid_finite_number(value) and value >= 0

    @classmethod
    def _valid_user_id(cls, identity: IdentityLease, now: float) -> int | None:
        if not isinstance(identity, IdentityLease):
            return None
        if (
            identity.reason != "accepted"
            or isinstance(identity.user_id, bool)
            or not isinstance(identity.user_id, int)
            or identity.user_id <= 0
        ):
            return None
        if not cls._valid_time(identity.observed_monotonic):
            return None
        if not cls._valid_time(identity.expires_monotonic):
            return None
        if identity.expires_monotonic < identity.observed_monotonic:
            return None
        if identity.observed_monotonic > now or identity.expires_monotonic < now:
            return None
        return identity.user_id

    def _enter_cooldown(self, now: float, stop_reason: str) -> ControlDecision:
        self._state = ControlState.COOLDOWN
        self._cooldown_until = now + self.config.cooldown_s
        self._clear_dispense()
        self._pending_user_id = None
        self._fault_code = None
        return self._decision(stop_reason=stop_reason)

    def _enter_fault(
        self, fault_code: str, *, session_ready: bool = False
    ) -> ControlDecision:
        was_dispensing = self._state is ControlState.DISPENSING
        stop_reason: str | None = None
        if was_dispensing:
            stop_reason = _STOP_REASON_BY_FAULT.get(fault_code, "sensor_fault")
        elif self._state is ControlState.ARMING and session_ready:
            # A session may already exist while the pump is still off. Return
            # one terminal reason so the service can close that session too.
            if fault_code == "arming_cup_removed":
                stop_reason = "cup_removed"
            elif fault_code == "emergency_stop":
                stop_reason = "emergency_stop"
            elif fault_code in _STOP_REASON_BY_FAULT:
                stop_reason = _STOP_REASON_BY_FAULT[fault_code]
            else:
                stop_reason = "sensor_fault"
        self._state = ControlState.FAULT
        self._fault_code = fault_code
        self._pending_user_id = None
        self._clear_dispense()
        self._cup_present_since = None
        self._cooldown_until = None
        return self._decision(stop_reason=stop_reason, fault_code=fault_code)

    def _cancel_arming(self) -> None:
        self._pending_user_id = None

    def _clear_dispense(self) -> None:
        self._active_user_id = None
        self._dispense_started_at = None
        self._dispense_start_pulses = None
        self._last_flow_at = None

    def _decision(
        self,
        *,
        begin_user_id: int | None = None,
        stop_reason: str | None = None,
        fault_code: str | None = None,
        watchdog_healthy: bool | None = None,
    ) -> ControlDecision:
        if watchdog_healthy is None:
            watchdog_healthy = self._state in _ACTIVE_STATES
        return ControlDecision(
            state=self._state,
            pump_on=self._state is ControlState.DISPENSING,
            begin_user_id=begin_user_id,
            stop_reason=stop_reason,
            fault_code=fault_code,
            watchdog_healthy=watchdog_healthy,
        )
