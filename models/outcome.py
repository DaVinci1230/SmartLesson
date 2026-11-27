from typing import Optional

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base


class LearningOutcome(Base):
    __tablename__ = "learning_outcomes"
    __table_args__ = (
        # Lets tos_slots hold a composite FK (assessment_id, outcome_id) -> here,
        # since a bare PK on `id` alone isn't enough for that composite reference.
        UniqueConstraint("assessment_id", "id", name="uq_learning_outcomes_assessment_id_id"),
        UniqueConstraint("assessment_id", "sort_order", name="uq_learning_outcomes_assessment_sort_order"),
        CheckConstraint("hours > 0", name="ck_learning_outcomes_hours_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    hours: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False)
    sort_order: Mapped[int] = mapped_column(nullable=False)
