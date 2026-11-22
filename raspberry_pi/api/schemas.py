"""HTTP response and control-status snapshot schemas."""
from __future__ import annotations

from pydantic import BaseModel, Field, validator

from .models import SessionStatus, StopReason, parse_utc_timestamp


class DailySummaryResponse(BaseModel):
    day: str
    count: int = Field(ge=0)
    volume_ml: float = Field(ge=0)


class DispenseResponse(BaseModel):
    session_id: str
    user_id: int = Field(gt=0)
    started_at_utc: str
    ended_at_utc: str
    status: SessionStatus
    pulses: int = Field(ge=0)
    volume_ml: float | None = Field(default=None, ge=0)
    stop_reason: StopReason | None = None


class DispensePageResponse(BaseModel):
    items: list[DispenseResponse]
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class DeviceStatusSnapshot(BaseModel):
    """In-process contract for a validated current-boot control snapshot."""

    boot_id: str = Field(min_length=1, max_length=128)
    sequence: int = Field(ge=0)
    updated_monotonic: float = Field(ge=0)
    updated_at_utc: str
    state: str = Field(min_length=1, max_length=40)
    pump_commanded_on: bool
    fault_code: str | None = Field(default=None, max_length=100)
    current_volume_ml: float | None = Field(default=None, ge=0)
    active_user_id: int | None = Field(default=None, ge=1)

    @validator("updated_at_utc")
    def validate_updated_at_utc(cls, value: str) -> str:
        parse_utc_timestamp(value)
        return value

    class Config:
        extra = "forbid"
        allow_inf_nan = False


class DeviceStatusResponse(BaseModel):
    is_online: bool
    state: str
    updated_at_utc: str | None = None
    pump_commanded_on: bool = False
    fault_code: str | None = None
    current_volume_ml: float | None = None
    active_user_id: int | None = None
