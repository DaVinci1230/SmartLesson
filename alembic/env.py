"""Alembic environment for SmartLesson.

Database URL resolution, in priority order:
  1. config.attributes["connection"] -- an already-open Connection (tests)
  2. config.attributes["url"]        -- set programmatically (tests / scripts)
  3. `alembic -x url=...`            -- explicit CLI override
  4. core.config.DATABASE_URL         -- the normal path (.env)

alembic.ini deliberately has no sqlalchemy.url, so credentials never live in
a tracked file.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

from core.database import Base  # noqa: E402
import models  # noqa: E402,F401 -- registers every model on Base.metadata

target_metadata = Base.metadata


def _resolve_url() -> str:
    url = config.attributes.get("url") or context.get_x_argument(as_dictionary=True).get("url")
    if url:
        return url
    from core.config import DATABASE_URL

    return DATABASE_URL


def _configure(**kwargs) -> None:
    context.configure(
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        **kwargs,
    )


def run_migrations_offline() -> None:
    _configure(url=_resolve_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(_resolve_url(), poolclass=pool.NullPool)
    with engine.connect() as conn:
        _configure(connection=conn)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
