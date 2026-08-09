import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from core.config import ADMIN_USERNAME, ADMIN_PASSWORD_HASH, JWT_EXPIRE_MINUTES
from api.deps import AuthContext, get_current_auth
from api.schemas import LoginRequest, TokenResponse, SessionInfo, MessageResponse
from api.security import verify_password, create_access_token
from api.store import revoke_session

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest):
    if body.username != ADMIN_USERNAME or not verify_password(body.password, ADMIN_PASSWORD_HASH):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")

    session_id = str(uuid.uuid4())
    token, issued_at, expires_at = create_access_token(username=body.username, session_id=session_id)
    return TokenResponse(
        access_token=token,
        expires_in=JWT_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(auth: AuthContext = Depends(get_current_auth)):
    revoke_session(auth.session_id)
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=SessionInfo)
def me(auth: AuthContext = Depends(get_current_auth)):
    return SessionInfo(
        username=auth.username,
        session_id=auth.session_id,
        issued_at=auth.issued_at,
        expires_at=auth.expires_at,
    )
