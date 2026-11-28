import secrets
from datetime import datetime, timedelta, timezone
from typing import Set, Tuple

import bcrypt
import jwt

from core.config import (
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET_KEY,
    PASSWORD_MAX_BYTES,
    PASSWORD_MIN_LENGTH,
)

# Logged-out session ids. In-memory and per-process: a restart clears it, so a
# logged-out token could become valid again until it expires. That gap is
# bounded by users.token_version, which is persisted and bumped on every
# password change/reset, deactivation and role/program change.
_REVOKED_SESSIONS: Set[str] = set()

# A real bcrypt hash of a random throwaway value. Verifying against it when
# the username doesn't exist keeps login timing the same for unknown users
# and wrong passwords, so usernames can't be enumerated by response time.
_DUMMY_HASH = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt()).decode()

# Temporary passwords: no look-alike characters (0/O, 1/l/I) since an admin
# may read them out to someone.
_TEMP_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
TEMP_PASSWORD_LENGTH = 14


def revoke_session(session_id: str) -> None:
    _REVOKED_SESSIONS.add(session_id)


def is_revoked(session_id: str) -> bool:
    return session_id in _REVOKED_SESSIONS


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """bcrypt-verify a plaintext password against a stored hash. Fails closed on any error."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def burn_password_check(password: str) -> None:
    """Spend the same time as a real verify, for unknown usernames."""
    verify_password(password, _DUMMY_HASH)


def password_policy_error(password: str) -> str | None:
    """Returns a human-readable reason the password is unacceptable, or None."""
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
    if len(password.encode("utf-8")) > PASSWORD_MAX_BYTES:
        return f"Password must be at most {PASSWORD_MAX_BYTES} bytes."
    if password.strip() != password:
        return "Password must not start or end with whitespace."
    return None


def generate_temporary_password() -> str:
    return "".join(secrets.choice(_TEMP_ALPHABET) for _ in range(TEMP_PASSWORD_LENGTH))


def create_access_token(
    user_id: int, role: str, token_version: int, session_id: str
) -> Tuple[str, datetime, datetime]:
    """Returns (token, issued_at, expires_at). `role` is a routing hint for the
    frontend only -- the backend re-reads role from the users row on every request."""
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),  # PyJWT >= 2.10 requires a string subject
        "role": role,
        "ver": token_version,
        "sid": session_id,
        "iat": issued_at,
        "exp": expires_at,
    }
    token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return token, issued_at, expires_at


def decode_access_token(token: str) -> dict:
    """Raises jwt.ExpiredSignatureError / jwt.PyJWTError on invalid or expired tokens."""
    return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
