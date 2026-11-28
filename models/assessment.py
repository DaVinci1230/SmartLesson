from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from core.database import Base


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint("exam_term IN ('Midterm', 'Final')", name="ck_assessments_exam_term"),
        CheckConstraint(
            "status IN ('draft', 'tos_generated', 'tqs_generated', 'exported')",
            name="ck_assessments_status",
        ),
        CheckConstraint("total_hours >= 0", name="ck_assessments_total_hours_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    course_code: Mapped[str] = mapped_column(Text, nullable=False, default="")
    course_title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    semester: Mapped[str] = mapped_column(Text, nullable=False, default="")
    academic_year: Mapped[str] = mapped_column(Text, nullable=False, default="")
    instructor: Mapped[str] = mapped_column(Text, nullable=False, default="")
    total_hours: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False, default=0)
    exam_term: Mapped[str] = mapped_column(Text, nullable=False, default="Midterm")
    syllabus_filename: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="draft")

    # Staging-only data with no normalized home yet (see Phase 1 audit, items 5/6):
    # extracted_syllabus_outcomes is never consumed past its own GET today, and
    # uploaded_tos_raw only ever feeds the validate-preview endpoint.
    extracted_syllabus_outcomes: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    uploaded_tos_raw: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
