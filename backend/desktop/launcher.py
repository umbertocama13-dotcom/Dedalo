"""Entry point of the desktop app.

Starts the backend on a free port of 127.0.0.1 in a background thread and opens a
native window (pywebview, Edge WebView2 on Windows) on it. Closing the window stops
the server. With --browser the default browser is used instead of the window, to try
the app on a system without WebView2.

On Linux the browser is always used: a native window would need the GTK/WebKit libraries of
the system, which cannot be bundled with the program. There the app also offers "Chiudi
Dedalo" (closing the tab does not stop the server) and, from the .deb package, the update
from a signed file.
"""

import argparse
import html
import logging
import shutil
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

import uvicorn

from app.desktop_controls import DesktopControls, DowngradeNotConfirmed
from app.main import create_app
from app.services.embeddings.base import Embedder
from app.version import __version__
from desktop.database import prepare_database
from desktop.instance_lock import InstanceLock
from desktop import updater
from desktop.paths import DesktopPaths, get_paths
from desktop.user_config import ensure_env_file, load_settings

logger = logging.getLogger(__name__)

WINDOW_TITLE = "Dedalo"
STARTUP_TIMEOUT_SECONDS = 120
PAGE_STYLE = "font-family:system-ui,sans-serif;display:grid;place-items:center;height:90vh;color:#1d2330"
LOADING_PAGE = f"<body style='{PAGE_STYLE}'><div><h1>Dedalo</h1><p>Avvio in corso...</p></div></body>"


def main(argv: list[str] | None = None) -> int:
    """Runs the desktop app until its window is closed.

    Args:
        argv: Command line arguments; defaults to sys.argv.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(prog="dedalo", description="Dedalo desktop app")
    parser.add_argument("--browser", action="store_true", help="open the default browser instead of the app window")
    # Used by the app itself through polkit, as administrator: not meant to be typed.
    parser.add_argument("--install-update", nargs=2, metavar=("DEB", "SIGNATURE"), help=argparse.SUPPRESS)
    parser.add_argument("--allow-downgrade", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--confirmed-by", default="", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    paths = get_paths()
    if args.install_update:
        return _run_install_update(
            paths, Path(args.install_update[0]), Path(args.install_update[1]), args.allow_downgrade, args.confirmed_by
        )
    _redirect_missing_console(paths.log_file)

    lock = InstanceLock(paths.lock_file)
    if not lock.acquire():
        # Already running: show it again instead of complaining (the tab may have been closed).
        if _open_running_instance(paths):
            return 0
        _show_message("Dedalo è già aperto su questo computer.")
        return 1
    try:
        ensure_env_file(paths.env_file)
        if args.browser or sys.platform != "win32":
            return _run_in_browser(paths)
        return _run_in_window(paths)
    finally:
        lock.release()


def start_server(
    paths: DesktopPaths, embedder: Embedder | None = None, in_browser: bool = False
) -> tuple[uvicorn.Server, threading.Thread, str]:
    """Prepares the database and starts the backend in a daemon thread.

    Args:
        paths: Paths of the installation.
        embedder: Optional embedder; tests pass a fake instead of the ONNX model.
        in_browser: True when the app is used in the browser: the interface then offers
            "Chiudi Dedalo", because closing the tab does not stop the server.

    Returns:
        The server, its thread and the URL of the app.
    """
    port = find_free_port()
    settings = load_settings(paths, port)
    if prepare_database(paths, settings):
        logger.info("Created a new database in %s", paths.database_file)
    # The server does not exist yet when the controls are built: they reach it through this box.
    running: dict[str, uvicorn.Server] = {}
    controls = _build_controls(paths, running, in_browser)
    app = create_app(settings, embedder=embedder, static_dir=paths.frontend_dist, desktop_controls=controls)

    # log_config=None keeps the logging configured by create_app() instead of uvicorn's own.
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    running["server"] = server
    thread = threading.Thread(target=server.run, name="dedalo-server", daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{port}/"


def _build_controls(paths: DesktopPaths, running: dict[str, uvicorn.Server], in_browser: bool) -> DesktopControls:
    """Builds the actions the interface of the desktop app can use.

    Args:
        paths: Paths of the installation.
        running: Box that will hold the server once it is created.
        in_browser: Whether the app is used in the browser (then it can quit by itself).

    Returns:
        The controls; ``start_update`` is None unless this is the installed Linux package.
    """

    def shutdown() -> None:
        running["server"].should_exit = True

    # The pkexec process of the update in progress and when it started: the interface asks for
    # the progress of THIS update, not the outcome of a previous one left in the status file.
    update: dict[str, Any] = {"process": None, "started_at": 0.0}

    def begin_update(package: Path, signature: Path, allow_downgrade: bool, confirmed_by: str) -> str:
        try:
            version = updater.check_update(
                package, signature, __version__, paths.update_public_key.read_text(encoding="utf-8").strip(), allow_downgrade
            )
        except updater.DowngradeNotConfirmed as older:
            raise DowngradeNotConfirmed(older.installed_version, older.version) from older
        except updater.UpdateRejected as rejection:
            raise ValueError(str(rejection)) from rejection
        if updater.parse_version(version) < updater.parse_version(__version__):
            logger.warning("Going back from %s to %s confirmed by %s", __version__, version, confirmed_by)
        update["started_at"] = time.time()
        update["process"] = updater.start_update(package, signature, allow_downgrade, confirmed_by)
        return version

    return DesktopControls(
        request_shutdown=shutdown if in_browser else None,
        start_update=begin_update if _updates_available(paths) else None,
        update_status=lambda: updater.progress(update["process"], update["started_at"]),
        updates_dir=paths.data / "updates",
    )


def _updates_available(paths: DesktopPaths) -> bool:
    """True only for the installed Linux package: needs polkit and the supplier's public key."""
    return (
        sys.platform.startswith("linux")
        and getattr(sys, "frozen", False)
        and shutil.which("pkexec") is not None
        and paths.update_public_key.is_file()
    )


