"""Desktop launcher pieces, without opening a window.

The database tests create, upgrade and back up real SQLite files in a temporary folder;
the legacy one is built from tests/fixtures/legacy_v2/ (schema and data as they were
before the migrations existed).

The last test starts the real server the way the packaged app does (SQLite file,
bundled frontend, first-start database) with a fake embedder instead of the ONNX model.
"""

import shutil
import socket
import sqlite3
from pathlib import Path

import httpx
import pytest
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from app.db_migrations import DatabaseTooNewError
from desktop.database import DatabaseUpgradeError, prepare_database
from desktop.instance_lock import InstanceLock
from desktop.launcher import find_free_port, start_server, stop_server, wait_until_ready
from desktop.paths import DesktopPaths, get_paths, resource_dir
from desktop.user_config import ensure_env_file, load_settings
from tests.fake_embedder import FakeEmbedder


@pytest.fixture
def paths(tmp_path: Path) -> DesktopPaths:
    """Repository resources with a throwaway data folder."""
    return DesktopPaths(resources=resource_dir(), data=tmp_path / "data")


LEGACY_DIR = Path(__file__).resolve().parent / "fixtures" / "legacy_v2"


# --- Paths and configuration ------------------------------------------------------------


def test_development_resources_are_the_repository_files(paths: DesktopPaths) -> None:
    assert (paths.migrations_dir / "env.py").is_file()
    assert list((paths.migrations_dir / "versions").glob("0001_*.py"))
    assert paths.catalog_seed.is_file()
    assert paths.sample_csv.is_file()
    assert paths.sample_registry_csv.is_file()
    assert paths.sample_problems_csv.is_file()


def test_data_dir_can_be_overridden(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DEDALO_DATA_DIR", str(tmp_path))

    assert get_paths().data == tmp_path


def test_env_file_is_created_once_with_a_random_secret(tmp_path: Path) -> None:
    first, second = tmp_path / "a" / "dedalo.env", tmp_path / "b" / "dedalo.env"

    assert ensure_env_file(first) is True
    original = first.read_text(encoding="utf-8")
    first.write_text(original + "AI_PROVIDER=api\n", encoding="utf-8")

    assert ensure_env_file(first) is False
    assert first.read_text(encoding="utf-8").endswith("AI_PROVIDER=api\n")
    ensure_env_file(second)
    assert secret_line(first).startswith("JWT_SECRET_KEY=")
    assert secret_line(first) != secret_line(second)


def secret_line(env_file: Path) -> str:
    return next(line for line in env_file.read_text(encoding="utf-8").splitlines() if line.startswith("JWT_SECRET_KEY="))


def test_desktop_values_cannot_be_overridden_by_the_env_file(paths: DesktopPaths) -> None:
    ensure_env_file(paths.env_file)
    with paths.env_file.open("a", encoding="utf-8") as env:
        env.write("DB_BACKEND=mysql\nEMBEDDING_BACKEND=sentence-transformers\nAPP_HOST=0.0.0.0\nMAX_CANDIDATES=4\n")

    settings = load_settings(paths, port=8123)

    assert (settings.db_backend, settings.embedding_backend, settings.app_host) == ("sqlite", "onnx", "127.0.0.1")
    assert (settings.sqlite_path, settings.app_port, settings.cors_origin_list) == (str(paths.database_file), 8123, [])
    # Values that are not desktop-specific still come from the user's file.
    assert settings.max_candidates == 4
    assert len(settings.jwt_secret_key) == 64


def test_free_port_can_be_bound() -> None:
    port = find_free_port()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", port))


def test_only_one_instance_holds_the_lock(tmp_path: Path) -> None:
    first, second = InstanceLock(tmp_path / "dedalo.lock"), InstanceLock(tmp_path / "dedalo.lock")

    assert first.acquire() is True
    assert second.acquire() is False
    first.release()
    assert second.acquire() is True
    second.release()


# --- Database ---------------------------------------------------------------------------


def test_first_start_creates_catalog_without_users_and_never_recreates(paths: DesktopPaths) -> None:
    ensure_env_file(paths.env_file)
    settings = load_settings(paths)

    assert prepare_database(paths, settings) is True
    engine = create_engine(f"sqlite:///{paths.database_file}")
    with engine.begin() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM product_families")).scalar_one() == 3
        assert connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 0
        connection.execute(text("DELETE FROM cycle_phases WHERE id = 12"))
    engine.dispose()

    assert prepare_database(paths, settings) is False
    engine = create_engine(f"sqlite:///{paths.database_file}")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM cycle_phases")).scalar_one() == 11
    engine.dispose()
    assert not paths.database_file.with_suffix(".creating").exists()


def test_new_database_is_at_the_latest_revision_and_is_never_copied(paths: DesktopPaths) -> None:
    ensure_env_file(paths.env_file)
    settings = load_settings(paths)

    prepare_database(paths, settings)
    prepare_database(paths, settings)

    assert current_revision(paths.database_file) == head_revision(paths)
    assert backups(paths) == []


def test_legacy_database_is_backed_up_then_adopted_without_losing_data(
    paths: DesktopPaths, caplog: pytest.LogCaptureFixture
) -> None:
    build_legacy_database(paths.database_file)
    original = paths.database_file.read_bytes()
    ensure_env_file(paths.env_file)

    with caplog.at_level("INFO", logger="desktop.database"):
        assert prepare_database(paths, load_settings(paths)) is False

    [backup] = backups(paths)
    assert backup.read_bytes() == original
    assert str(backup) in caplog.text
    assert current_revision(paths.database_file) == head_revision(paths)
    with sqlite3.connect(paths.database_file) as connection:
        assert connection.execute("SELECT COUNT(*) FROM diagnostics").fetchone()[0] == 36
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2

    # Next start: already at the latest revision, so no second copy.
    prepare_database(paths, load_settings(paths))
    assert backups(paths) == [backup]


def test_failed_upgrade_keeps_the_backup_and_names_it_in_the_error(paths: DesktopPaths) -> None:
    build_legacy_database(paths.database_file)
    with sqlite3.connect(paths.database_file) as connection:
        # A v1 table: the migrations refuse a database that still has it.
        connection.execute("CREATE TABLE base_diagnostics (id INTEGER PRIMARY KEY)")
    original = paths.database_file.read_bytes()
    ensure_env_file(paths.env_file)

    with pytest.raises(DatabaseUpgradeError) as raised:
        prepare_database(paths, load_settings(paths))

    [backup] = backups(paths)
    assert str(backup) in str(raised.value)
    assert backup.read_bytes() == original
    assert current_revision(paths.database_file) is None


def test_a_database_newer_than_the_program_is_refused_and_left_untouched(paths: DesktopPaths) -> None:
    ensure_env_file(paths.env_file)
    settings = load_settings(paths)
    prepare_database(paths, settings)
    with sqlite3.connect(paths.database_file) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '9999_future'")
    connection.close()
    original = paths.database_file.read_bytes()

    with pytest.raises(DatabaseTooNewError, match="più recente"):
        prepare_database(paths, settings)

    assert paths.database_file.read_bytes() == original
    assert backups(paths) == []


def test_a_second_start_reopens_the_running_copy_instead_of_failing(
    paths: DesktopPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    from desktop import launcher

    opened: list[str] = []
    monkeypatch.setattr(launcher.webbrowser, "open", opened.append)
    paths.data.mkdir(parents=True)

    # Nothing running: no address on file.
    assert launcher._open_running_instance(paths) is False

    # A copy that answers on its address: the browser is pointed at it.
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading

    class About(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), About)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    paths.url_file.write_text(url, encoding="utf-8")
    try:
        assert launcher._open_running_instance(paths) is True
        assert opened == [url]
    finally:
        server.shutdown()

    # A stale address (the app crashed): not reopened, so the caller can say what happened.
    assert launcher._open_running_instance(paths) is False


def build_legacy_database(database_file: Path) -> None:
    """Creates a v2 database with data, as the app created it before the migrations existed."""
    database_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_file) as connection:
        for name in ("schema_sqlite.sql", "seed_catalog.sql", "seed.sql"):
            connection.executescript((LEGACY_DIR / name).read_text(encoding="utf-8"))
    connection.close()


