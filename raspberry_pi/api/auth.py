"""Signed browser sessions and database-backed authorization for the API."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Callable, Literal

from fastapi import Depends, HTTPException, Request

from .passwords import verify_password


SESSION_COOKIE_NAME = "aiot_session"
SESSION_SECRET_ENV = "AIOT_SESSION_SECRET"
DEFAULT_SESSION_TTL_SECONDS = 8 * 60 * 60
MAX_SESSION_TTL_SECONDS = 30 * 24 * 60 * 60
_DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$2zuQ4y1s4t0E5xb5G5aeDA$"
    "/9NamPW8HJHCZEEZyQqXqh187BT9xCYLZfdWDYCduqE"
)


class InvalidCredentialsError(Exception):
    """The username, password, or account state did not permit login."""


class InvalidSessionError(Exception):
    """The cookie signature, session record, expiry, or account state is invalid."""


class AuthenticationDatabaseError(Exception):
    """The authorization database could not be read safely."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Minimal current account information; never contains password or face data."""

    id: int
    username: str
    display_name: str
    role: Literal["user", "admin"]

    def public_dict(self) -> dict[str, int | str]:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
        }


@dataclass(frozen=True, slots=True)
class _SessionRecord:
    user_id: int
    expires_at: float


class _InMemorySessionStore:
    """Process-local session index; process restart invalidates all sessions."""

    def __init__(self) -> None:
        self._records: dict[str, _SessionRecord] = {}
        self._lock = threading.RLock()

    def create(self, user_id: int, *, now: float, ttl_seconds: int) -> str:
        with self._lock:
            self._remove_expired(now)
            session_id = secrets.token_urlsafe(32)
            while session_id in self._records:
                session_id = secrets.token_urlsafe(32)
            self._records[session_id] = _SessionRecord(
                user_id=user_id,
                expires_at=now + ttl_seconds,
            )
            return session_id

    def get_user_id(self, session_id: str, *, now: float) -> int | None:
        with self._lock:
            record = self._records.get(session_id)
            if record is None:
                return None
            if now >= record.expires_at:
                self._records.pop(session_id, None)
                return None
            return record.user_id

    def revoke(self, session_id: str) -> None:
        with self._lock:
            self._records.pop(session_id, None)

    def _remove_expired(self, now: float) -> None:
        expired = [
            session_id
            for session_id, record in self._records.items()
            if now >= record.expires_at
        ]
        for session_id in expired:
            self._records.pop(session_id, None)


