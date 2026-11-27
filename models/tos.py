from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base


class TosSlot(Base):
    """One generated TOS slot. slot_id (e.g. "slot-0001") is only unique within
    its own assessment -- the generator restarts numbering at 1 on every TOS
    regenerate -- so the primary key is the composite (assessment_id, slot_id),
    not slot_id alone.
    """

    __tablename__ = "tos_slots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "outcome_id"],
            ["learning_outcomes.assessment_id", "learning_outcomes.id"],
            name="fk_tos_slots_outcome",
            # Default NO ACTION (not RESTRICT): an assessment delete cascades to both
            # learning_outcomes and tos_slots in the same statement, and NO ACTION's
            # end-of-statement check passes once both sides are gone; RESTRICT would
            # reject the cascade instead.
        ),
        CheckConstraint(
            "bloom_level IN ('Remember','Understand','Apply','Analyze','Evaluate','Create')",
            name="ck_tos_slots_bloom_level",
        ),
        CheckConstraint(
            "question_type IN ('mcq','short_answer','essay','problem_solving','drawing_diagram','identification')",
            name="ck_tos_slots_question_type",
        ),
        CheckConstraint("points > 0", name="ck_tos_slots_points_positive"),
    )

    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True
    )
    slot_id: Mapped[str] = mapped_column(Text, primary_key=True)
    outcome_id: Mapped[int] = mapped_column(nullable=False)
    # Denormalized snapshot of the outcome's text at TOS-generation time, so a
    # slot's displayed outcome doesn't silently change if the outcome is edited
    # later (mirrors how the in-memory `assigned_slots` shape already works).
    outcome_text: Mapped[str] = mapped_column(Text, nullable=False)
    bloom_level: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(Text, nullable=False)
    points: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False)