def current_revision(database_file: Path) -> str | None:
    engine = create_engine(f"sqlite:///{database_file}")
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


def head_revision(paths: DesktopPaths) -> str | None:
    return ScriptDirectory(str(paths.migrations_dir)).get_current_head()


def backups(paths: DesktopPaths) -> list[Path]:
    return sorted(paths.database_file.parent.glob(f"{paths.database_file.name}.bak-*"))


# --- The server as the packaged app starts it ------------------------------------------


def test_server_starts_serves_frontend_and_api_then_stops(tmp_path: Path) -> None:
    dist = tmp_path / "resources" / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<div id='root'></div>", encoding="utf-8")
    repository = resource_dir()
    resources = tmp_path / "resources"
    (resources / "database").mkdir(parents=True)
    for relative in (
        "database/seed_catalog.sql",
        "database/sample_diagnostics.csv",
        "database/sample_registry.csv",
        "database/sample_problems.csv",
    ):
        (resources / relative).write_bytes((repository / relative).read_bytes())
    # Same layout as the bundle built by dedalo.spec: only the migration files, no caches.
    shutil.copytree(
        repository / "backend" / "migrations",
        resources / "backend" / "migrations",
        ignore=shutil.ignore_patterns("__pycache__", "script.py.mako"),
    )
    paths = DesktopPaths(resources=resources, data=tmp_path / "data")
    ensure_env_file(paths.env_file)

    server, thread, url = start_server(paths, embedder=FakeEmbedder())
    try:
        assert wait_until_ready(server, thread, timeout=30)
        assert httpx.get(f"{url}setup/status").json() == {"needs_setup": True, "sample_diagnostics_available": True}
        assert httpx.get(f"{url}chat").text == "<div id='root'></div>"
        created = httpx.post(f"{url}setup", json={"username": "esperto", "password": "password-sicura"})
        assert (created.status_code, created.json()["sample_diagnostics_loaded"]) == (201, 36)
        assert created.json()["sample_problems_loaded"] == 20
    finally:
        stop_server(server, thread)
    assert not thread.is_alive()
    assert paths.database_file.is_file()

    # The documented backup is "copy dedalo.db with Dedalo closed": the copy alone must hold every commit.
    backup = tmp_path / "backup.db"
    shutil.copyfile(paths.database_file, backup)
    connection = sqlite3.connect(backup)
    try:
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM diagnostics").fetchone()[0] == 36
    finally:
        connection.close()
