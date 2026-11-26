"""Brings a database to the current schema with the Alembic migrations in backend/migrations.

The schema lives only in the migrations. ``upgrade_database`` handles the three states a
database can be in:

* empty: every migration runs, from the baseline;
* already versioned (it has the ``alembic_version`` table): only the missing migrations run;
* legacy v2 (created by the old schema.sql, before Alembic): it is marked as being at the
  baseline revision, which describes exactly that schema, and then upgraded like any other.
  Its data is never recreated.

The caller always passes the engine: nothing here reads the application settings, so a
test or the desktop app can only migrate the database it explicitly points at.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.script.revision import RevisionError
from alembic.util import CommandError
from sqlalchemy import Connection, Engine, inspect

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"

# Revision that reproduces the schema created by the old schema.sql (migrations/versions/0001_baseline.py).
BASELINE_REVISION = "0001_baseline"

# Tables and columns of a v2 database: a database is adopted only if it matches them exactly.
LEGACY_V2_COLUMNS: dict[str, frozenset[str]] = {
    "users": frozenset({"id", "username", "password_hash", "role", "created_at"}),
    "product_families": frozenset({"id", "family_name", "description"}),
    "cycle_phases": frozenset({"id", "family_id", "phase_number", "phase_name"}),
    "diagnostics": frozenset(
        {
            "id",
            "symptom_description",
            "affected_component",
            "probable_cause",
            "recommended_solution",
            "family_id",
            "cycle_phase_id",
            "created_by",
            "created_at",
            "updated_at",
        }
    ),
}
V1_TABLES = frozenset({"base_diagnostics", "diagnostic_exceptions"})


class UnsupportedDatabaseError(RuntimeError):
    """The database is in a state the migrations cannot start from, or end in a broken one."""


class DatabaseTooNewError(UnsupportedDatabaseError):
    """The database was migrated by a newer version of Dedalo than the one running.

    Happens after installing an older package over a newer one. Nothing is changed: the
    program refuses to start instead of working on a schema it does not know.
    """


def upgrade_database(engine: Engine, revision: str = "head", migrations_dir: Path = MIGRATIONS_DIR) -> None:
    """Upgrades the database behind ``engine`` to ``revision``, adopting a legacy v2 database.

    Running it on a database that is already at ``revision`` does nothing.

    On SQLite everything happens in one transaction: if a migration fails, the file is left
    as it was. MySQL commits every DDL statement by itself, so a failure there leaves the
    database at the last migration that completed (the next run resumes from it).

    Args:
        engine: Engine on the database to upgrade. Always explicit, never taken from the settings.
        revision: Target revision; "head" is the latest one.
        migrations_dir: Folder with env.py and versions/, for an installation that keeps it
            somewhere else than backend/migrations (packaged desktop app).

    Raises:
        DatabaseTooNewError: If the database was migrated by a newer version of Dedalo.
        UnsupportedDatabaseError: If the database holds v1 tables, only part of the v2 tables or
            v2 tables with unexpected columns, or if SQLite reports broken foreign keys after
            the migrations. Nothing is changed in these cases.
    """
    config = Config()
    # Config values go through configparser interpolation, where "%" must be doubled.
    config.set_main_option("script_location", str(migrations_dir).replace("%", "%%"))

    with migration_connection(engine) as connection:
        # migrations/env.py runs the migrations on this connection instead of opening its own.
        config.attributes["connection"] = connection
        _ensure_known_revision(ScriptDirectory(str(migrations_dir)), MigrationContext.configure(connection).get_current_revision())
        if _is_legacy_v2(connection):
            command.stamp(config, BASELINE_REVISION)
            logger.info("Database created before the migrations: adopted at revision %s", BASELINE_REVISION)
        command.upgrade(config, revision)


def needs_upgrade(engine: Engine, revision: str = "head", migrations_dir: Path = MIGRATIONS_DIR) -> bool:
    """Tells whether ``upgrade_database`` would change the database.

    The desktop app copies the database file only when this is True, so an app start with
    nothing to migrate never writes a backup.

    Args:
        engine: Engine on the database to examine (read only).
        revision: Target revision; "head" is the latest one.
        migrations_dir: Folder with env.py and versions/.

    Returns:
        True for an empty or legacy database and for one behind ``revision``.
    """
    scripts = ScriptDirectory(str(migrations_dir))
    target = scripts.get_revision(revision)
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    _ensure_known_revision(scripts, current)
    return target is None or current != target.revision


@contextmanager
def migration_connection(engine: Engine) -> Iterator[Connection]:
    """Opens a connection prepared for running migrations and commits when the block succeeds.

    Args:
        engine: Engine on the database to migrate.

    Yields:
        The connection the migrations must run on.

    Raises:
        UnsupportedDatabaseError: If SQLite reports broken foreign keys after the migrations.
    """
    with engine.connect() as connection:
        if connection.dialect.name == "sqlite":
            with _sqlite_migration_transaction(connection):
                yield connection
        else:
            yield connection
            connection.commit()


@contextmanager
def _sqlite_migration_transaction(connection: Connection) -> Iterator[None]:
    """Wraps the migrations of a SQLite database in one transaction, with foreign keys off.

    SQLite changes a table by recreating it (Alembic's batch mode). That needs three
    precautions, taken here once so that no revision has to repeat them:

    * foreign keys off: dropping the old copy of a table referenced by existing rows would
      fail. They are checked as a whole before committing;
    * one transaction for everything, DDL included (app/db.py makes SQLAlchemy emit BEGIN
      instead of the sqlite3 driver, which would commit every DDL statement by itself), so
      a failed migration leaves the file as it was;
    * AUTOINCREMENT counters saved and restored: a recreated table restarts from its highest
      id still present, so an id freed by a delete would be handed out again.

    Args:
        connection: Connection on the SQLite database, outside any transaction.

    Raises:
        UnsupportedDatabaseError: If rows reference rows that do not exist after the migrations.
    """
    # The pragma is ignored inside a transaction, and any statement sent through the
    # SQLAlchemy connection starts one (app/db.py emits BEGIN): it goes through the raw
    # driver connection, before the transaction and after it ends.
    raw = connection.connection.driver_connection
    raw.execute("PRAGMA foreign_keys=OFF")
    try:
        counters = _sqlite_id_counters(connection)
        yield
        _restore_sqlite_id_counters(connection, counters)
        violations = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
        if violations:
            tables = sorted({row[0] for row in violations})
            raise UnsupportedDatabaseError(
                f"Migration cancelled: {len(violations)} rows in {', '.join(tables)} would "
                "reference rows that do not exist (PRAGMA foreign_key_check)"
            )
        connection.commit()
    finally:
        # No-op after the commit; after an error it ends the transaction, so the pragma applies.
        connection.rollback()
        raw.execute("PRAGMA foreign_keys=ON")


def _sqlite_id_counters(connection: Connection) -> dict[str, int]:
    """Reads the AUTOINCREMENT counter (last id handed out) of every SQLite table.

    Args:
        connection: Connection on the SQLite database.

    Returns:
        Counter by table name; empty if no AUTOINCREMENT table was ever created.
    """
    # SQLite creates sqlite_sequence together with the first AUTOINCREMENT table.
    if connection.exec_driver_sql("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").first() is None:
        return {}
    return {name: seq for name, seq in connection.exec_driver_sql("SELECT name, seq FROM sqlite_sequence")}


def _restore_sqlite_id_counters(connection: Connection, counters: dict[str, int]) -> None:
    """Raises back the AUTOINCREMENT counters that recreating a table lowered.

    Args:
        connection: Connection on the SQLite database, after the migrations.
        counters: Counters read before the migrations.
    """
    current = _sqlite_id_counters(connection)
    tables = set(inspect(connection).get_table_names())
    for name, seq in counters.items():
        if name in tables and current.get(name, 0) < seq:
            # An emptied table has no row in sqlite_sequence at all: delete + insert covers both cases.
            connection.exec_driver_sql("DELETE FROM sqlite_sequence WHERE name = ?", (name,))
            connection.exec_driver_sql("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (name, seq))


def _ensure_known_revision(scripts: ScriptDirectory, current: str | None) -> None:
    """Refuses a database whose revision this version of the program does not have.

    Args:
        scripts: The migrations of the running program.
        current: Revision stored in the database, or None for a new or legacy one.

    Raises:
        DatabaseTooNewError: If the revision is unknown, i.e. newer than the program.
    """
    if current is None:
        return
    try:
        scripts.get_revision(current)
    except (CommandError, RevisionError):
        raise DatabaseTooNewError(
            f"i dati sono stati aggiornati da una versione di Dedalo più recente di questa (schema {current}). "
            "Installa la versione più recente: i dati non sono stati modificati."
        ) from None


def _is_legacy_v2(connection: Connection) -> bool:
    """Tells whether the database was created by the old schema.sql, before Alembic.

    Args:
        connection: Open connection on the database to examine.

    Returns:
        True for an unversioned v2 database, which must be marked with the baseline revision.
        False for an empty database and for one that Alembic already versions.

    Raises:
        UnsupportedDatabaseError: If the application tables are there but are not the v2 ones.
    """
    if MigrationContext.configure(connection).get_current_revision() is not None:
        return False

    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    if not tables & (LEGACY_V2_COLUMNS.keys() | V1_TABLES):
        return False

    v1_tables = sorted(tables & V1_TABLES)
    if v1_tables:
        raise UnsupportedDatabaseError(
            f"The database contains Dedalo v1 tables ({', '.join(v1_tables)}): only a v2 database "
            "can be upgraded by the migrations"
        )
    missing = sorted(LEGACY_V2_COLUMNS.keys() - tables)
    if missing:
        raise UnsupportedDatabaseError(
            f"The database has only part of the Dedalo v2 tables (missing: {', '.join(missing)}): "
            "it cannot be upgraded by the migrations"
        )
    for table, expected in LEGACY_V2_COLUMNS.items():
        columns = {column["name"] for column in inspector.get_columns(table)}
        if columns != expected:
            raise UnsupportedDatabaseError(
                f"Table {table} does not have the Dedalo v2 columns (found: {', '.join(sorted(columns))}): "
                "the database cannot be upgraded by the migrations"
            )
    return True
