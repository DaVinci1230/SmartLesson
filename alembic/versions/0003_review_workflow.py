"""Phase B: review workflow -- exam_submissions, submission_versions (frozen),
review_stages, review_actions (append-only).

Immutability is enforced in the database, not just the app:
  submission_versions -- UPDATE / DELETE / TRUNCATE rejected (a submitted version is frozen)
  review_actions      -- UPDATE / DELETE / TRUNCATE rejected (the action record is permanent)
DROP TABLE (downgrade) is unaffected.

print_requests (Phase D) and notifications (Phase E) come in their own revisions.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('exam_submissions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('assessment_id', sa.Integer(), nullable=False),
    sa.Column('faculty_id', sa.Integer(), nullable=False),
    sa.Column('program_id', sa.Integer(), nullable=False),
    sa.Column('current_version_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('current_stage', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("current_stage IS NULL OR current_stage IN ('program_head', 'qa_officer', 'academic_office', 'custodian')", name='ck_exam_submissions_current_stage'),
    sa.CheckConstraint("status IN ('in_review', 'denied', 'approved', 'printed', 'withdrawn')", name='ck_exam_submissions_status'),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['faculty_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['program_id'], ['programs.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_exam_submissions_assessment_id', 'exam_submissions', ['assessment_id'], unique=False)
    op.create_index('ix_exam_submissions_status_stage', 'exam_submissions', ['status', 'current_stage'], unique=False)
    op.create_table('submission_versions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('submission_id', sa.Integer(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('content_hash', sa.Text(), nullable=False),
    sa.Column('copies_requested', sa.Integer(), nullable=False),
    sa.Column('faculty_note', sa.Text(), nullable=True),
    sa.Column('submitted_by', sa.Integer(), nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name='ck_submission_versions_content_hash_sha256'),
    sa.CheckConstraint('copies_requested > 0', name='ck_submission_versions_copies_positive'),
    sa.CheckConstraint('version_no > 0', name='ck_submission_versions_version_no_positive'),
    sa.ForeignKeyConstraint(['submission_id'], ['exam_submissions.id'], ),
    sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('submission_id', 'version_no', name='uq_submission_versions_submission_version')
    )
    op.create_table('review_actions',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('submission_id', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=True),
    sa.Column('stage', sa.Text(), nullable=True),
    sa.Column('actor_id', sa.Integer(), nullable=False),
    sa.Column('actor_role', sa.Text(), nullable=False),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('from_status', sa.Text(), nullable=True),
    sa.Column('to_status', sa.Text(), nullable=True),
    sa.Column('comment', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('submit', 'resubmit', 'skip', 'withdraw', 'claim', 'release', 'approve', 'deny', 'confirm_copies', 'mark_printed')", name='ck_review_actions_action'),
    sa.CheckConstraint("stage IS NULL OR stage IN ('program_head', 'qa_officer', 'academic_office', 'custodian')", name='ck_review_actions_stage'),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['submission_id'], ['exam_submissions.id'], ),
    sa.ForeignKeyConstraint(['version_id'], ['submission_versions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_review_actions_submission_id', 'review_actions', ['submission_id', 'id'], unique=False)
    op.create_table('review_stages',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=False),
    sa.Column('stage', sa.Text(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('claimed_by', sa.Integer(), nullable=True),
    sa.Column('acted_by', sa.Integer(), nullable=True),
    sa.Column('acted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('comment', sa.Text(), nullable=True),
    sa.Column('copies_confirmed', sa.Integer(), nullable=True),
    sa.CheckConstraint("(stage = 'program_head' AND seq = 1) OR (stage = 'qa_officer' AND seq = 2) OR (stage = 'academic_office' AND seq = 3)", name='ck_review_stages_stage_seq'),
    sa.CheckConstraint("stage IN ('program_head', 'qa_officer', 'academic_office')", name='ck_review_stages_stage'),
    sa.CheckConstraint("status IN ('pending', 'on_process', 'approved', 'denied')", name='ck_review_stages_status'),
    sa.CheckConstraint('copies_confirmed IS NULL OR copies_confirmed > 0', name='ck_review_stages_copies_confirmed_positive'),
    sa.ForeignKeyConstraint(['acted_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['claimed_by'], ['users.id'], ),
    sa.ForeignKeyConstraint(['version_id'], ['submission_versions.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('version_id', 'stage', name='uq_review_stages_version_stage')
    )
    op.create_index('ix_review_stages_stage_status', 'review_stages', ['stage', 'status'], unique=False)

    # Circular reference (submission -> its current version): added once both tables exist.
    op.create_foreign_key(
        'fk_exam_submissions_current_version', 'exam_submissions', 'submission_versions',
        ['current_version_id'], ['id'],
    )

    op.execute(
        """
        CREATE FUNCTION reject_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is immutable: % is not allowed', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    for table in ("submission_versions", "review_actions"):
        op.execute(
            f"CREATE TRIGGER {table}_no_update_delete BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_mutation()"
        )
        op.execute(
            f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION reject_mutation()"
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_exam_submissions_current_version', 'exam_submissions', type_='foreignkey')
    op.drop_index('ix_review_stages_stage_status', table_name='review_stages')
    op.drop_table('review_stages')
    op.drop_index('ix_review_actions_submission_id', table_name='review_actions')
    op.drop_table('review_actions')
    op.drop_table('submission_versions')
    op.drop_index('ix_exam_submissions_status_stage', table_name='exam_submissions')
    op.drop_index('ix_exam_submissions_assessment_id', table_name='exam_submissions')
    op.drop_table('exam_submissions')
    op.execute("DROP FUNCTION IF EXISTS reject_mutation()")
