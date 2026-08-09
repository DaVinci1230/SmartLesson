from datetime import datetime, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from core.config import GEMINI_API_KEY
from api.security import decode_access_token
from api.store import get_store, is_revoked

bearer_scheme = HTTPBearer(auto_error=True)


class AuthContext:
    def __init__(self, username: str, session_id: str, issued_at: datetime, expires_at: datetime):
        self.username = username
        self.session_id = session_id
        self.issued_at = issued_at
        self.expires_at = expires_at


def get_current_auth(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> AuthContext:
    token = credentials.credentials
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    session_id = payload.get("sid")
    if not session_id or is_revoked(session_id):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been logged out")

    return AuthContext(
        username=payload.get("sub"),
        session_id=session_id,
        issued_at=datetime.fromtimestamp(payload["iat"], tz=timezone.utc),
        expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
    )


def get_session_store(auth: AuthContext = Depends(get_current_auth)) -> dict:
    """The ownership boundary: every route that depends on this can only ever
    reach the store tied to its own validated JWT's session id."""
    return get_store(auth.session_id)


def get_gemini_key() -> str:
    """Server-side only. No request model in this API ever accepts an api_key field."""
    return GEMINI_API_KEY
