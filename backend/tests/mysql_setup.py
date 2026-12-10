"""Destructive setup helpers for the MySQL test database (never the application one).

Both helpers open their own connection on DB_TEST_NAME and refuse to work if that name
is the application database.
"""

from collections.abc import Sequence
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT

from app.config import Settings


def _connect_to_test_database(settings: Settings) -> pymysql.connections.Connection:
    """Opens a setup connection on the test database.

    Args:
        settings: Settings with credentials and the test database name.

    Returns:
        An open PyMySQL connection that accepts several statements per execute().

    Raises:
        RuntimeError: If the test database name equals the application one.
    """
    # The helpers below drop and recreate tables: never run them against the development database.
    if settings.db_test_name == settings.db_name:
        raise RuntimeError("DB_TEST_NAME must differ from DB_NAME: tests would wipe the application data")

    # PyMySQL runs one statement per execute() unless MULTI_STATEMENTS is enabled;
    # it is enabled only on this setup connection, never on the application engine.
    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_test_name,
        charset="utf8mb4",
        client_flag=CLIENT.MULTI_STATEMENTS,
    )


def run_mysql_test_scripts(settings: Settings, scripts: Sequence[Path]) -> None:
    """Executes whole SQL files, in order, on the MySQL test database and commits.

    Args:
        settings: Settings with credentials and the test database name.
        scripts: SQL files to execute.

    Raises:
        RuntimeError: If the test database name equals the application one.
    """
    connection = _connect_to_test_database(settings)
    try:
        with connection.cursor() as cursor:
            for script in scripts:
                cursor.execute(script.read_text(encoding="utf-8"))
                while cursor.nextset():
                    pass
        connection.commit()
    finally:
        connection.close()


def drop_mysql_test_tables(settings: Settings) -> None:
    """Drops every table of the MySQL test database, leaving it empty.

    Args:
        settings: Settings with credentials and the test database name.

    Raises:
        RuntimeError: If the test database name equals the application one.
    """
    connection = _connect_to_test_database(settings)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
            tables = [row[0] for row in cursor.fetchall()]
            if tables:
                # Foreign keys would otherwise impose a drop order.
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
                cursor.execute("DROP TABLE " + ", ".join(f"`{table}`" for table in tables))
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        connection.commit()
    finally:
        connection.close()
