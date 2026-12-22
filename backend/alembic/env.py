from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv, find_dotenv
from sqlalchemy import engine_from_config, pool

from src.models import Base
from src.config import get_config_value

load_dotenv(find_dotenv())

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
# Programmatic callers (the PostgreSQL integration tests) pass
# ``config.attributes["configure_logger"] = False`` so the test process keeps its loggers.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)


def _database_url() -> str | None:
    """An explicit URL from the caller wins over configuration lookup.

    ``config.attributes["url"]`` (integration tests) or ``alembic -x url=...`` (CI migration
    gate) make sure a test run can never fall back to a secret file or environment
    ``DATABASE_URL`` pointing at a real database.
    """
    return (
        config.attributes.get("url")
        or context.get_x_argument(as_dictionary=True).get("url")
        or get_config_value("DATABASE_URL")
    )


# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def _create_version_schema() -> None:
    """Alembic keeps its version table in ``alembic``; it must exist before the first migration.

    The application schemas are created by the migrations themselves (e09271f5005e,
    8c1f5d3e7a92), so an empty database needs only the role and its CREATE right on the
    database (``init-scripts/init.sql``).
    """
    context.execute("CREATE SCHEMA IF NOT EXISTS alembic")


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = _database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        version_table_schema="alembic",
    )

    with context.begin_transaction():
        _create_version_schema()
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    global config
    conf = config.get_section(config.config_ini_section, {})
    url = _database_url()
    if url is None:
        raise ValueError("DATABASE_URL is not initialized.")
    conf["sqlalchemy.url"] = url
    connectable = engine_from_config(
        conf,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            version_table_schema="alembic",
        )

        with context.begin_transaction():
            _create_version_schema()
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
