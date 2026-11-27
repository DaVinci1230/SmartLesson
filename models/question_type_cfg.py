from sqlalchemy import CheckConstraint, ForeignKey, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base

# Stable ids a `question_type` value must normalize to in order to actually
# generate successfully (see services/question_type_service.py's canonical
# alias map) -- not the free-text display labels shown in the wizard.
CANONICAL_QUESTION_TYPES = (
    "mcq",
    "short_answer",
    "essay",
    "problem_solving",
    "drawing_diagram",
    "identification",
)


class QuestionTypeCfg(Base):
    __tablename__ = "question_type_cfg"
    __table_args__ = (
        CheckConstraint(
            "question_type IN ('mcq','short_answer','essay','problem_solving','drawing_diagram','identification')",
            name="ck_question_type_cfg_question_type",
        ),
        CheckConstraint("item_count >= 0", name="ck_question_type_cfg_item_count_nonneg"),
        CheckConstraint("points_per_item > 0", name="ck_question_type_cfg_points_positive"),
        UniqueConstraint("assessment_id", "question_type", name="uq_question_type_cfg_assessment_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    question_type: Mapped[str] = mapped_column(Text, nullable=False)
    display_label: Mapped[str] = mapped_column(Text, nullable=False)
    item_count: Mapped[int] = mapped_column(nullable=False)
    points_per_item: Mapped[float] = mapped_column(Numeric(6, 2, asdecimal=False), nullable=False)
