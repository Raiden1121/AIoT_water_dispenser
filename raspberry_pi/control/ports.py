"""Structural interfaces isolating control logic from physical GPIO."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import DisplayState, SensorSnapshot


@runtime_checkable
class HardwarePort(Protocol):
    """Physical or simulated sensor, pump, watchdog, and display interface."""

    def read_snapshot(self) -> SensorSnapshot:
        """Read one timestamped snapshot; adapters must not refresh old samples."""
        ...

    def set_pump(self, enabled: bool) -> None:
        """Set the pump power-switch command independently of watchdog pulses."""
        ...

    def pulse_watchdog(self) -> None:
        """Send one health pulse to the independent hardware supervisor."""
        ...

    def render(self, state: DisplayState) -> None:
        """Request a local display update without coupling it to control logic."""
        ...


@runtime_checkable
class WakeSignalPort(Protocol):
    """Separate PIR wake signal used to wake recognition, never authorize pumping."""

    def read_pir_motion(self) -> bool | None:
        """Return motion, or ``None`` when the wake signal is unavailable."""
        ...
