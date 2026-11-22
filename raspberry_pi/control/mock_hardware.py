"""Deterministic, hardware-free adapters for control-flow tests."""
from __future__ import annotations

import math

from .models import DisplayState, SensorSnapshot


class HardwareDisconnectedError(ConnectionError):
    """Raised when the simulated sensor input is disconnected."""


class VirtualClock:
    """Manually advanced monotonic clock; advancing never waits in real time."""

    def __init__(self, start_monotonic: float = 0.0) -> None:
        self._now = self._validate_seconds(start_monotonic, "start_monotonic")

    def monotonic(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        seconds = self._validate_seconds(seconds, "seconds")
        advanced = self._now + seconds
        if not math.isfinite(advanced):
            raise ValueError("虛擬時間不可超出有限數值範圍")
        self._now = advanced
        return self._now

    @staticmethod
    def _validate_seconds(value: float, name: str) -> float:
        try:
            valid = (
                not isinstance(value, bool)
                and math.isfinite(value)
                and value >= 0
            )
        except (TypeError, OverflowError, ValueError):
            valid = False
        if not valid:
            raise ValueError(f"{name} 必須是非負有限數值")
        return float(value)


class MockHardware:
    """Replayable implementation of hardware and PIR wake-signal ports.

    Sensor values are injected exactly as supplied, including unknown values,
    old sample timestamps, sensor faults, and regressed pulse totals. Configured
    read latency advances only the virtual clock and never sleeps the process.
    """

    def __init__(
        self,
        *,
        clock: VirtualClock | None = None,
        initial_snapshot: SensorSnapshot | None = None,
    ) -> None:
        if clock is not None and not isinstance(clock, VirtualClock):
            raise TypeError("clock 必須是 VirtualClock")
        self.clock = clock if clock is not None else VirtualClock()
        if initial_snapshot is not None and not isinstance(
            initial_snapshot, SensorSnapshot
        ):
            raise TypeError("initial_snapshot 必須是 SensorSnapshot")

        self._snapshot = initial_snapshot or SensorSnapshot(
            cup_present=None,
            level_cm=None,
            flow_pulses_total=0,
            sampled_monotonic=self.clock.monotonic(),
        )
        self._pir_motion: bool | None = None
        self._sensors_connected = True
        self._read_exception: Exception | None = None
        self._read_delay_s = 0.0
        self._pump_is_on = False
        self._snapshot_reads: list[SensorSnapshot] = []
        self._pir_reads: list[tuple[float, bool | None]] = []
        self._pump_commands: list[tuple[float, bool]] = []
        self._watchdog_pulses: list[float] = []
        self._display_updates: list[tuple[float, DisplayState]] = []

    @property
    def pump_is_on(self) -> bool:
        return self._pump_is_on

    @property
    def snapshot_reads(self) -> tuple[SensorSnapshot, ...]:
        return tuple(self._snapshot_reads)

    @property
    def pir_reads(self) -> tuple[tuple[float, bool | None], ...]:
        return tuple(self._pir_reads)

    @property
    def pump_commands(self) -> tuple[tuple[float, bool], ...]:
        return tuple(self._pump_commands)

    @property
    def watchdog_pulses(self) -> tuple[float, ...]:
        return tuple(self._watchdog_pulses)

    @property
    def display_updates(self) -> tuple[tuple[float, DisplayState], ...]:
        return tuple(self._display_updates)

    def inject_snapshot(self, snapshot: SensorSnapshot) -> None:
        if not isinstance(snapshot, SensorSnapshot):
            raise TypeError("snapshot 必須是 SensorSnapshot")
        self._snapshot = snapshot

    def inject_pir_motion(self, active: bool | None) -> None:
        if active is not None and not isinstance(active, bool):
            raise TypeError("active 必須是 bool 或 None")
        self._pir_motion = active

    def disconnect_sensors(self) -> None:
        self._sensors_connected = False

    def reconnect_sensors(self) -> None:
        self._sensors_connected = True

    def set_read_exception(self, error: Exception | None) -> None:
        if error is not None and not isinstance(error, Exception):
            raise TypeError("error 必須是 Exception 或 None")
        self._read_exception = error

    def set_read_delay(self, seconds: float) -> None:
        self._read_delay_s = VirtualClock._validate_seconds(seconds, "seconds")

    def read_snapshot(self) -> SensorSnapshot:
        if self._read_delay_s:
            self.clock.advance(self._read_delay_s)
        if self._read_exception is not None:
            raise self._read_exception
        if not self._sensors_connected:
            raise HardwareDisconnectedError("感測器輸入已中斷")
        self._snapshot_reads.append(self._snapshot)
        return self._snapshot

    def read_pir_motion(self) -> bool | None:
        result = self._pir_motion
        self._pir_reads.append((self.clock.monotonic(), result))
        return result

    def set_pump(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise TypeError("enabled 必須是 bool")
        self._pump_is_on = enabled
        self._pump_commands.append((self.clock.monotonic(), enabled))

    def pulse_watchdog(self) -> None:
        self._watchdog_pulses.append(self.clock.monotonic())

    def render(self, state: DisplayState) -> None:
        if not isinstance(state, DisplayState):
            raise TypeError("state 必須是 DisplayState")
        self._display_updates.append((self.clock.monotonic(), state))
