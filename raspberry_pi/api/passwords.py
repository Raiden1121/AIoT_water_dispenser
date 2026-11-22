"""Argon2id password hashing helpers."""
from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError


_PASSWORD_HASHER = PasswordHasher()


def hash_password(plain: str) -> str:
    """Return an encoded Argon2id hash for a non-empty UTF-8 password."""
    if not isinstance(plain, str) or not plain:
        raise ValueError("密碼必須是非空文字")
    return _PASSWORD_HASHER.hash(plain)


def verify_password(encoded_hash: str, plain: str) -> bool:
    """Return whether the password matches; malformed hashes fail closed."""
    if (
        not isinstance(encoded_hash, str)
        or not encoded_hash
        or not isinstance(plain, str)
        or not plain
    ):
        return False
    try:
        return _PASSWORD_HASHER.verify(encoded_hash, plain)
    except (VerificationError, InvalidHashError, TypeError, ValueError):
        return False
