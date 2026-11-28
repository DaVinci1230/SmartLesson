from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from core.database import Base

if TYPE_CHECKING:
    from models.program import Program

ROLES = ("admin", "faculty", "program_head", "qa_officer", "academic_office", "custodian")
# Roles that belong to exactly one program (all others must have program_id NULL).
PROGRAM_ROLES = ("faculty", "program_head")
# Roles allowed to author assessments (program heads have every faculty capability).
AUTHOR_ROLES = ("faculty", "program_head")

_ROLE_LIST_SQL = ", ".join(f"'{r}'" for r in ROLES)
_PROGRAM_ROLE_LIST_SQL = ", ".join(f"'{r}'" for r in PROGRAM_ROLES)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(f"role IN ({_ROLE_LIST_SQL})", name="ck_users_role"),
        # program_id is required for program-scoped roles and forbidden for all others.
        CheckConstraint(
            f"(role IN ({_PROGRAM_ROLE_LIST_SQL})) = (program_id IS NOT NULL)",
            name="ck_users_program_by_role",
        ),
        CheckConstraint("failed_login_count >= 0", name="ck_users_failed_login_count_nonneg"),
        # Case-insensitive uniqueness: "Alice" and "alice" are the same account.
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
        # At most one ACTIVE program head per program.
        Index(
            "uq_users_one_active_program_head",
            "program_id",
            unique=True,
            postgresql_where=text("role = 'program_head' AND is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(nullable=False)
    password_hash: Mapped[str] = mapped_column(nullable=False)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    program_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # Bumped on password change/reset, deactivation, and role/program change.
    # Every JWT carries the value it was issued with ("ver"); a mismatch is a 401,
    # so old tokens die immediately and survive no restart.
    token_version: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
    failed_login_count: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    program: Mapped[Optional["Program"]] = relationship(lazy="joined")
