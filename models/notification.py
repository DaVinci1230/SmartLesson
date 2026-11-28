from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from core.database import Base

NOTIFICATION_TYPES = (
    "review_waiting",  # an exam arrived at your stage (submitted / resubmitted / forwarded)
    "claimed",  # (to faculty) a reviewer started on your exam
    "approved",  # (to faculty) a stage approved and forwarded your exam
    "denied",  # (to faculty) your exam was returned for revision
    "forwarded_to_print",  # (to faculty) Academic Office confirmed & forwarded to print
    "print_waiting",  # (to custodians) a new print job
    "printed",  # (to faculty) your exam was printed
    "claim_released",  # (to the stage's users) an admin released a held claim
)


class Notification(Base):
    """In-app notification. title/body never contain exam content (no
    questions, answers, outcomes, comments or notes) -- only course code,
    version, stage and role names. The link is derived at read time."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "type IN (" + ", ".join(f"'{t}'" for t in NOTIFICATION_TYPES) + ")", name="ck_notifications_type"
        ),
        Index("ix_notifications_recipient_read", "recipient_id", "read_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    submission_id: Mapped[Optional[int]] = mapped_column(ForeignKey("exam_submissions.id"), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
