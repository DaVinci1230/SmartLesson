import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

import core.config as config_module
import core.database as database_module  # importing this triggers core.config's load_dotenv()
from core.config import DATABASE_URL, SQL_ECHO

# Force the mock AI provider for the whole test session, regardless of
# whatever AI_PROVIDER is set to in .env (e.g. "ollama" for everyday local
# dev) -- tests must never hit a real network/model. Safe at any point
# before the first AI call because services/ai_provider.py reads
# core.config.AI_PROVIDER as a module attribute, not via a frozen import.
config_module.AI_PROVIDER = "mock"

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is not set in .env. Tests must run against a dedicated "
        "database (e.g. postgresql+psycopg2://user:pass@localhost:5432/smartlesson_test), "
        "never against DATABASE_URL (the main smartlesson database)."
    )
if TEST_DATABASE_URL == DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL must be different from DATABASE_URL -- refusing to run tests against it.")

_test_engine = create_engine(TEST_DATABASE_URL, echo=SQL_ECHO)
_TestSessionLocal = sessionmaker(bind=_test_engine)

# Point the whole app at the test database before anything imports api.main/api.deps.
# Safe regardless of import order: api/deps.py's get_db() and core.database's
# init_db()/seed look up `SessionLocal`/`engine` as module attributes at call time.
database_module.engine = _test_engine
database_module.SessionLocal = _TestSessionLocal

from api.main import app  # noqa: E402
from api.security import hash_password  # noqa: E402
from models.program import Program  # noqa: E402
from models.user import User  # noqa: E402

# One known password for every user the tests create (meets the 10-char policy).
TEST_PASSWORD = "pytest-Passw0rd!"


def alembic_cfg_for(connection=None, url=None):
    cfg = database_module.alembic_config(url=url)
    cfg.attributes["configure_logger"] = False  # don't let alembic.ini reconfigure pytest logging
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _reset_test_database() -> None:
    """Leave the test DB empty: drops leftovers from an interrupted run, or
    from the pre-Alembic create_all() era (tables but no alembic_version)."""
    if inspect(_test_engine).get_table_names():
        md = MetaData()
        md.reflect(bind=_test_engine)
        md.drop_all(bind=_test_engine)
    with _test_engine.begin() as conn:
        conn.execute(text("DROP FUNCTION IF EXISTS audit_log_reject_mutation() CASCADE"))
        conn.execute(text("DROP FUNCTION IF EXISTS reject_mutation() CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS pytest_migrations CASCADE"))


def unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def make_program(code: str | None = None, name: str = "Pytest Program", active: bool = True) -> Program:
    with _TestSessionLocal() as db:
        p = Program(code=(code or unique("P")).upper(), name=name, is_active=active)
        db.add(p)
        db.commit()
        db.refresh(p)
        db.expunge(p)
        return p


def make_user(
    role: str,
    *,
    program_id: int | None = None,
    username: str | None = None,
    must_change_password: bool = False,
    active: bool = True,
) -> User:
    """Creates a user directly in the DB (bypassing the admin API) with
    TEST_PASSWORD. Program-scoped roles get a fresh program unless one is given."""
    if role in ("faculty", "program_head") and program_id is None:
        program_id = make_program().id
    with _TestSessionLocal() as db:
        u = User(
            username=username or unique(f"pytest-{role}"),
            full_name=f"Pytest {role}",
            role=role,
            program_id=program_id,
            password_hash=hash_password(TEST_PASSWORD),
            must_change_password=must_change_password,
            is_active=active,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        db.expunge(u)
        return u


def make_author(role: str = "faculty", *, with_head: bool = True) -> User:
    """A fresh author in a fresh program. Faculty get an active program head in
    that program too (submit is refused without one) unless with_head=False."""
    program = make_program()
    if role == "faculty" and with_head:
        make_user("program_head", program_id=program.id)
    return make_user(role, program_id=program.id)


def login(client: TestClient, username: str, password: str = TEST_PASSWORD) -> dict:
    """Real login through the API; returns request headers for that user."""
    resp = client.post("/api/auth/login", json={"username": username, "password": password}, headers={"Authorization": ""})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture(scope="session")
def client():
    """Session-wide TestClient against a freshly migrated test DB.

    Default Authorization is a real faculty login, so the assessment tests
    exercise the real auth path (no dependency overrides). Tests for other
    roles pass their own `headers=login(...)`.
    """
    from alembic import command

    _reset_test_database()
    command.upgrade(alembic_cfg_for(url=TEST_DATABASE_URL), "head")

    # Entering the TestClient context runs the app lifespan (init_db(): schema
    # check + .env admin seed) against _test_engine.
    with TestClient(app) as c:
        faculty = make_user("faculty", username="pytest-faculty")
        c.headers.update(login(c, faculty.username))
        c.faculty = faculty  # type: ignore[attr-defined]
        yield c

    # Full downgrade with real data present -- exercises every downgrade() step.
    command.downgrade(alembic_cfg_for(url=TEST_DATABASE_URL), "base")
    leftover = [t for t in inspect(_test_engine).get_table_names() if t != "alembic_version"]
    assert leftover == [], f"downgrade to base left tables behind: {leftover}"
    with _test_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    _test_engine.dispose()
