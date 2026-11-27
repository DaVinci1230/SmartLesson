from datetime import datetime, timedelta, timezone
from typing import Set, Tuple

import bcrypt
import jwt

from core.config import JWT_SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRE_MINUTES

# Logged-out JWTs can't be reused until they expire on their own. In-memory and
# per-process (same durability as the old per-session store it was split off
# from) -- a restart clears it, which just means a logged-out token becomes
# valid again until it naturally expires. Not persisted to Postgres: this is
# revocation bookkeeping, not assessment data.
_REVOKED_SESSIONS: Set[str] = set()


def revoke_session(session_id: str) -> None:
    """Called on logout: invalidates the session id."""
    _REVOKED_SESSIONS.add(session_id)


def is_revoked(session_id: str) -> bool:
    return session_id in _REVOKED_SESSIONS


def verify_password(password: str, password_hash: str) -> bool:
    """bcrypt-verify a plaintext password against a stored hash. Fails closed on any error."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(username: str, session_id: str) -> Tuple[str, datetime, datetime]:
    """Returns (token, issued_at, expires_at)."""
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": username,
        "sid": session_id,
        "iat": issued_at,
        "exp": expires_at,
    }
    token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return token, issued_at, expires_at


def decode_access_token(token: str) -> dict:
    """Raises jwt.ExpiredSignatureError / jwt.PyJWTError on invalid or expired tokens."""
    return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