def _run_install_update(
    paths: DesktopPaths, package: Path, signature: Path, allow_downgrade: bool = False, confirmed_by: str = ""
) -> int:
    """Runs the installation of an update (as administrator, started through pkexec).

    Args:
        paths: Paths of the installation (for the public key).
        package: The .deb chosen by the customer.
        signature: Its signature file.
        allow_downgrade: True if the expert confirmed installing an older version.
        confirmed_by: Dedalo user who started the update (for the history).

    Returns:
        The exit code of ``updater.install_update``.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        public_key = paths.update_public_key.read_text(encoding="utf-8").strip()
        return updater.install_update(package, signature, public_key, allow_downgrade=allow_downgrade, confirmed_by=confirmed_by)
    except (PermissionError, OSError) as error:
        print(f"Aggiornamento non eseguito: {error}", file=sys.stderr)
        return 1


def _open_running_instance(paths: DesktopPaths) -> bool:
    """Opens the browser on the copy of Dedalo that is already running.

    Args:
        paths: Paths of the installation (the running copy wrote its address in a file).

    Returns:
        True if the running copy answered and the browser was opened.
    """
    try:
        url = paths.url_file.read_text(encoding="utf-8").strip()
        with urllib.request.urlopen(f"{url}about", timeout=3):
            pass
    except (OSError, ValueError):
        return False
    webbrowser.open(url)
    return True


def wait_until_ready(server: uvicorn.Server, thread: threading.Thread, timeout: float) -> bool:
    """Waits until the server accepts requests (model loaded, embeddings warmed up).

    Args:
        server: Server started by start_server.
        thread: Thread running the server.
        timeout: Maximum seconds to wait.

    Returns:
        True if the server started, False if it failed or took too long.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.started:
            return True
        if not thread.is_alive():
            return False
        time.sleep(0.1)
    return False


def stop_server(server: uvicorn.Server, thread: threading.Thread) -> None:
    """Asks the server to stop and waits a few seconds for it.

    Args:
        server: Running server.
        thread: Thread running the server.
    """
    server.should_exit = True
    thread.join(timeout=10)


def find_free_port() -> int:
    """Returns a TCP port currently free on 127.0.0.1.

    A fixed port could be taken by another program; port 0 lets the system choose.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _run_in_window(paths: DesktopPaths) -> int:
    """Opens the native window and serves the app inside it."""
    import webview

    # WebView2 blocks downloads unless allowed: the CSV export and template need them.
    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(WINDOW_TITLE, html=LOADING_PAGE, width=1280, height=800, min_size=(900, 600))
    running: dict[str, tuple[uvicorn.Server, threading.Thread]] = {}

    def start_and_show() -> None:
        # Runs in a pywebview worker thread, so the window shows "Avvio in corso" meanwhile.
        try:
            server, thread, url = start_server(paths)
        except Exception as error:
            logger.exception("Dedalo could not start")
            window.load_html(_error_page(str(error), paths.log_file))
            return
        running["server"] = (server, thread)
        if wait_until_ready(server, thread, STARTUP_TIMEOUT_SECONDS):
            window.load_url(url)
        else:
            window.load_html(_error_page("il server non si è avviato", paths.log_file))

    webview.start(start_and_show)
    if "server" in running:
        stop_server(*running["server"])
    return 0


def _run_in_browser(paths: DesktopPaths) -> int:
    """Serves the app and opens it in the default browser until Ctrl+C."""
    server, thread, url = start_server(paths, in_browser=True)
    if not wait_until_ready(server, thread, STARTUP_TIMEOUT_SECONDS):
        print(f"Dedalo could not start: see {paths.log_file}", file=sys.stderr, flush=True)
        return 1
    paths.url_file.write_text(url, encoding="utf-8")
    # flush: when the output goes to a pipe or a file it is buffered, and whoever waits for
    # this line (a script, a log reader) would not see it until the app exits.
    print(f"Dedalo is running at {url} (data in {paths.data}). Press Ctrl+C to stop.", flush=True)
    webbrowser.open(url)
    try:
        while thread.is_alive():
            thread.join(timeout=0.5)
    except KeyboardInterrupt:
        stop_server(server, thread)
    finally:
        paths.url_file.unlink(missing_ok=True)
    return 0


def _redirect_missing_console(log_file: Path) -> None:
    """Sends output to the log file when the app runs without a console.

    A PyInstaller app built without console has sys.stdout and sys.stderr set to None,
    and uvicorn and logging fail as soon as they try to write to them.

    Args:
        log_file: File receiving the output.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    log_file.parent.mkdir(parents=True, exist_ok=True)
    # Line buffering: each log line reaches the file immediately, even if the app is killed.
    stream = open(log_file, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - kept open for the process lifetime
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _show_message(text: str) -> None:
    """Shows a message box on Windows, prints it elsewhere."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, WINDOW_TITLE, 0x40)
    else:
        print(text, file=sys.stderr)


def _error_page(reason: str, log_file: Path) -> str:
    """Builds the page shown in the window when the app cannot start."""
    return (
        f"<body style='{PAGE_STYLE}'><div><h1>Dedalo non si è avviato</h1>"
        f"<p>Motivo: {html.escape(reason)}</p><p>Dettagli nel file: {html.escape(str(log_file))}</p></div></body>"
    )
