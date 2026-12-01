"""Pure recognition-to-dispense handoff state for PIR camera sessions."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class RecognitionHandoff:
    """One confirmed face identity; the caller must still authorize dispensing."""

    person_id: int
    observed_monotonic: float


class RecognitionHandoffGate:
    """Pause recognition after one face stays identified for the hold period."""

    def __init__(self, hold_seconds: float = 5.0) -> None:
        if (
            isinstance(hold_seconds, bool)
            or not isinstance(hold_seconds, (int, float))
            or not math.isfinite(hold_seconds)
            or hold_seconds <= 0
        ):
            raise ValueError("辨識保持時間必須是正的有限秒數")
        self.hold_seconds = float(hold_seconds)
        self.waiting_for_dispense = False
        self._track_id: int | None = None
        self._person_id: int | None = None
        self._votes = 0
        self._confirmed_at: float | None = None
        self._last_now: float | None = None

    def observe(
        self,
        *,
        face_count: int,
        track_id: int | None,
        scored: bool,
        person_id: int | None,
        now: float,
    ) -> RecognitionHandoff | None:
        if isinstance(face_count, bool) or not isinstance(face_count, int) or face_count < 0:
            raise ValueError("face_count 必須是非負整數")
        if track_id is not None and (
            isinstance(track_id, bool) or not isinstance(track_id, int) or track_id <= 0
        ):
            raise ValueError("track_id 必須是正整數或 None")
        if face_count == 1 and track_id is None:
            raise ValueError("單臉影格必須帶 track_id")
        if not isinstance(scored, bool):
            raise ValueError("scored 必須是布林值")
        if person_id is not None and (
            isinstance(person_id, bool) or not isinstance(person_id, int) or person_id <= 0
        ):
            raise ValueError("person_id 必須是正整數或 None")
        if not scored and person_id is not None:
            raise ValueError("未比對的影格不可帶 person_id")
        if (
            isinstance(now, bool)
            or not isinstance(now, (int, float))
            or not math.isfinite(now)
            or now < 0
        ):
            raise ValueError("now 必須是非負有限秒數")
        now = float(now)
        if self._last_now is not None and now < self._last_now:
            raise ValueError("辨識時間不可倒退")
        self._last_now = now

        if self.waiting_for_dispense:
            return None
        if face_count != 1 or (scored and person_id is None):
            self.cancel_candidate()
            return None
        assert track_id is not None

        if track_id != self._track_id:
            self.cancel_candidate()
        if scored:
            assert person_id is not None
            if self._person_id != person_id:
                self.cancel_candidate()
                self._track_id = track_id
                self._person_id = person_id
                self._votes = 1
            else:
                self._votes = min(2, self._votes + 1)
                if self._votes == 2 and self._confirmed_at is None:
                    self._confirmed_at = now

        if self._confirmed_at is None or now - self._confirmed_at < self.hold_seconds:
            return None
        assert self._person_id is not None
        self.waiting_for_dispense = True
        return RecognitionHandoff(self._person_id, now)

    def cancel_candidate(self) -> None:
        self._track_id = None
        self._person_id = None
        self._votes = 0
        self._confirmed_at = None

    def resume_after_dispense(self) -> bool:
        if not self.waiting_for_dispense:
            return False
        self.waiting_for_dispense = False
        self.cancel_candidate()
        return True
