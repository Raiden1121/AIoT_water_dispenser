"""Pure timing for the LCD completion card and standby carousel."""
from __future__ import annotations

import math
from typing import Literal


LcdScreen = Literal["summary", "standby_drop", "standby_qr"]


class LcdQrSchedule:
    """Track which non-camera screen should be visible at a monotonic time."""

    def __init__(self, started_at: float) -> None:
        self._last_at = self._valid_time(started_at)
        self._standby_started_at = self._last_at
        self._summary_until: float | None = None

    @staticmethod
    def _valid_time(now: float) -> float:
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            raise ValueError("LCD 計時必須是有限數值")
        return float(now)

    def _observe_time(self, now: float) -> float:
        value = self._valid_time(now)
        if value < self._last_at:
            raise ValueError("LCD 計時不可倒退")
        self._last_at = value
        return value

    def enter_summary(self, now: float) -> None:
        value = self._observe_time(now)
        self._summary_until = value + 15.0
        self._standby_started_at = self._summary_until

    def enter_standby(self, now: float) -> None:
        self._standby_started_at = self._observe_time(now)
        self._summary_until = None

    def screen(self, now: float) -> LcdScreen:
        value = self._observe_time(now)
        if self._summary_until is not None and value < self._summary_until:
            return "summary"
        phase = int((value - self._standby_started_at) // 10.0)
        return "standby_qr" if phase % 2 else "standby_drop"
