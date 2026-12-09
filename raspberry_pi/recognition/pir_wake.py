"""PIR wake input and camera hold timer for the Pi recognition demo."""
from __future__ import annotations

import math


class PirInput:
    """Read an active-high PIR on a BCM GPIO without importing GPIO on Mac."""

    def __init__(self, gpio: int) -> None:
        try:
            from gpiozero import DigitalInputDevice
        except ImportError as exc:
            raise RuntimeError("找不到 gpiozero；PIR 模式需要 Raspberry Pi GPIO 套件。") from exc
        self._device = DigitalInputDevice(gpio, pull_up=False)

    def read_pir_motion(self) -> bool:
        value = self._device.value
        if value not in (0, 1):
            raise RuntimeError(f"PIR GPIO 讀值無效：{value!r}")
        return bool(value)

    def close(self) -> None:
        self._device.close()


class PirWakeTimer:
    """Keep the camera running until the PIR has stayed low long enough."""

    def __init__(self, hold_seconds: float, arm_low_seconds: float = 0.0) -> None:
        if not math.isfinite(hold_seconds) or hold_seconds <= 0:
            raise ValueError("PIR 保持時間必須是正數")
        if not math.isfinite(arm_low_seconds) or arm_low_seconds < 0:
            raise ValueError("PIR 待機低位時間必須是非負數")
        self.hold_seconds = hold_seconds
        self.arm_low_seconds = arm_low_seconds
        self._active = False
        self._low_since: float | None = None
        self._armed = arm_low_seconds == 0
        self._arming_low_since: float | None = None

    def update(self, motion: bool, now: float) -> bool:
        if not self._armed:
            if motion:
                self._arming_low_since = None
            elif self._arming_low_since is None:
                self._arming_low_since = now
            elif now - self._arming_low_since >= self.arm_low_seconds:
                self._armed = True
            return False
        if motion:
            self._active = True
            self._low_since = None
        elif self._active:
            if self._low_since is None:
                self._low_since = now
            elif now - self._low_since >= self.hold_seconds:
                self._active = False
                self._low_since = None
        return self._active


class NoFaceTimeout:
    """Report when a PIR-woken camera has gone too long without any detected face.

    The first observed frame starts the clock; every frame with a face restarts it.
    """

    def __init__(self, timeout_seconds: float) -> None:
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("無人臉回待機時間必須是正數")
        self.timeout_seconds = timeout_seconds
        self._last_face_at: float | None = None

    def observe(self, face_count: int, now: float) -> bool:
        if face_count > 0 or self._last_face_at is None:
            self._last_face_at = now
            return False
        return now - self._last_face_at >= self.timeout_seconds
