import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import core.config as config_module
import core.database as database_module  # importing this triggers core.config's load_dotenv()
from core.config import ADMIN_USERNAME, DATABASE_URL, SQL_ECHO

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
# This is safe regardless of import order because api/deps.py's get_db() looks up
# core.database.SessionLocal as a module attribute at call time, not via a frozen
# `from core.database import SessionLocal` -- so even modules already imported
# elsewhere will see this reassignment the next time they call SessionLocal()/use
# `engine`.
database_module.engine = _test_engine
database_module.SessionLocal = _TestSessionLocal

from api.deps import AuthContext, get_current_auth  # noqa: E402
from api.main import app  # noqa: E402


def _override_auth() -> AuthContext:
    """No real JWT/password needed -- every test request is treated as the
    .env-configured admin, via FastAPI's dependency_overrides."""
    now = datetime.now(timezone.utc)
    return AuthContext(
        username=ADMIN_USERNAME,
        session_id="pytest-session",
        issued_at=now,
        expires_at=now + timedelta(hours=1),
    )


app.dependency_overrides[get_current_auth] = _override_auth


@pytest.fixture(scope="session")
def client():
    # Entering the TestClient context runs the app's lifespan (init_db()), which
    # creates tables and seeds the admin user -- against _test_engine, per the
    # reassignment above. Never touches the main database.
    with TestClient(app) as c:
        yield c
    database_module.Base.metadata.drop_all(bind=_test_engine)
    _test_engine.dispose()
