"""Exam approval workflow (Phase B+): submissions, frozen versions, review
stages, and the immutable action record.

  exam_submissions    one workflow case per assessment (reused on resubmission)
  submission_versions frozen snapshot per submit -- immutable (DB trigger)
  review_stages       one row per reviewer stage of a version, created lazily
                      when the previous stage approves (or on submit)
  review_actions      append-only record of every action (DB trigger) -- this
                      is the "signature": who, as what role, did what, when

  print_requests      custodian hand-off, created when Academic Office
                      confirms & forwards (custodian UI: Phase D)
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from core.database import Base

SUBMISSION_STATUSES = ("in_review", "denied", "approved", "printed", "withdrawn")
# While a submission is in one of these, the assessment can't be edited.
LOCKED_STATUSES = ("in_review", "approved", "printed")
# A new version can only be submitted from one of these.
RESUBMITTABLE_STATUSES = ("withdrawn", "denied")

# Reviewer stages in order. The custodian/print stage is print_requests (Phase D)
# but is a valid current_stage once a submission is approved.
REVIEW_STAGES = ("program_head", "qa_officer", "academic_office")
STAGE_SEQ = {s: i for i, s in enumerate(REVIEW_STAGES, start=1)}
CURRENT_STAGES = REVIEW_STAGES + ("custodian",)
# cancelled: the stage was still pending when the author withdrew the version.
STAGE_STATUSES = ("pending", "on_process", "approved", "denied", "cancelled")
PRINT_STATUSES = ("pending", "on_process", "printed")

# Which stage each reviewer role works (program heads only for their own program).
REVIEWER_STAGE_BY_ROLE = {"program_head": "program_head", "qa_officer": "qa_officer", "academic_office": "academic_office"}
NEXT_STAGE = {"program_head": "qa_officer", "qa_officer": "academic_office", "academic_office": None}
DENY_COMMENT_MIN_LENGTH = 10

REVIEW_ACTIONS = (
    "submit",
    "resubmit",
    "skip",
    "withdraw",
    "claim",
    "release",
    "approve",
    "deny",
    "confirm_copies",
    "mark_printed",
)

SKIP_PROGRAM_HEAD_COMMENT = "skipped: submitter is program head"


def _in(values) -> str:
    return ", ".join(f"'{v}'" for v in values)


class ExamSubmission(Base):
    __tablename__ = "exam_submissions"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in(SUBMISSION_STATUSES)})", name="ck_exam_submissions_status"),
        CheckConstraint(
            f"current_stage IS NULL OR current_stage IN ({_in(CURRENT_STAGES)})",
            name="ck_exam_submissions_current_stage",
        ),
        Index("ix_exam_submissions_assessment_id", "assessment_id"),
        Index("ix_exam_submissions_status_stage", "status", "current_stage"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # RESTRICT: submission history must outlive any attempt to delete the assessment.
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="RESTRICT"), nullable=False)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # Snapshot of the submitter's program at submission time: routes the
    # program_head stage to that program's head.
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="RESTRICT"), nullable=False)
    current_version_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("submission_versions.id", use_alter=True, name="fk_exam_submissions_current_version"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    current_stage: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SubmissionVersion(Base):
    """Frozen. A trigger (migration 0003) rejects every UPDATE and DELETE."""

    __tablename__ = "submission_versions"
    __table_args__ = (
        UniqueConstraint("submission_id", "version_no", name="uq_submission_versions_submission_version"),
        CheckConstraint("version_no > 0", name="ck_submission_versions_version_no_positive"),
        CheckConstraint("copies_requested > 0", name="ck_submission_versions_copies_positive"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_submission_versions_content_hash_sha256"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("exam_submissions.id"), nullable=False)
    version_no: Mapped[int] = mapped_column(nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    copies_requested: Mapped[int] = mapped_column(nullable=False)
    faculty_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReviewStage(Base):
    __tablename__ = "review_stages"
    __table_args__ = (
        UniqueConstraint("version_id", "stage", name="uq_review_stages_version_stage"),
        CheckConstraint(f"stage IN ({_in(REVIEW_STAGES)})", name="ck_review_stages_stage"),
        CheckConstraint(
            " OR ".join(f"(stage = '{s}' AND seq = {n})" for s, n in STAGE_SEQ.items()),
            name="ck_review_stages_stage_seq",
        ),
        CheckConstraint(f"status IN ({_in(STAGE_STATUSES)})", name="ck_review_stages_status"),
        CheckConstraint(
            "copies_confirmed IS NULL OR copies_confirmed > 0", name="ck_review_stages_copies_confirmed_positive"
        ),
        Index("ix_review_stages_stage_status", "stage", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("submission_versions.id"), nullable=False)
    stage: Mapped[str] = mapped_column(Text, nullable=False)
    seq: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    claimed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    acted_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    acted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    copies_confirmed: Mapped[Optional[int]] = mapped_column(nullable=True)


class ReviewAction(Base):
    """Append-only. A trigger (migration 0003) rejects every UPDATE and DELETE.
    Visible to workflow participants (comments may quote exam content) --
    unlike audit_log, which administrators read."""

    __tablename__ = "review_actions"
    __table_args__ = (
        CheckConstraint(f"action IN ({_in(REVIEW_ACTIONS)})", name="ck_review_actions_action"),
        CheckConstraint(
            f"stage IS NULL OR stage IN ({_in(CURRENT_STAGES)})", name="ck_review_actions_stage"
        ),
        Index("ix_review_actions_submission_id", "submission_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("exam_submissions.id"), nullable=False)
    version_id: Mapped[Optional[int]] = mapped_column(ForeignKey("submission_versions.id"), nullable=True)
    stage: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_role: Mapped[str] = mapped_column(Text, nullable=False)  # role at the time of the action
    action: Mapped[str] = mapped_column(Text, nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    to_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PrintRequest(Base):
    """One per approved version: the custodian's work item (Phase D acts on it)."""

    __tablename__ = "print_requests"
    __table_args__ = (
        UniqueConstraint("version_id", name="uq_print_requests_version"),
        CheckConstraint(f"status IN ({_in(PRINT_STATUSES)})", name="ck_print_requests_status"),
        CheckConstraint("copies > 0", name="ck_print_requests_copies_positive"),
        Index("ix_print_requests_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("submission_versions.id"), nullable=False)
    copies: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    claimed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    printed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    printed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
