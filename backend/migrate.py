"""Brings the configured database to the latest schema: python migrate.py (from the backend/ folder).

Server and development installs run it after every update; the desktop app does the same by
itself at start. It targets the database of backend/.env (DB_BACKEND, DB_NAME or SQLITE_PATH).

Unlike the bare "alembic upgrade head", it also recognizes a database created by the old
schema.sql (before the migrations) and adopts it instead of failing on tables that exist.
Take a backup first (mysqldump): MySQL cannot roll back a failed schema change.
"""

import logging
import sys

from app.config import get_settings
from app.db import create_db_engine
from app.db_migrations import UnsupportedDatabaseError, needs_upgrade, upgrade_database
from app.logging_config import configure_logging

logger = logging.getLogger(__name__)


def main() -> int:
    """Migrates the database of the settings.

    Returns:
        The process exit code: 0 on success, 1 if the database cannot be migrated.
    """
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings)
    try:
        if not needs_upgrade(engine):
            logger.info("Database already at the latest schema: nothing to do")
            return 0
        upgrade_database(engine)
    except UnsupportedDatabaseError as error:
        logger.error("Database not migrated: %s", error)
        return 1
    finally:
        engine.dispose()
    logger.info("Database migrated to the latest schema")
    return 0


if __name__ == "__main__":
    sys.exit(main())
