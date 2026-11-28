"""Request/response models for /api/admin/*. None of these ever carry exam content."""
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from api.schemas import ProgramBrief, Role

# ===================== Programs =====================


class ProgramWrite(BaseModel):
    code: str = Field(..., min_length=1, max_length=20, pattern=r"^\s*[A-Za-z0-9][A-Za-z0-9-]*\s*$")
    name: str = Field(..., min_length=1, max_length=200)

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank")
        return v


class ProgramResponse(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool
    active_user_count: int
    program_head: Optional[str] = None  # full name of the active program head, if any
    created_at: datetime
    updated_at: datetime


# ===================== Users =====================


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")
    full_name: str = Field(..., min_length=1, max_length=200)
    role: Role
    program_id: Optional[int] = None

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Full name must not be blank")
        return v


class UserUpdate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=200)
    role: Role
    program_id: Optional[int] = None

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Full name must not be blank")
        return v


class UserResponse(BaseModel):
    id: int
    username: str
    full_name: str
    role: Role
    program: Optional[ProgramBrief] = None
    is_active: bool
    must_change_password: bool
    locked_until: Optional[datetime] = None  # only set while the lock is still in force
    last_login_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class UserWithTemporaryPassword(BaseModel):
    """Returned only by create and reset-password. The temporary password is
    not stored anywhere in plaintext and cannot be retrieved again."""

    user: UserResponse
    temporary_password: str


# ===================== Audit log / summary =====================


class AuditLogEntry(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_id: Optional[int] = None
    actor_username: Optional[str] = None
    entity: Optional[str] = None
    entity_id: Optional[int] = None
    details: dict[str, Any]
    ip_address: Optional[str] = None


class AuditLogPage(BaseModel):
    items: list[AuditLogEntry]
    total: int
    page: int
    page_size: int


class AdminSummary(BaseModel):
    users_by_role: dict[str, int]
    active_users: int
    inactive_users: int
    locked_users: int
    pending_password_change: int
    programs_active: int
    programs_inactive: int
    programs_without_head: list[str]
    # Workflow health -- counts only, never exam content.
    waiting_over_3_days: int  # at a review stage or awaiting print for more than 3 days
    open_claims: int  # review + print claims currently held
