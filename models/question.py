from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKeyConstraint, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from core.database import Base


class Question(Base):
    """Generated question text/answer for one TOS slot. bloom_level, question_type,
    and points intentionally live only on tos_slots (3NF) -- Phase 2b's mappers
    join through (assessment_id, slot_id) to recover them for the API response,
    which keeps the response shape unchanged.
    """

    __tablename__ = "questions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "slot_id"],
            ["tos_slots.assessment_id", "tos_slots.slot_id"],
            ondelete="CASCADE",
            name="fk_questions_tos_slot",
        ),
        UniqueConstraint("assessment_id", "slot_id", name="uq_questions_assessment_slot"),
        UniqueConstraint("assessment_id", "question_number", name="uq_questions_assessment_number"),
        CheckConstraint("correct_answer IN ('A','B','C','D')", name="ck_questions_correct_answer"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(nullable=False)
    slot_id: Mapped[str] = mapped_column(Text, nullable=False)
    question_number: Mapped[int] = mapped_column(nullable=False)
    stem: Mapped[str] = mapped_column(Text, nullable=False)
    choices: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    correct_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    answer_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sample_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    regenerated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
