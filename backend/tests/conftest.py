"""Shared fixtures, composed as building blocks:

settings -> test_engine -> db_connection -> client (+ auth headers)
settings -> test_engine -> app
settings -> test_engine -> restore_test_database -> empty_engine (tests that build the schema themselves)

``settings`` is parametrized on the two database backends, so every test that
touches the database runs once on MySQL and once on SQLite (test ids end with
[mysql] / [sqlite]). Pure unit tests do not request it and run once.

The app uses a fake embedder: the real model is loaded only by the tests marked "model".
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine

from app.config import Settings, get_settings
from app.db import create_db_engine, get_connection
from app.db_init import run_sqlite_scripts
from app.db_migrations import upgrade_database
from app.main import create_app
from app.services.security import create_access_token
from tests.fake_embedder import FakeEmbedder
from tests.memory_guard import MEMORY_WARNING, available_memory_mb, low_memory_message
from tests.mysql_setup import drop_mysql_test_tables, run_mysql_test_scripts

DATABASE_DIR = Path(__file__).resolve().parents[2] / "database"
SEED_SCRIPTS = ("seed_catalog.sql", "seed.sql")

EXPERT_ID = 1
OPERATOR_ID = 2


def pytest_collection_finish(session: pytest.Session) -> None:
    """Warns before the real-model tests and stops if the available RAM is not enough.

    Runs after -m/-k filters are applied, so it acts only when model tests are really selected.
    """
    if not any(item.get_closest_marker("model") for item in session.items):
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_line(MEMORY_WARNING, yellow=True, bold=True)
    # --collect-only runs no test: nothing is loaded, so there is nothing to protect.
    if session.config.option.collectonly:
        return
    problem = low_memory_message(available_memory_mb())
    if problem:
        pytest.exit(problem, returncode=pytest.ExitCode.INTERRUPTED)


def _rebuild_mysql_test_database(settings: Settings) -> None:
    """Empties the MySQL test database, builds it with the migrations and loads the seed files.

    Args:
        settings: Settings with credentials and the test database name.

    Raises:
        RuntimeError: If the test database name equals the application one (checked
            by the helpers in tests/mysql_setup.py before anything is dropped).
    """
    drop_mysql_test_tables(settings)
    engine = create_db_engine(settings, settings.db_test_name)
    try:
        upgrade_database(engine)
    finally:
        engine.dispose()
    run_mysql_test_scripts(settings, [DATABASE_DIR / name for name in SEED_SCRIPTS])


@pytest.fixture(scope="session", params=["mysql", "sqlite"])
def settings(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Settings:
    # Tests never call a real AI backend, whatever the developer's .env says, and use the
    # calibrated conversation values, so a local tuning of .env cannot change their outcome.
    base = get_settings().model_copy(
        update={
            "ai_provider": "none",
            "semantic_use_fuzzy": True,
            "semantic_recall_threshold": 0.50,
            "semantic_match_threshold": 0.65,
            "disambiguation_score_gap": 0.05,
            "probability_temperature": 0.03,
            "probability_unknown_score": 0.60,
            "max_candidates": 5,
            "max_llm_questions": 3,
            "sample_diagnostics_csv": str(DATABASE_DIR / "sample_diagnostics.csv"),
            "sample_registry_csv": str(DATABASE_DIR / "sample_registry.csv"),
            "sample_problems_csv": str(DATABASE_DIR / "sample_problems.csv"),
        }
    )
    if request.param == "sqlite":
        # A fresh file in a pytest temporary folder: it can never be the desktop app's database.
        sqlite_path = tmp_path_factory.mktemp("sqlite") / "dedalo_test.db"
        return base.model_copy(update={"db_backend": "sqlite", "sqlite_path": str(sqlite_path)})
    return base.model_copy(update={"db_backend": "mysql"})


@pytest.fixture(scope="session")
def test_engine(settings: Settings) -> Iterator[Engine]:
    """Builds the test database once per backend and yields an engine on it."""
    if settings.db_backend == "sqlite":
        engine = create_db_engine(settings)
        upgrade_database(engine)
        run_sqlite_scripts(engine, [DATABASE_DIR / name for name in SEED_SCRIPTS])
    else:
        _rebuild_mysql_test_database(settings)
        engine = create_db_engine(settings, settings.db_test_name)
    yield engine
    engine.dispose()


@pytest.fixture(scope="module")
def restore_test_database(settings: Settings, test_engine: Engine) -> Iterator[None]:
    """Rebuilds the MySQL test database after a module whose tests emptied it (see empty_engine)."""
    yield
    if settings.db_backend == "mysql":
        _rebuild_mysql_test_database(settings)


@pytest.fixture
def empty_engine(settings: Settings, tmp_path: Path, restore_test_database: None) -> Iterator[Engine]:
    """Yields an engine on a database without tables, for tests that build the schema themselves.

    SQLite: a new file in the test's temporary folder. MySQL: the test database itself, emptied
    before each test; when the module ends it is rebuilt with the schema and the seed data the
    rest of the suite expects.
    """
    if settings.db_backend == "sqlite":
        engine = create_db_engine(settings.model_copy(update={"sqlite_path": str(tmp_path / "empty.db")}))
    else:
        drop_mysql_test_tables(settings)
        engine = create_db_engine(settings, settings.db_test_name)
    yield engine
    engine.dispose()


@pytest.fixture
def db_connection(test_engine: Engine) -> Iterator[Connection]:
    """Yields a connection whose changes are rolled back after each test."""
    with test_engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.fixture(scope="session")
def app(settings: Settings, test_engine: Engine) -> FastAPI:
    """Application wired to the test database (requesting test_engine guarantees it was built)."""
    return create_app(settings, database_name=settings.db_test_name, embedder=FakeEmbedder())


@pytest.fixture
def client(app: FastAPI, db_connection: Connection) -> Iterator[TestClient]:
    """HTTP client whose requests run inside the test's rolled-back transaction.

    Only the transaction boundary changes: routes, services, SQL and constraints are the real ones.
    """
    app.dependency_overrides[get_connection] = lambda: db_connection
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _bearer(user_id: int, role: str, settings: Settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id=user_id, role=role, settings=settings)}"}


@pytest.fixture
def expert_headers(settings: Settings) -> dict[str, str]:
    return _bearer(EXPERT_ID, "expert", settings)


@pytest.fixture
def operator_headers(settings: Settings) -> dict[str, str]:
    return _bearer(OPERATOR_ID, "operator", settings)
