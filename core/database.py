from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from core.config import ADMIN_PASSWORD_HASH, ADMIN_USERNAME, DATABASE_URL, SQL_ECHO

engine = create_engine(DATABASE_URL, echo=SQL_ECHO)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Verify the configured database is reachable, then create any tables
    declared on Base that don't exist yet. No Alembic migrations yet -- this
    is the whole schema-provisioning story until the schema stabilizes.
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as e:
        raise RuntimeError(
            "Could not connect to the database at the configured DATABASE_URL. "
            "Check that PostgreSQL is running and that the host/port/credentials/"
            "database name in your .env are correct."
        ) from e

    import models  # noqa: F401 -- registers model classes on Base.metadata before create_all()
    Base.metadata.create_all(bind=engine)

    _seed_admin_user()


def _seed_admin_user() -> None:
    """Idempotent upsert of the .env-configured admin into `users`, purely so
    `assessments.user_id` has a real row to point at. Auth itself is unchanged --
    it still reads ADMIN_USERNAME/ADMIN_PASSWORD_HASH from the environment on
    every login, never from this table.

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
                INSERT INTO users (username, password_hash)
                VALUES (%s, %s)
                ON CONFLICT (username) DO UPDATE SET password_hash = EXCLUDED.password_hash
                """,
                (ADMIN_USERNAME, ADMIN_PASSWORD_HASH),
            )
        raw_conn.commit()
    finally:
        raw_conn.close()
