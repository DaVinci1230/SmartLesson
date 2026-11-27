from datetime import datetime, timezone
from typing import Generator

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from core.config import GEMINI_API_KEY
from core import database as _database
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


# ===================== Phase 2b: DB-backed assessments (additive) =====================
# Everything below is new and only used by the /api/assessments/... routes. None of
# the dependencies above are touched, so every existing /api/... route is unaffected.


def get_db() -> Generator[Session, None, None]:
    # Looked up as a module attribute (not `from core.database import SessionLocal`)
    # so tests can point core.database.SessionLocal at a separate test database
    # before the app ever runs, regardless of import order.
    db = _database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_db_user(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Maps the JWT's username to its `users` row. Only called by /api/assessments/...
    routes -- the legacy /api/... routes never touch the database."""
    from models.user import User

    user = db.query(User).filter(User.username == auth.username).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user has no matching database row",
        )
    return user


def get_assessment(
    assessment_id: int,
    user=Depends(get_current_db_user),
    db: Session = Depends(get_db),
):
    """404s if the assessment doesn't exist or isn't owned by the current user --
    deliberately the same status for both, so ownership can't be probed."""
    from models.assessment import Assessment

    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    return assessment
