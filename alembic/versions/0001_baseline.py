"""Baseline: the schema exactly as Base.metadata.create_all() produced it
before Alembic was introduced (pre-Phase A).

Existing databases created by create_all() are NOT upgraded through this
revision -- they are stamped at it (`alembic stamp 0001`), since every table
already exists. Fresh databases run it normally.

Unnamed constraints (users_pkey, users_username_key, assessments_user_id_fkey,
...) intentionally stay unnamed so Postgres assigns the same default names
create_all() did; 0002 relies on those names.

Revision ID: 0001
Revises:
Create Date: 2026-11-28
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(), nullable=False),
    sa.Column('password_hash', sa.String(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username')
    )
    op.create_table('assessments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('course_code', sa.Text(), nullable=False),
    sa.Column('course_title', sa.Text(), nullable=False),
    sa.Column('semester', sa.Text(), nullable=False),
    sa.Column('academic_year', sa.Text(), nullable=False),
    sa.Column('instructor', sa.Text(), nullable=False),
    sa.Column('total_hours', sa.Numeric(precision=6, scale=2, asdecimal=False), nullable=False),
    sa.Column('exam_term', sa.Text(), nullable=False),
    sa.Column('syllabus_filename', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('extracted_syllabus_outcomes', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('uploaded_tos_raw', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("exam_term IN ('Midterm', 'Final')", name='ck_assessments_exam_term'),
    sa.CheckConstraint("status IN ('draft', 'tos_generated', 'tqs_generated', 'exported')", name='ck_assessments_status'),
    sa.CheckConstraint('total_hours >= 0', name='ck_assessments_total_hours_nonneg'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('bloom_config',
    sa.Column('assessment_id', sa.Integer(), nullable=False),
    sa.Column('remember', sa.Integer(), nullable=False),
    sa.Column('understand', sa.Integer(), nullable=False),
    sa.Column('apply', sa.Integer(), nullable=False),
    sa.Column('analyze', sa.Integer(), nullable=False),
    sa.Column('evaluate', sa.Integer(), nullable=False),
    sa.Column('create', sa.Integer(), nullable=False),
    sa.CheckConstraint('"analyze" BETWEEN 0 AND 100', name='ck_bloom_config_analyze_range'),
    sa.CheckConstraint('"create" BETWEEN 0 AND 100', name='ck_bloom_config_create_range'),
    sa.CheckConstraint('apply BETWEEN 0 AND 100', name='ck_bloom_config_apply_range'),
    sa.CheckConstraint('evaluate BETWEEN 0 AND 100', name='ck_bloom_config_evaluate_range'),
    sa.CheckConstraint('remember + understand + apply + "analyze" + evaluate + "create" = 100', name='ck_bloom_config_sums_to_100'),
    sa.CheckConstraint('remember BETWEEN 0 AND 100', name='ck_bloom_config_remember_range'),
    sa.CheckConstraint('understand BETWEEN 0 AND 100', name='ck_bloom_config_understand_range'),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('assessment_id')
    )
    op.create_table('learning_outcomes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('assessment_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.Text(), nullable=True),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('hours', sa.Numeric(precision=6, scale=2, asdecimal=False), nullable=False),
    sa.Column('sort_order', sa.Integer(), nullable=False),
    sa.CheckConstraint('hours > 0', name='ck_learning_outcomes_hours_positive'),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('assessment_id', 'id', name='uq_learning_outcomes_assessment_id_id'),
    sa.UniqueConstraint('assessment_id', 'sort_order', name='uq_learning_outcomes_assessment_sort_order')
    )
    op.create_table('question_type_cfg',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('assessment_id', sa.Integer(), nullable=False),
    sa.Column('question_type', sa.Text(), nullable=False),
    sa.Column('display_label', sa.Text(), nullable=False),
    sa.Column('item_count', sa.Integer(), nullable=False),
    sa.Column('points_per_item', sa.Numeric(precision=6, scale=2, asdecimal=False), nullable=False),
    sa.CheckConstraint("question_type IN ('mcq','short_answer','essay','problem_solving','drawing_diagram','identification')", name='ck_question_type_cfg_question_type'),
    sa.CheckConstraint('item_count >= 0', name='ck_question_type_cfg_item_count_nonneg'),
    sa.CheckConstraint('points_per_item > 0', name='ck_question_type_cfg_points_positive'),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('assessment_id', 'question_type', name='uq_question_type_cfg_assessment_type')
    )
    op.create_table('tos_slots',
    sa.Column('assessment_id', sa.Integer(), nullable=False),
    sa.Column('slot_id', sa.Text(), nullable=False),
    sa.Column('outcome_id', sa.Integer(), nullable=False),
    sa.Column('outcome_text', sa.Text(), nullable=False),
    sa.Column('bloom_level', sa.Text(), nullable=False),
    sa.Column('question_type', sa.Text(), nullable=False),
    sa.Column('points', sa.Numeric(precision=6, scale=2, asdecimal=False), nullable=False),
    sa.CheckConstraint("bloom_level IN ('Remember','Understand','Apply','Analyze','Evaluate','Create')", name='ck_tos_slots_bloom_level'),
    sa.CheckConstraint("question_type IN ('mcq','short_answer','essay','problem_solving','drawing_diagram','identification')", name='ck_tos_slots_question_type'),
    sa.CheckConstraint('points > 0', name='ck_tos_slots_points_positive'),
    sa.ForeignKeyConstraint(['assessment_id', 'outcome_id'], ['learning_outcomes.assessment_id', 'learning_outcomes.id'], name='fk_tos_slots_outcome'),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('assessment_id', 'slot_id')
    )
    op.create_table('questions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('assessment_id', sa.Integer(), nullable=False),
    sa.Column('slot_id', sa.Text(), nullable=False),
    sa.Column('question_number', sa.Integer(), nullable=False),
    sa.Column('stem', sa.Text(), nullable=False),
    sa.Column('choices', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('correct_answer', sa.Text(), nullable=True),
    sa.Column('answer_key', sa.Text(), nullable=True),
    sa.Column('sample_answer', sa.Text(), nullable=True),
    sa.Column('regenerated', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("correct_answer IN ('A','B','C','D')", name='ck_questions_correct_answer'),
    sa.ForeignKeyConstraint(['assessment_id', 'slot_id'], ['tos_slots.assessment_id', 'tos_slots.slot_id'], name='fk_questions_tos_slot', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('assessment_id', 'question_number', name='uq_questions_assessment_number'),
    sa.UniqueConstraint('assessment_id', 'slot_id', name='uq_questions_assessment_slot')
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('questions')
    op.drop_table('tos_slots')
    op.drop_table('question_type_cfg')
    op.drop_table('learning_outcomes')
    op.drop_table('bloom_config')
    op.drop_table('assessments')
    op.drop_table('users')
