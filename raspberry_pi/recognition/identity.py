"""Stable, fail-closed identity observations for the recognition pipeline."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Mapping


DEFAULT_THRESHOLD = 0.50
AMBIGUITY_MARGIN = 0.05


class IdentityStatus(str, Enum):
    KNOWN = "known"
    UNKNOWN = "unknown"
    NO_FACE = "no_face"
    MULTIPLE_FACES = "multiple_faces"
    CAMERA_ERROR = "camera_error"


@dataclass(frozen=True, slots=True)
class IdentityObservation:
    """A single-frame identity result with a monotonic capture timestamp."""

    person_id: int | None
    face_count: int
    observed_monotonic: float
    confidence: float | None
    status: IdentityStatus

    def __post_init__(self) -> None:
        try:
            status = IdentityStatus(self.status)
        except ValueError as exc:
            raise ValueError(f"未知的身分觀測狀態：{self.status}") from exc
        object.__setattr__(self, "status", status)

        if (
            isinstance(self.face_count, bool)
            or not isinstance(self.face_count, int)
            or self.face_count < 0
        ):
            raise ValueError("face_count 必須是非負整數")
        try:
            timestamp_is_valid = math.isfinite(self.observed_monotonic)
        except TypeError:
            timestamp_is_valid = False
        if not timestamp_is_valid or self.observed_monotonic < 0:
            raise ValueError("observed_monotonic 必須是非負有限數值")
        if self.confidence is not None:
            try:
                confidence_is_valid = math.isfinite(self.confidence) and -1.0 <= self.confidence <= 1.0
            except TypeError:
                confidence_is_valid = False
            if not confidence_is_valid:
                raise ValueError("confidence 必須是介於 -1 與 1 的有限數值或 None")

        if status is IdentityStatus.KNOWN:
            if (
                self.face_count != 1
                or isinstance(self.person_id, bool)
                or not isinstance(self.person_id, int)
                or self.person_id <= 0
                or self.confidence is None
            ):
                raise ValueError("known 身分必須是單臉且具有正整數 person_id")
        elif self.person_id is not None:
            raise ValueError("非 known 身分觀測不可帶 person_id")

        if status is IdentityStatus.NO_FACE and self.face_count != 0:
            raise ValueError("no_face 狀態的 face_count 必須為 0")
        if status is IdentityStatus.MULTIPLE_FACES and self.face_count < 2:
            raise ValueError("multiple_faces 狀態的 face_count 必須至少為 2")
        if status is IdentityStatus.UNKNOWN and self.face_count != 1:
            raise ValueError("unknown 狀態必須恰有 1 張臉")
        if status is IdentityStatus.CAMERA_ERROR and self.face_count != 0:
            raise ValueError("camera_error 狀態的 face_count 必須為 0")
        if status in {
            IdentityStatus.NO_FACE,
            IdentityStatus.MULTIPLE_FACES,
            IdentityStatus.CAMERA_ERROR,
        } and self.confidence is not None:
            raise ValueError(f"{status.value} 狀態不可帶 confidence")


def classify_person_scores(
    scores: Mapping[int, float],
    threshold: float = DEFAULT_THRESHOLD,
    ambiguity_margin: float = AMBIGUITY_MARGIN,
) -> tuple[int | None, float | None]:
    """Return the best stable person ID, rejecting weak, invalid, or close scores."""
    if not math.isfinite(threshold) or not -1.0 <= threshold <= 1.0:
        raise ValueError("threshold 必須是介於 -1 與 1 的有限數值")
    if not math.isfinite(ambiguity_margin) or not 0.0 <= ambiguity_margin <= 2.0:
        raise ValueError("ambiguity_margin 必須是介於 0 與 2 的有限數值")
    if not scores:
        return None, None

    ranked: list[tuple[int, float]] = []
    for person_id, raw_score in scores.items():
        if isinstance(person_id, bool) or not isinstance(person_id, int) or person_id <= 0:
            raise ValueError("scores 的 key 必須是正整數 people.id")
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            return None, None
        if not math.isfinite(score) or not -1.0 <= score <= 1.0:
            return None, None
        ranked.append((person_id, score))

    ranked.sort(key=lambda item: (-item[1], item[0]))
    best_person_id, best_score = ranked[0]
    if best_score < threshold:
        return None, best_score
    if len(ranked) > 1 and best_score - ranked[1][1] < ambiguity_margin:
        return None, best_score
    return best_person_id, best_score


def make_identity_observation(
    scores: Mapping[int, float],
    *,
    face_count: int,
    observed_monotonic: float,
    threshold: float = DEFAULT_THRESHOLD,
    ambiguity_margin: float = AMBIGUITY_MARGIN,
    camera_error: bool = False,
) -> IdentityObservation:
    """Build an observation for the current captured frame; non-single faces fail closed."""
    if isinstance(face_count, bool) or not isinstance(face_count, int) or face_count < 0:
        raise ValueError("face_count 必須是非負整數")
    if camera_error:
        return IdentityObservation(
            person_id=None,
            face_count=0,
            observed_monotonic=observed_monotonic,
            confidence=None,
            status=IdentityStatus.CAMERA_ERROR,
        )
    if face_count == 0:
        return IdentityObservation(
            person_id=None,
            face_count=0,
            observed_monotonic=observed_monotonic,
            confidence=None,
            status=IdentityStatus.NO_FACE,
        )
    if face_count > 1:
        return IdentityObservation(
            person_id=None,
            face_count=face_count,
            observed_monotonic=observed_monotonic,
            confidence=None,
            status=IdentityStatus.MULTIPLE_FACES,
        )

    person_id, confidence = classify_person_scores(
        scores, threshold=threshold, ambiguity_margin=ambiguity_margin
    )
    return IdentityObservation(
        person_id=person_id,
        face_count=1,
        observed_monotonic=observed_monotonic,
        confidence=confidence,
        status=IdentityStatus.KNOWN if person_id is not None else IdentityStatus.UNKNOWN,
    )
