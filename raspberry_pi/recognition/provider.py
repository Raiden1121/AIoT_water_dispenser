"""Resolve current face observations to active application users."""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import sqlite3

from .identity import IdentityObservation, IdentityStatus


@dataclass(frozen=True, slots=True)
class IdentityDecision:
    """One current identity decision; rejected decisions never carry a user ID."""

    user_id: int | None
    reason: str
    observed_monotonic: float
    expires_monotonic: float

    def __post_init__(self) -> None:
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason 必須是非空文字")
        for field_name, value in (
            ("observed_monotonic", self.observed_monotonic),
            ("expires_monotonic", self.expires_monotonic),
        ):
            try:
                is_valid = (
                    not isinstance(value, bool)
                    and math.isfinite(value)
                    and value >= 0
                )
            except TypeError:
                is_valid = False
            if not is_valid:
                raise ValueError(f"{field_name} 必須是非負有限數值")
        if self.user_id is not None and (
            isinstance(self.user_id, bool)
            or not isinstance(self.user_id, int)
            or self.user_id <= 0
        ):
            raise ValueError("user_id 必須是正整數或 None")
        if (self.reason == "accepted") != (self.user_id is not None):
            raise ValueError("只有 accepted 決策可帶 user_id")


class IdentityProvider:
    """Resolve each observation against current app-database binding and status.

    ``resolve`` opens a short-lived read-only connection for each query, so a
    caller's long-running SQLite transaction cannot pin an old account-status
    snapshot. No accepted user is cached between observations.
    """

    def __init__(self, database_path: str | Path, *, max_age_s: float) -> None:
        if not isinstance(database_path, (str, Path)):
            raise TypeError("database_path 必須是 str 或 Path")
        try:
            max_age_is_valid = (
                not isinstance(max_age_s, bool)
                and math.isfinite(max_age_s)
                and max_age_s > 0
            )
        except TypeError:
            max_age_is_valid = False
        if not max_age_is_valid:
            raise ValueError("max_age_s 必須是正的有限秒數")

        self._database_path = Path(database_path).expanduser().resolve(strict=False)
        self.max_age_s = float(max_age_s)

    def resolve(
        self,
        observation: IdentityObservation | None,
        *,
        now_monotonic: float,
    ) -> IdentityDecision:
        """Return the mapped active user only for a current, single known face."""
        try:
            clock_is_valid = (
                not isinstance(now_monotonic, bool)
                and math.isfinite(now_monotonic)
                and now_monotonic >= 0
            )
        except TypeError:
            clock_is_valid = False
        if not clock_is_valid:
            raise ValueError("now_monotonic 必須是非負有限數值")
        if observation is not None and not isinstance(observation, IdentityObservation):
            raise TypeError("observation 必須是 IdentityObservation 或 None")

        if observation is None:
            return self._decision(None, "missing_observation", now_monotonic, now_monotonic)

        observed_at = observation.observed_monotonic
        if isinstance(observed_at, bool):
            return self._decision(
                None, "invalid_observation_time", now_monotonic, now_monotonic
            )
        expires_at = observed_at + self.max_age_s
        if observed_at > now_monotonic:
            return self._decision(None, "future_observation", observed_at, expires_at)
        if now_monotonic - observed_at > self.max_age_s:
            return self._decision(None, "observation_expired", observed_at, expires_at)

        status_reasons = {
            IdentityStatus.UNKNOWN: "unknown_identity",
            IdentityStatus.NO_FACE: "no_face",
            IdentityStatus.MULTIPLE_FACES: "multiple_faces",
            IdentityStatus.CAMERA_ERROR: "camera_error",
        }
        if observation.status is not IdentityStatus.KNOWN:
            reason = status_reasons.get(observation.status, "invalid_observation")
            return self._decision(None, reason, observed_at, expires_at)

        connection: sqlite3.Connection | None = None
        try:
            read_only_uri = f"{self._database_path.as_uri()}?mode=ro"
            connection = sqlite3.connect(read_only_uri, uri=True, timeout=1.0)
            connection.execute("PRAGMA query_only=ON")
            rows = connection.execute(
                "SELECT id, active FROM users WHERE face_person_id = ? LIMIT 2",
                (observation.person_id,),
            ).fetchmany(2)
        except sqlite3.Error:
            return self._decision(None, "database_unavailable", observed_at, expires_at)
        finally:
            if connection is not None:
                connection.close()

        if not rows:
            return self._decision(None, "identity_not_bound", observed_at, expires_at)
        if len(rows) > 1:
            return self._decision(None, "ambiguous_binding", observed_at, expires_at)

        user_id, active = rows[0][0], rows[0][1]
        if active != 1:
            return self._decision(None, "account_disabled", observed_at, expires_at)
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            return self._decision(None, "invalid_binding", observed_at, expires_at)

        return self._decision(user_id, "accepted", observed_at, expires_at)

    @staticmethod
    def _decision(
        user_id: int | None,
        reason: str,
        observed_monotonic: float,
        expires_monotonic: float,
    ) -> IdentityDecision:
        return IdentityDecision(
            user_id=user_id,
            reason=reason,
            observed_monotonic=observed_monotonic,
            expires_monotonic=expires_monotonic,
        )
