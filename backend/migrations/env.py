"""Alembic environment: decides which database the migrations run on.

Alembic executes this file for every command, which is why it ends with a call instead
of being import-only like the rest of the project. There are two ways in:

* the application and the tests call ``app.db_migrations.upgrade_database(engine)``, which
  passes its own open connection in ``config.attributes["connection"]``: the migrations
  run on exactly that database and this file reads no settings;
* the ``alembic`` command line passes nothing: the connection is built from the same
  settings as the application (app/config.py, backend/.env), so
  ``alembic upgrade head`` targets the database the application uses.

The project has no SQLAlchemy models, so there is nothing to autogenerate from
(``target_metadata`` is None): revisions are written by hand.
"""

from alembic import context
from alembic.util import CommandError
from sqlalchemy import Connection

from app.config import get_settings
from app.db import create_db_engine
from app.db_migrations import migration_connection
from app.logging_config import configure_logging


def run_migrations(connection: Connection) -> None:
    """Runs the requested Alembic command on an open connection.

    Args:
        connection: Connection on the database to migrate; its owner commits.
    """
    context.configure(
        connection=connection,
        target_metadata=None,
        # SQLite cannot ALTER most things: batch mode recreates the table instead.
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


def main() -> None:
    """Runs the migrations on the connection received, or on the configured database."""
    if context.is_offline_mode():
        raise CommandError("SQL script generation (--sql) is not supported: migrations need a live database")

    connection = context.config.attributes.get("connection")
    if connection is not None:
        run_migrations(connection)
        return

    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings)
    try:
        with migration_connection(engine) as connection:
            run_migrations(connection)
    finally:
        engine.dispose()


main()