class Authenticator:
    """Verify credentials and resolve a signed, revocable session on each request."""

    def __init__(
        self,
        database_path: Path,
        session_secret: bytes,
        *,
        session_ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
        monotonic_clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if (
            isinstance(session_ttl_seconds, bool)
            or not isinstance(session_ttl_seconds, int)
            or not 1 <= session_ttl_seconds <= MAX_SESSION_TTL_SECONDS
        ):
            raise ValueError("session_ttl_seconds 必須介於 1 秒與 30 天")
        self._database_path = Path(database_path).expanduser()
        self._session_secret = session_secret
        self._session_ttl_seconds = session_ttl_seconds
        self._monotonic_clock = monotonic_clock
        self._sessions = _InMemorySessionStore()

    @property
    def session_ttl_seconds(self) -> int:
        return self._session_ttl_seconds

    def login(self, username: str, password: str) -> tuple[AuthenticatedUser, str]:
        row = self._load_user_by_username(username.strip())
        encoded_hash = row["password_hash"] if row is not None else _DUMMY_PASSWORD_HASH
        password_matches = verify_password(encoded_hash, password)
        if row is None or row["active"] != 1 or not password_matches:
            raise InvalidCredentialsError

        user = self._to_user(row)
        session_id = self._sessions.create(
            user.id,
            now=self._monotonic_clock(),
            ttl_seconds=self._session_ttl_seconds,
        )
        return user, self._sign_session_id(session_id)

    def resolve(self, signed_session_id: str | None) -> AuthenticatedUser:
        session_id = self._verify_session_id(signed_session_id)
        if session_id is None:
            raise InvalidSessionError

        user_id = self._sessions.get_user_id(
            session_id,
            now=self._monotonic_clock(),
        )
        if user_id is None:
            raise InvalidSessionError

        row = self._load_user_by_id(user_id)
        if row is None or row["active"] != 1:
            self._sessions.revoke(session_id)
            raise InvalidSessionError
        return self._to_user(row)

    def revoke(self, signed_session_id: str | None) -> bool:
        session_id = self._verify_session_id(signed_session_id)
        if session_id is None:
            return False
        self._sessions.revoke(session_id)
        return True

    def _sign_session_id(self, session_id: str) -> str:
        signature = hmac.new(
            self._session_secret,
            session_id.encode("ascii"),
            hashlib.sha256,
        ).digest()
        encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
        return f"{session_id}.{encoded_signature}"

    def _verify_session_id(self, token: str | None) -> str | None:
        if not isinstance(token, str) or token.count(".") != 1:
            return None
        session_id, encoded_signature = token.split(".", 1)
        if (
            not session_id
            or not encoded_signature
            or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for character in session_id)
        ):
            return None
        try:
            signature = base64.urlsafe_b64decode(
                encoded_signature + "=" * (-len(encoded_signature) % 4)
            )
        except (ValueError, base64.binascii.Error):
            return None
        canonical_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
        expected = hmac.new(
            self._session_secret,
            session_id.encode("ascii", errors="ignore"),
            hashlib.sha256,
        ).digest()
        if (
            canonical_signature != encoded_signature
            or len(signature) != hashlib.sha256().digest_size
            or not hmac.compare_digest(expected, signature)
        ):
            return None
        return session_id

    def _load_user_by_username(self, username: str) -> sqlite3.Row | None:
        return self._query_user(
            "SELECT id, username, display_name, password_hash, role, active "
            "FROM users WHERE username = ?",
            (username,),
        )

    def _load_user_by_id(self, user_id: int) -> sqlite3.Row | None:
        return self._query_user(
            "SELECT id, username, display_name, role, active "
            "FROM users WHERE id = ?",
            (user_id,),
        )

    def _query_user(self, query: str, parameters: tuple[object, ...]) -> sqlite3.Row | None:
        database_uri = f"{self._database_path.resolve().as_uri()}?mode=ro"
        connection: sqlite3.Connection | None = None
        try:
            connection = sqlite3.connect(database_uri, uri=True, timeout=1.0)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only=ON")
            return connection.execute(query, parameters).fetchone()
        except (OSError, sqlite3.Error) as exc:
            raise AuthenticationDatabaseError from exc
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _to_user(row: sqlite3.Row) -> AuthenticatedUser:
        role = row["role"]
        if role not in ("user", "admin"):
            raise AuthenticationDatabaseError("資料庫包含無效角色")
        return AuthenticatedUser(
            id=int(row["id"]),
            username=str(row["username"]),
            display_name=str(row["display_name"]),
            role=role,
        )


def resolve_session_secret(secret: str | bytes | None) -> bytes:
    """Load the local signing key and reject empty or weak application settings."""
    if secret is None:
        secret = os.environ.get(SESSION_SECRET_ENV)
    if isinstance(secret, str):
        secret = secret.encode("utf-8")
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError(f"必須設定至少 32 bytes 的 {SESSION_SECRET_ENV}")
    return secret


def get_current_user(request: Request) -> AuthenticatedUser:
    """Resolve current account and role from SQLite for every protected request."""
    authenticator: Authenticator = request.app.state.authenticator
    try:
        return authenticator.resolve(request.cookies.get(SESSION_COOKIE_NAME))
    except InvalidSessionError as exc:
        raise HTTPException(status_code=401, detail="請先登入") from exc
    except AuthenticationDatabaseError as exc:
        raise HTTPException(status_code=503, detail="身分服務暫時無法使用") from exc


def require_role(required_role: Literal["user", "admin"]):
    """Build a route dependency that authorizes using the freshly loaded DB role."""
    if required_role not in ("user", "admin"):
        raise ValueError("required_role 必須是 user 或 admin")

    def role_dependency(
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if required_role == "admin" and user.role != "admin":
            raise HTTPException(status_code=403, detail="權限不足")
        return user

    return role_dependency
