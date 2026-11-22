"""Immutable values shared by the control loop and hardware adapters."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol, runtime_checkable


@runtime_checkable
class IdentityLease(Protocol):
    """Small identity contract consumed by control without importing SQLite."""

    user_id: int | None
    reason: str
    observed_monotonic: float
    expires_monotonic: float


class ControlState(str, Enum):
    SAFE_OFF = "safe_off"
    IDLE = "idle"
    ARMING = "arming"
    DISPENSING = "dispensing"
    COOLDOWN = "cooldown"
    FAULT = "fault"


@dataclass(frozen=True, slots=True)
class SensorSnapshot:
    """Raw sensor sample; invalid and stale values remain visible to callers."""

    cup_present: bool | None
    level_cm: float | None
    flow_pulses_total: int
    sampled_monotonic: float
    faults: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not isinstance(self.faults, (set, frozenset)):
            raise TypeError("faults 必須是字串集合")
        if any(not isinstance(fault, str) for fault in self.faults):
            raise TypeError("faults 的每個項目都必須是文字")
        object.__setattr__(self, "faults", frozenset(self.faults))


@dataclass(frozen=True, slots=True)
class ControlInput:
    """Inputs to one pure control-state transition."""

    identity: IdentityLease
    sensors: SensorSnapshot
    now_monotonic: float
    safety_ready: bool
    session_ready: bool
    emergency_stop: bool
    reset_requested: bool
    # The service only sets this when the sample is newer than the DB commit.
    fresh_after_session_begin: bool = True


@dataclass(frozen=True, slots=True)
class ControlDecision:
    """State transition result and hardware command intent."""

    state: ControlState
    pump_on: bool
    begin_user_id: int | None
    stop_reason: str | None
    fault_code: str | None
    watchdog_healthy: bool


@dataclass(frozen=True, slots=True)
class DisplayState:
    """Privacy-conscious status values intended for a local status display."""

    state: ControlState
    display_name: str | None = None
    cup_present: bool | None = None
    level_cm: float | None = None
    volume_ml: float | None = None
    fault_code: str | None = None
