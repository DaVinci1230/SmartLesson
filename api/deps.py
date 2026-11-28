from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Generator

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from core import database as _database
from core.config import GEMINI_API_KEY
from api.security import decode_access_token, is_revoked
from models.user import AUTHOR_ROLES, ROLES, User

bearer_scheme = HTTPBearer(auto_error=True)

PASSWORD_CHANGE_REQUIRED = "password_change_required"


def get_db() -> Generator[Session, None, None]:
    # Looked up as a module attribute (not `from core.database import SessionLocal`)
    # so tests can point core.database.SessionLocal at a separate test database
    # before the app ever runs, regardless of import order.
    db = _database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


@dataclass
class Principal:
    """The authenticated caller: their (fresh) users row plus this token's session."""

    user: User
    session_id: str
    issued_at: datetime
    expires_at: datetime


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def get_principal(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Principal:
    """Validates the JWT and loads the user row. The DB row is authoritative:
    an inactive user, a stale token_version, or a role that no longer matches
    the token all mean the token is dead (401). Does NOT enforce
    must_change_password -- only /me, /change-password and /logout use this
    directly; everything else goes through get_current_user."""
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Token expired")
    except jwt.PyJWTError:
        raise _unauthorized("Invalid token")

    session_id = payload.get("sid")
    if not session_id or is_revoked(session_id):
        raise _unauthorized("Session has been logged out")

    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        raise _unauthorized("Invalid token")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Account is not active")
    if payload.get("ver") != user.token_version or payload.get("role") != user.role:
        raise _unauthorized("Session is no longer valid. Please log in again.")

    return Principal(
        user=user,
        session_id=session_id,
        issued_at=datetime.fromtimestamp(payload["iat"], tz=timezone.utc),
        expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
    )


def get_current_user(principal: Principal = Depends(get_principal)) -> User:
    """The default auth dependency: an active user who has no pending forced
    password change."""
    if principal.user.must_change_password:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=PASSWORD_CHANGE_REQUIRED)
    return principal.user


def require_roles(*roles: str) -> Callable[..., User]:
    """Dependency factory: 403 unless the current user's role is one of `roles`.

    Use at router level (`APIRouter(dependencies=[Depends(require_roles(...))])`)
    so every route on the router is covered, including ones added later.
    Depends on get_current_user, so FastAPI's per-request dependency cache
    loads the user only once even when routes also take `get_current_user`.
    """
    unknown = set(roles) - set(ROLES)
    if unknown or not roles:
        raise ValueError(f"require_roles: unknown roles {sorted(unknown)}")

    def _dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your role does not have access to this resource",
            )
        return user

    _dependency.__name__ = f"require_roles_{'_'.join(roles)}"
    return _dependency


# Program heads have every faculty capability, including authoring assessments.
require_author = require_roles(*AUTHOR_ROLES)
require_admin = require_roles("admin")


def get_gemini_key() -> str:
    """Server-side only. No request model in this API ever accepts an api_key field."""
    return GEMINI_API_KEY


# ===================== DB-backed assessments =====================


EDIT_LOCKED_DETAIL = "This assessment is under review and cannot be edited."
_READ_METHODS = {"GET", "HEAD", "OPTIONS"}


def is_locked(db: Session, assessment_id: int) -> bool:
    """True while the assessment's submission is in review / approved / printed."""
    from api.submissions import latest_submission
    from models.submission import LOCKED_STATUSES

    sub = latest_submission(db, assessment_id)
    return sub is not None and sub.status in LOCKED_STATUSES


def enforce_edit_lock(
    request: Request,
    user: User = Depends(require_author),
    db: Session = Depends(get_db),
) -> None:
    """Router-level guard on every assessment router (except the submission
    router itself): any non-read request against an assessment that is in
    review / approved / printed gets 409. Reads are untouched.

    Only checks assessments the caller owns -- for anyone else the route's own
    get_assessment answers 404, so the lock can't be used to probe ownership.
    """
    if request.method in _READ_METHODS:
        return
    raw_id = request.path_params.get("assessment_id")
    if raw_id is None:
        return  # e.g. POST /api/assessments (create)
    try:
        assessment_id = int(raw_id)
    except (TypeError, ValueError):
        return  # path validation will answer 422
    from models.assessment import Assessment

    owner_id = db.query(Assessment.user_id).filter(Assessment.id == assessment_id).scalar()
    if owner_id == user.id and is_locked(db, assessment_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=EDIT_LOCKED_DETAIL)


def get_assessment(
    assessment_id: int,
    user: User = Depends(require_author),
    db: Session = Depends(get_db),
):
    """404s if the assessment doesn't exist or isn't owned by the current user --
    deliberately the same status for both, so ownership can't be probed.
    Write routes are additionally guarded by enforce_edit_lock (router level).
    """
    from models.assessment import Assessment

    assessment = db.get(Assessment, assessment_id)
    if assessment is None or assessment.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    return assessment
