"""Validated safety settings for the pure dispensing controller."""
from __future__ import annotations

from dataclasses import dataclass
import math


_SAFETY_FIELDS = (
    "cup_stable_s",
    "sensor_max_age_s",
    "level_stop_cm",
    "level_min_cm",
    "level_max_cm",
    "max_dispense_s",
    "max_pulses",
    "no_flow_timeout_s",
    "cooldown_s",
    "pulses_per_liter",
)

_POSITIVE_FIELDS = (
    "cup_stable_s",
    "sensor_max_age_s",
    "max_dispense_s",
    "no_flow_timeout_s",
    "cooldown_s",
    "pulses_per_liter",
)

_NON_NEGATIVE_FIELDS = (
    "level_stop_cm",
    "level_min_cm",
    "level_max_cm",
)


@dataclass(frozen=True, slots=True)
class ControlConfig:
    """Safety thresholds; real operation requires measured values explicitly.

    ``level_cm`` represents the distance from the ultrasonic sensor to the
    water surface. Thus the calibrated stop line is reached when the measured
    distance is less than or equal to ``level_stop_cm``.
    """

    mode: str = "real"
    calibration_confirmed: bool = False
    cup_stable_s: float | None = None
    sensor_max_age_s: float | None = None
    level_stop_cm: float | None = None
    level_min_cm: float | None = None
    level_max_cm: float | None = None
    max_dispense_s: float | None = None
    max_pulses: int | None = None
    no_flow_timeout_s: float | None = None
    cooldown_s: float | None = None
    pulses_per_liter: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.mode, str) or self.mode not in {"real", "mock"}:
            raise ValueError("mode 必須是 'real' 或 'mock'")
        if not isinstance(self.calibration_confirmed, bool):
            raise ValueError("calibration_confirmed 必須是 bool")

        for field_name in _POSITIVE_FIELDS + _NON_NEGATIVE_FIELDS:
            value = getattr(self, field_name)
            if value is None:
                continue
            try:
                is_finite_number = (
                    not isinstance(value, bool)
                    and isinstance(value, (int, float))
                    and math.isfinite(value)
                )
            except (OverflowError, TypeError, ValueError):
                is_finite_number = False
            if not is_finite_number:
                raise ValueError(f"{field_name} 必須是有限數值")
            if field_name in _POSITIVE_FIELDS and value <= 0:
                raise ValueError(f"{field_name} 必須大於零")
            if field_name in _NON_NEGATIVE_FIELDS and value < 0:
                raise ValueError(f"{field_name} 不可小於零")
            object.__setattr__(self, field_name, float(value))

        if self.max_pulses is not None and (
            isinstance(self.max_pulses, bool)
            or not isinstance(self.max_pulses, int)
            or self.max_pulses <= 0
        ):
            raise ValueError("max_pulses 必須是正整數")

        if (
            self.level_min_cm is not None
            and self.level_max_cm is not None
            and self.level_min_cm >= self.level_max_cm
        ):
            raise ValueError("level_min_cm 必須小於 level_max_cm")
        if (
            self.level_stop_cm is not None
            and self.level_min_cm is not None
            and self.level_stop_cm < self.level_min_cm
        ):
            raise ValueError("level_stop_cm 不可小於 level_min_cm")
        if (
            self.level_stop_cm is not None
            and self.level_max_cm is not None
            and self.level_stop_cm > self.level_max_cm
        ):
            raise ValueError("level_stop_cm 不可大於 level_max_cm")

    @property
    def missing_fields(self) -> tuple[str, ...]:
        """Return safety values that still need an explicit measurement."""
        return tuple(
            field_name
            for field_name in _SAFETY_FIELDS
            if getattr(self, field_name) is None
        )

    @property
    def ready_for_dispense(self) -> bool:
        """Whether every limit exists and real mode has confirmed calibration."""
        return not self.missing_fields and (
            self.mode == "mock" or self.calibration_confirmed
        )

    @property
    def ready_for_real_hardware(self) -> bool:
        """Whether this is a complete, explicitly calibrated real-device config."""
        return self.mode == "real" and self.ready_for_dispense
