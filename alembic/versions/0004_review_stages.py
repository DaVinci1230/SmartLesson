"""Phase C: `cancelled` review-stage status and print_requests.

- review_stages.status gains 'cancelled' (the stage was still pending when the
  author withdrew). Existing data from Phase B is fixed up: every pending stage
  that is no longer live -- its submission isn't in review, or it belongs to a
  superseded version -- becomes cancelled.
- print_requests: the custodian hand-off created when Academic Office confirms
  and forwards (custodian UI is Phase D).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = "status IN ('pending', 'on_process', 'approved', 'denied')"
_NEW = "status IN ('pending', 'on_process', 'approved', 'denied', 'cancelled')"


def upgrade() -> None:
    op.drop_constraint("ck_review_stages_status", "review_stages", type_="check")
    op.create_check_constraint("ck_review_stages_status", "review_stages", _NEW)
    op.execute(
        """
        UPDATE review_stages rs
        SET status = 'cancelled'
        FROM submission_versions v
        JOIN exam_submissions s ON s.id = v.submission_id
        WHERE rs.version_id = v.id
          AND rs.status = 'pending'
          AND (s.status <> 'in_review' OR s.current_version_id IS DISTINCT FROM v.id)
        """
    )

    op.create_table(
        "print_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("copies", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("claimed_by", sa.Integer(), nullable=True),
        sa.Column("printed_by", sa.Integer(), nullable=True),
        sa.Column("printed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint("copies > 0", name="ck_print_requests_copies_positive"),
        sa.CheckConstraint("status IN ('pending', 'on_process', 'printed')", name="ck_print_requests_status"),
        sa.ForeignKeyConstraint(["claimed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["printed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["version_id"], ["submission_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", name="uq_print_requests_version"),
    )
    op.create_index("ix_print_requests_status", "print_requests", ["status"])


def downgrade() -> None:
    op.drop_index("ix_print_requests_status", table_name="print_requests")
    op.drop_table("print_requests")
    op.execute("UPDATE review_stages SET status = 'pending' WHERE status = 'cancelled'")
    op.drop_constraint("ck_review_stages_status", "review_stages", type_="check")
    op.create_check_constraint("ck_review_stages_status", "review_stages", _OLD)
