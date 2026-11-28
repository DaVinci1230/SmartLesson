"""Configurable branding: system_settings (key PK, value JSONB, updated_by, updated_at).

Seeds the branding defaults. The logo (when uploaded) is stored in this table,
so database backups include it.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("key"),
    )
    op.execute(
        """
        INSERT INTO system_settings (key, value) VALUES
          ('institution_name', '"Holy Child Central Colleges, Inc."'::jsonb),
          ('college_name', '"College of Computer Studies"'::jsonb),
          ('logo', 'null'::jsonb)
        """
    )


def downgrade() -> None:
    op.drop_table("system_settings")
