from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base


class BloomConfig(Base):
    """1:1 with assessments -- exactly one row per assessment, one column per Bloom level."""

    __tablename__ = "bloom_config"
    __table_args__ = (
        CheckConstraint("remember BETWEEN 0 AND 100", name="ck_bloom_config_remember_range"),
        CheckConstraint("understand BETWEEN 0 AND 100", name="ck_bloom_config_understand_range"),
        CheckConstraint("apply BETWEEN 0 AND 100", name="ck_bloom_config_apply_range"),
        # "analyze" and "create" are reserved Postgres keywords -- unlike real Column
        # references, CheckConstraint's SQL text isn't auto-quoted, so these need
        # explicit double-quotes or Postgres parses them as commands, not identifiers.
        CheckConstraint('"analyze" BETWEEN 0 AND 100', name="ck_bloom_config_analyze_range"),
        CheckConstraint("evaluate BETWEEN 0 AND 100", name="ck_bloom_config_evaluate_range"),
        CheckConstraint('"create" BETWEEN 0 AND 100', name="ck_bloom_config_create_range"),
        CheckConstraint(
            'remember + understand + apply + "analyze" + evaluate + "create" = 100',
            name="ck_bloom_config_sums_to_100",
        ),
    )

    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), primary_key=True
    )
    remember: Mapped[int] = mapped_column(nullable=False)
    understand: Mapped[int] = mapped_column(nullable=False)
    apply: Mapped[int] = mapped_column(nullable=False)
    analyze: Mapped[int] = mapped_column(nullable=False)
    evaluate: Mapped[int] = mapped_column(nullable=False)
    create: Mapped[int] = mapped_column(nullable=False)
