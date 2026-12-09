"""Rising-edge pulse counter for a Pi-connected flow sensor."""
from __future__ import annotations

from threading import Lock


class FlowPulseCounter:
    def __init__(self, gpio: int) -> None:
        if isinstance(gpio, bool) or not isinstance(gpio, int) or not 0 <= gpio <= 27:
            raise ValueError("流量 GPIO 必須是 0 到 27 的 BCM 整數")
        try:
            from gpiozero import DigitalInputDevice
        except ImportError as exc:
            raise RuntimeError("找不到 gpiozero；流量計需要 Raspberry Pi GPIO 套件") from exc
        self._lock = Lock()
        self._count = 0
        self._closed = False
        self._device = DigitalInputDevice(
            gpio, pull_up=None, active_state=True, bounce_time=None
        )
        try:
            self._device.when_activated = self._on_pulse
        except Exception:
            self._device.close()
            raise

    def _on_pulse(self) -> None:
        with self._lock:
            if not self._closed:
                self._count += 1

    def total_pulses(self) -> int:
        with self._lock:
            if self._closed:
                raise RuntimeError("流量 GPIO 已關閉")
            return self._count

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._device.when_activated = None
        self._device.close()
