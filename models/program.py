from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from core.database import Base


class Program(Base):
    """An academic program (e.g. BSIT). Faculty and program heads belong to exactly one."""

    __tablename__ = "programs"
    __table_args__ = (
        # Codes are stored uppercase, which makes the plain unique constraint
        # case-insensitive in effect ("bsit" can't sneak in beside "BSIT").
        CheckConstraint("code = upper(code)", name="ck_programs_code_upper"),
        CheckConstraint("length(trim(code)) > 0", name="ck_programs_code_nonempty"),
        UniqueConstraint("code", name="uq_programs_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
