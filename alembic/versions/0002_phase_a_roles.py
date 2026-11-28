"""Phase A: programs, user roles/lifecycle/lockout, audit_log, assessments FK -> RESTRICT.

Existing users (the .env bootstrap admin) are backfilled as role='admin',
full_name=username. Existing assessments are NOT touched here -- reassigning
them from the admin to a faculty account is a separate, explicit step
(scripts/reassign_assessments.py).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROLES = ("admin", "faculty", "program_head", "qa_officer", "academic_office", "custodian")
_ROLE_LIST_SQL = ", ".join(f"'{r}'" for r in ROLES)


def upgrade() -> None:
    # --- programs -------------------------------------------------------------
    op.create_table(
        "programs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("code = upper(code)", name="ck_programs_code_upper"),
        sa.CheckConstraint("length(trim(code)) > 0", name="ck_programs_code_nonempty"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_programs_code"),
    )

    # --- users: new columns (nullable first where a backfill is needed) -------
    op.add_column("users", sa.Column("full_name", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("role", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("program_id", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False))
    op.add_column(
        "users", sa.Column("must_change_password", sa.Boolean(), server_default=sa.text("false"), nullable=False)
    )
    op.add_column("users", sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False))
    op.add_column("users", sa.Column("failed_login_count", sa.Integer(), server_default=sa.text("0"), nullable=False))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    # Every pre-Phase-A user is the .env bootstrap admin.
    op.execute("UPDATE users SET full_name = username WHERE full_name IS NULL")
    op.execute("UPDATE users SET role = 'admin' WHERE role IS NULL")
    op.alter_column("users", "full_name", nullable=False)
    op.alter_column("users", "role", nullable=False)

    op.create_foreign_key(
        "users_program_id_fkey", "users", "programs", ["program_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_check_constraint("ck_users_role", "users", f"role IN ({_ROLE_LIST_SQL})")
    op.create_check_constraint(
        "ck_users_program_by_role",
        "users",
        "(role IN ('faculty', 'program_head')) = (program_id IS NOT NULL)",
    )
    op.create_check_constraint("ck_users_failed_login_count_nonneg", "users", "failed_login_count >= 0")

    # Case-insensitive username uniqueness replaces the plain unique constraint.
    # (Fails loudly here if existing rows already collide case-insensitively.)
    op.create_index("uq_users_username_lower", "users", [sa.text("lower(username)")], unique=True)
    op.drop_constraint("users_username_key", "users", type_="unique")

    op.create_index(
        "uq_users_one_active_program_head",
        "users",
        ["program_id"],
        unique=True,
        postgresql_where=sa.text("role = 'program_head' AND is_active"),
    )

    # --- assessments.user_id: CASCADE -> RESTRICT -----------------------------
    # Deleting a user must never silently delete their exams (or, from Phase B,
    # their approval history). Users are deactivated instead.
    op.drop_constraint("assessments_user_id_fkey", "assessments", type_="foreignkey")
    op.create_foreign_key(
        "assessments_user_id_fkey", "assessments", "users", ["user_id"], ["id"], ondelete="RESTRICT"
    )

    # --- audit_log ------------------------------------------------------------
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity", sa.Text(), nullable=True),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_log_created_at", "audit_log", ["created_at"])
    op.create_index("ix_audit_log_user_id_created_at", "audit_log", ["user_id", "created_at"])
    op.create_index("ix_audit_log_entity", "audit_log", ["entity", "entity_id"])

    # Immutability: reject UPDATE / DELETE (row-level) and TRUNCATE (statement-level).
    # DROP TABLE (downgrade) is unaffected.
    op.execute(
        """
        CREATE FUNCTION audit_log_reject_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log is append-only: % is not allowed', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_log_no_update_delete
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION audit_log_reject_mutation()
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_log_no_truncate
        BEFORE TRUNCATE ON audit_log
        FOR EACH STATEMENT EXECUTE FUNCTION audit_log_reject_mutation()
        """
    )


def downgrade() -> None:
    op.drop_table("audit_log")  # drops its triggers with it
    op.execute("DROP FUNCTION IF EXISTS audit_log_reject_mutation()")

    op.drop_constraint("assessments_user_id_fkey", "assessments", type_="foreignkey")
    op.create_foreign_key(
        "assessments_user_id_fkey", "assessments", "users", ["user_id"], ["id"], ondelete="CASCADE"
    )

    op.drop_index("uq_users_one_active_program_head", table_name="users")
    op.create_unique_constraint("users_username_key", "users", ["username"])
    op.drop_index("uq_users_username_lower", table_name="users")
    op.drop_constraint("ck_users_failed_login_count_nonneg", "users", type_="check")
    op.drop_constraint("ck_users_program_by_role", "users", type_="check")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_constraint("users_program_id_fkey", "users", type_="foreignkey")
    for col in (
        "updated_at",
        "last_login_at",
        "locked_until",
        "failed_login_count",
        "token_version",
        "must_change_password",
        "is_active",
        "program_id",
        "role",
        "full_name",
    ):
        op.drop_column("users", col)

    op.drop_table("programs")
