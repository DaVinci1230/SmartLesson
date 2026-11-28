import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from api import audit
from api.deps import Principal, get_db, get_principal
from api.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    MessageResponse,
    ProgramBrief,
    SessionInfo,
    TokenResponse,
)
from api.security import (
    burn_password_check,
    create_access_token,
    hash_password,
    password_policy_error,
    revoke_session,
    verify_password,
)
from core.config import JWT_EXPIRE_MINUTES, LOGIN_LOCKOUT_MINUTES, LOGIN_MAX_FAILURES
from models.user import User

router = APIRouter(prefix="/api/auth", tags=["auth"])

INVALID_CREDENTIALS = "Invalid username or password"


def _issue_token(user: User) -> TokenResponse:
    token, _, _ = create_access_token(
        user_id=user.id, role=user.role, token_version=user.token_version, session_id=str(uuid.uuid4())
    )
    return TokenResponse(
        access_token=token,
        expires_in=JWT_EXPIRE_MINUTES * 60,
        role=user.role,
        must_change_password=user.must_change_password,
    )


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Order of checks is deliberate:
    1. unknown user  -> burn a bcrypt check (same timing), generic 401
    2. locked        -> 423, password not even checked (no guessing while locked)
    3. bad password  -> count it; the Nth consecutive failure locks the account
    4. inactive      -> 403, only revealed to someone who knows the password
    """
    username = body.username.strip()
    now = datetime.now(timezone.utc)
    user = db.query(User).filter(func.lower(User.username) == username.lower()).first()

    def fail(reason: str, *, user_id=None, extra=None):
        audit.record(
            db,
            audit.AUTH_LOGIN_FAILED,
            actor_id=user_id,
            entity="user" if user_id else None,
            entity_id=user_id,
            details={"username": username, "reason": reason, **(extra or {})},
            request=request,
        )
        db.commit()

    if user is None:
        burn_password_check(body.password)
        fail("unknown_user")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)

    if user.locked_until is not None and user.locked_until > now:
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        fail("locked", user_id=user.id)
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Too many failed attempts. This account is locked; try again in about {minutes} minute(s) "
            "or ask an administrator to reset your password.",
        )

    if not verify_password(body.password, user.password_hash):
        user.failed_login_count += 1
        locked = user.failed_login_count >= LOGIN_MAX_FAILURES
        if locked:
            user.locked_until = now + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
            user.failed_login_count = 0
            audit.record(
                db,
                audit.AUTH_LOCKED,
                actor_id=user.id,
                entity="user",
                entity_id=user.id,
                details={"username": user.username, "minutes": LOGIN_LOCKOUT_MINUTES},
                request=request,
            )
        fail("bad_password", user_id=user.id, extra={"locked": locked})
        if locked:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Too many failed attempts. This account is locked for {LOGIN_LOCKOUT_MINUTES} minutes.",
            )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)

    if not user.is_active:
        fail("inactive", user_id=user.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account has been deactivated.")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    audit.record(db, audit.AUTH_LOGIN, actor_id=user.id, entity="user", entity_id=user.id, request=request)
    db.commit()
    return _issue_token(user)


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    revoke_session(principal.session_id)
    audit.record(
        db, audit.AUTH_LOGOUT, actor_id=principal.user.id, entity="user", entity_id=principal.user.id, request=request
    )
    db.commit()
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=SessionInfo)
def me(principal: Principal = Depends(get_principal)):
    u = principal.user
    return SessionInfo(
        id=u.id,
        username=u.username,
        full_name=u.full_name,
        role=u.role,
        program=ProgramBrief.model_validate(u.program) if u.program else None,
        must_change_password=u.must_change_password,
        session_id=principal.session_id,
        issued_at=principal.issued_at,
        expires_at=principal.expires_at,
    )


@router.post("/change-password", response_model=TokenResponse)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    """Allowed even while must_change_password is set (that's the point).
    Returns a fresh token: bumping token_version invalidates every other
    session of this user, including the one that made this call."""
    user = principal.user
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    policy = password_policy_error(body.new_password)
    if policy:
        raise HTTPException(status_code=422, detail=policy)
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(
            status_code=422,
            detail="New password must be different from the current one.",
        )

    was_forced = user.must_change_password
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1
    audit.record(
        db,
        audit.AUTH_PASSWORD_CHANGED,
        actor_id=user.id,
        entity="user",
        entity_id=user.id,
        details={"forced": was_forced},
        request=request,
    )
    db.commit()
    revoke_session(principal.session_id)
    return _issue_token(user)
