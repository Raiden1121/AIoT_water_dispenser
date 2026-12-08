"""Pure idle timeout for one flow measurement session."""
from __future__ import annotations

import math

try:
    from .flow_measurement import FlowMeasurementError
except ImportError:
    from flow_measurement import FlowMeasurementError


class FlowIdleTimer:
    def __init__(
        self, start_pulses: int, started_at: float, timeout_seconds: float = 60.0
    ) -> None:
        if isinstance(start_pulses, bool) or not isinstance(start_pulses, int) or start_pulses < 0:
            raise FlowMeasurementError("流量脈波基準必須是非負整數")
        if isinstance(started_at, bool) or not isinstance(started_at, (int, float)) or not math.isfinite(started_at):
            raise FlowMeasurementError("流量計時起點無效")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise FlowMeasurementError("流量閒置時間必須是正的有限數值")
        self.timeout_seconds = float(timeout_seconds)
        self._last_pulses = start_pulses
        self._last_observed_at = float(started_at)
        self._last_pulse_at = float(started_at)

    def observe(self, total_pulses: int, now: float) -> bool:
        if isinstance(total_pulses, bool) or not isinstance(total_pulses, int) or total_pulses < self._last_pulses:
            raise FlowMeasurementError("流量脈波讀值無效或倒退")
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now) or now < self._last_observed_at:
            raise FlowMeasurementError("流量計時讀值無效或倒退")
        self._last_observed_at = float(now)
        if total_pulses > self._last_pulses:
            self._last_pulses = total_pulses
            self._last_pulse_at = float(now)
        return now - self._last_pulse_at >= self.timeout_seconds
