import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from core.config import ADMIN_PASSWORD_HASH, ADMIN_USERNAME, DATABASE_URL, SQL_ECHO

engine = create_engine(DATABASE_URL, echo=SQL_ECHO)
SessionLocal = sessionmaker(bind=engine)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALEMBIC_INI = os.path.join(REPO_ROOT, "alembic.ini")


class Base(DeclarativeBase):
    pass


def alembic_config(url: str | None = None):
    """An Alembic Config pointing at this repo's migrations. `url` overrides
    DATABASE_URL (used by tests); credentials never live in alembic.ini."""
    from alembic.config import Config

    cfg = Config(ALEMBIC_INI)
    cfg.set_main_option("script_location", os.path.join(REPO_ROOT, "alembic"))
    if url:
        cfg.attributes["url"] = url
    return cfg


def _assert_schema_at_head() -> None:
    """Schema provisioning is Alembic's job (start.bat/start.sh run
    `alembic upgrade head` before uvicorn). The app never migrates itself --
    it refuses to start against a database that isn't at head, rather than
    running against a schema its models don't match."""
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    heads = set(ScriptDirectory.from_config(alembic_config()).get_heads())
    with engine.connect() as conn:
        current = set(MigrationContext.configure(conn).get_current_heads())
    if current != heads:
        raise RuntimeError(
            f"Database schema is at revision {sorted(current) or 'none'}, but this code expects "
            f"{sorted(heads)}. Run `alembic upgrade head` from the repo root (start.bat/start.sh "
            "do this automatically). For a database created before Alembic was introduced, see "
            "README: take a backup, then `alembic stamp 0001` once, then `alembic upgrade head`."
        )


def init_db() -> None:
    """Verify the database is reachable and migrated, then seed the bootstrap admin."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as e:
        raise RuntimeError(
            "Could not connect to the database at the configured DATABASE_URL. "
            "Check that PostgreSQL is running and that the host/port/credentials/"
            "database name in your .env are correct."
        ) from e

    import models  # noqa: F401 -- registers model classes on Base.metadata

    _assert_schema_at_head()
    _seed_admin_user()


def _seed_admin_user() -> None:
    """Insert the .env bootstrap admin ONLY if no user with that username
    (case-insensitive) exists. Never overwrites anything -- in particular not
    password_hash, so a password changed in the app survives restarts. If the
    admin is ever locked out, use the break-glass CLI: `python -m scripts.reset_admin`.

    Issued over a raw DBAPI connection rather than through SQLAlchemy's
    Engine/Connection layer, so the statement never passes through
    SQLAlchemy's SQL logging at all -- password_hash can't leak via this
    query regardless of SQL_ECHO.
    """
    raw_conn = engine.raw_connection()
    try:
        with raw_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role)
                VALUES (%s, %s, %s, 'admin')
                ON CONFLICT ((lower(username))) DO NOTHING
                """,
                (ADMIN_USERNAME, ADMIN_PASSWORD_HASH, ADMIN_USERNAME),
            )
        raw_conn.commit()
    finally:
        raw_conn.close()
