"""Calibrated, pump-independent pulse-to-volume measurement."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import tomllib


class FlowMeasurementError(ValueError):
    """A flow reading or calibration cannot support a valid mL display."""


def _valid_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _valid_coefficient(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


@dataclass(frozen=True, slots=True)
class FlowConfig:
    gpio: int
    pulses_per_liter: float

    @classmethod
    def from_toml(cls, path: Path, *, require_confirmed: bool = True) -> FlowConfig:
        with Path(path).open("rb") as file:
            data = tomllib.load(file)
        flow = data.get("flow")
        if not isinstance(flow, dict):
            raise FlowMeasurementError("流量設定缺少 [flow]")
        if flow.get("calibration_confirmed") is not require_confirmed:
            if require_confirmed:
                raise FlowMeasurementError("流量計尚未確認校正，不可顯示正式 mL")
            raise FlowMeasurementError("估算模式須明確設定 calibration_confirmed = false")
        gpio = flow.get("gpio")
        coefficient = flow.get("pulses_per_liter")
        if not _valid_count(gpio) or gpio > 27:
            raise FlowMeasurementError("流量 GPIO 必須是 0 到 27 的 BCM 整數")
        if not _valid_coefficient(coefficient):
            raise FlowMeasurementError("pulses_per_liter 必須是正的有限數值")
        return cls(gpio=gpio, pulses_per_liter=float(coefficient))


@dataclass(slots=True)
class FlowSession:
    start_pulses: int
    pulses_per_liter: float
    _last_pulses: int = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if not _valid_count(self.start_pulses):
            raise FlowMeasurementError("本次流量脈波基準必須是非負整數")
        if not _valid_coefficient(self.pulses_per_liter):
            raise FlowMeasurementError("pulses_per_liter 必須是正的有限數值")
        self._last_pulses = self.start_pulses

    def volume_ml(self, total_pulses: int) -> float:
        if not _valid_count(total_pulses) or total_pulses < self._last_pulses:
            raise FlowMeasurementError("流量脈波讀值無效或倒退")
        self._last_pulses = total_pulses
        return (total_pulses - self.start_pulses) * 1000.0 / self.pulses_per_liter
