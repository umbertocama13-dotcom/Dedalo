"""Creates the desktop SQLite database on first start and keeps it at the latest schema."""

import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

from app.config import Settings
from app.db import create_db_engine
from app.db_init import run_sqlite_scripts
from app.db_migrations import needs_upgrade, upgrade_database
from desktop.paths import DesktopPaths

logger = logging.getLogger(__name__)


class DatabaseUpgradeError(RuntimeError):
    """The existing database could not be upgraded; its backup copy is left next to it."""


def prepare_database(paths: DesktopPaths, settings: Settings) -> bool:
    """Creates the database on first start, or upgrades an existing one to the latest schema.

    A new database is built in a temporary file (migrations + catalog) and renamed only
    when complete: if the first start is interrupted, the next one starts over instead of
    opening half a database.

    An existing database is migrated only if it is behind the latest revision, after a copy
    of the file is written next to it (``dedalo.db.bak-<date>-<time>``). A database that is
    already up to date is not copied. A database created before the migrations existed is
    recognized and adopted by ``upgrade_database``.

    Args:
        paths: Paths of the installation.
        settings: Desktop settings (only the database location is changed here).

    Returns:
        True if the database was created now, False if it already existed.

    Raises:
        DatabaseUpgradeError: If the existing database could not be upgraded. The message
            is shown to the user and names the backup copy.
    """
    if paths.database_file.exists():
        _upgrade_existing(paths, settings)
        return False
    paths.database_file.parent.mkdir(parents=True, exist_ok=True)

    temporary = paths.database_file.with_suffix(".creating")
    temporary.unlink(missing_ok=True)
    engine = create_db_engine(settings.model_copy(update={"sqlite_path": str(temporary)}))
    try:
        upgrade_database(engine, migrations_dir=paths.migrations_dir)
        run_sqlite_scripts(engine, [paths.catalog_seed])
    finally:
        # Closes every pooled connection, so no handle keeps the file open during the rename.
        engine.dispose()
    os.replace(temporary, paths.database_file)
    return True


def _upgrade_existing(paths: DesktopPaths, settings: Settings) -> None:
    """Backs up and migrates an existing database that is behind the latest revision.

    Args:
        paths: Paths of the installation.
        settings: Desktop settings pointing at ``paths.database_file``.

    Raises:
        DatabaseUpgradeError: If the migration fails.
    """
    engine = create_db_engine(settings.model_copy(update={"sqlite_path": str(paths.database_file)}))
    try:
        if not needs_upgrade(engine, migrations_dir=paths.migrations_dir):
            return
        # No connection may be open while the file is copied, or the copy could miss pages.
        engine.dispose()
        backup = _backup_database(paths.database_file)
        logger.info("Database backup written to %s before upgrading the schema", backup)
        try:
            upgrade_database(engine, migrations_dir=paths.migrations_dir)
        except Exception as error:
            logger.exception("Database upgrade failed; the backup is in %s", backup)
            raise DatabaseUpgradeError(
                f"aggiornamento del database non riuscito ({error}). "
                f"Una copia del database com'era prima è in {backup}"
            ) from error
        logger.info("Database upgraded to the latest schema")
    finally:
        engine.dispose()


def _backup_database(database_file: Path) -> Path:
    """Copies the database file next to itself with the current date and time in the name.

    Args:
        database_file: The SQLite file to copy (no connection open on it).

    Returns:
        Path of the copy.
    """
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = database_file.with_name(f"{database_file.name}.bak-{stamp}")
    counter = 1
    # Two upgrades within the same second must not overwrite each other's copy.
    while backup.exists():
        counter += 1
        backup = database_file.with_name(f"{database_file.name}.bak-{stamp}-{counter}")
    shutil.copy2(database_file, backup)
    return backup
