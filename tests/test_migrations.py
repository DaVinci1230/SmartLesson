"""Alembic migrations: no model/migration drift, and a full legacy -> head -> base
round trip with pre-Phase-A data, in an isolated schema of the test DB."""
import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from core.database import Base
from tests.conftest import _test_engine, alembic_cfg_for

SCHEMA = "pytest_migrations"


def test_models_match_migrations(client):
    """`alembic upgrade head` must produce exactly what the models declare.
    A failure means a model changed without a migration (or vice versa)."""
    with _test_engine.connect() as conn:
        diff = compare_metadata(
            MigrationContext.configure(conn, opts={"compare_type": True, "compare_server_default": True}),
            Base.metadata,
        )
    assert diff == []


@pytest.fixture
def isolated_engine():
    admin = _test_engine
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    engine = create_engine(os.environ["TEST_DATABASE_URL"], connect_args={"options": f"-csearch_path={SCHEMA}"})
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))


def _run(engine, fn, rev):
    with engine.begin() as conn:
        fn(alembic_cfg_for(connection=conn), rev)


def test_upgrade_preserves_legacy_data_then_downgrades_cleanly(isolated_engine):
    e = isolated_engine
    _run(e, command.upgrade, "0001")
    # Pre-Phase-A shape: a bare admin row owning an assessment (like the real DB).
    with e.begin() as c:
        c.execute(text("INSERT INTO users (username, password_hash) VALUES ('LegacyAdmin', 'hash')"))
        c.execute(text(
            "INSERT INTO assessments (user_id, course_code, course_title, semester, academic_year, instructor,"
            " total_hours, exam_term, status) VALUES (1, 'HC 1', '', '', '', '', 3, 'Midterm', 'tos_generated')"
        ))
        c.execute(text("INSERT INTO learning_outcomes (assessment_id, description, hours, sort_order) VALUES (1, 'LO', 3, 0)"))

    _run(e, command.upgrade, "head")
    with e.connect() as c:
        row = c.execute(text(
            "SELECT username, password_hash, full_name, role, program_id, is_active, must_change_password,"
            " token_version, failed_login_count FROM users"
        )).one()
        assert tuple(row) == ("LegacyAdmin", "hash", "LegacyAdmin", "admin", None, True, False, 0, 0)
        assert c.execute(text("SELECT count(*) FROM assessments WHERE user_id = 1")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM learning_outcomes")).scalar() == 1

    with e.connect() as conn:
        diff = compare_metadata(
            MigrationContext.configure(conn, opts={"compare_type": True, "compare_server_default": True}),
            Base.metadata,
        )
    assert diff == []

    # Constraints are live.
    for stmt, constraint in (
        ("INSERT INTO users (username, password_hash, full_name, role) VALUES ('legacyadmin','x','x','admin')", "uq_users_username_lower"),
        ("INSERT INTO users (username, password_hash, full_name, role) VALUES ('f','x','x','faculty')", "ck_users_program_by_role"),
        ("DELETE FROM users WHERE id = 1", "assessments_user_id_fkey"),
    ):
        with pytest.raises(IntegrityError, match=constraint):
            with e.begin() as c:
                c.execute(text(stmt))

    _run(e, command.downgrade, "0001")
    with e.connect() as c:
        assert "programs" not in inspect(c).get_table_names()
        assert "audit_log" not in inspect(c).get_table_names()
        assert c.execute(text("SELECT username FROM users")).scalar() == "LegacyAdmin"
        assert c.execute(text("SELECT count(*) FROM assessments")).scalar() == 1

    _run(e, command.downgrade, "base")
    with e.connect() as c:
        assert [t for t in inspect(c).get_table_names() if t != "alembic_version"] == []
