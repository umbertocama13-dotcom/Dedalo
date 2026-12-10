"""Update from a signed file (Linux package): signature, package checks and the routes.

The .deb files are real (tiny, built with dpkg-deb). The root-only part, the installation
itself, is covered by the container test of packaging/linux/BUILD.md.
"""

import base64
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.desktop_controls import DesktopControls, DowngradeNotConfirmed
from desktop import updater


@pytest.fixture(scope="module")
def keys() -> tuple[str, str]:
    return updater.generate_key_pair()


def make_deb(directory: Path, version: str = "2.2.0", package: str = "dedalo", architecture: str = "amd64") -> Path:
    """Builds a real, empty .deb with the given control fields."""
    root = directory / f"{package}-{version}-{architecture}"
    (root / "DEBIAN").mkdir(parents=True)
    (root / "DEBIAN" / "control").write_text(
        f"Package: {package}\nVersion: {version}\nArchitecture: {architecture}\nMaintainer: t <t@example.com>\n"
        "Description: test package\n",
        encoding="utf-8",
    )
    deb = directory / f"{package}_{version}_{architecture}.deb"
    subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(root), str(deb)], check=True, capture_output=True)
    return deb


def sign(deb: Path, private_key: str) -> Path:
    signature = deb.with_suffix(".sig")
    signature.write_text(updater.sign_package(deb, private_key), encoding="utf-8")
    return signature


# --- Signature ------------------------------------------------------------------------------


def test_a_package_signed_with_the_suppliers_key_is_accepted(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path)

    assert updater.check_update(deb, sign(deb, private), "2.1.0", public) == "2.2.0"


def test_a_signature_of_another_key_is_rejected(tmp_path: Path, keys: tuple[str, str]) -> None:
    _, public = keys
    other_private, _ = updater.generate_key_pair()
    deb = make_deb(tmp_path)

    with pytest.raises(updater.UpdateRejected, match="firma non è valida"):
        updater.check_update(deb, sign(deb, other_private), "2.1.0", public)


def test_a_modified_package_is_rejected(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path)
    signature = sign(deb, private)
    deb.write_bytes(deb.read_bytes() + b"x")

    with pytest.raises(updater.UpdateRejected, match="firma non è valida"):
        updater.check_update(deb, signature, "2.1.0", public)


def test_a_damaged_signature_file_is_rejected_not_a_crash(tmp_path: Path, keys: tuple[str, str]) -> None:
    _, public = keys
    deb = make_deb(tmp_path)
    for content in ("", "non-è-base64!!", base64.b64encode(b"corta").decode()):
        signature = tmp_path / "x.sig"
        signature.write_text(content, encoding="utf-8")
        with pytest.raises(updater.UpdateRejected):
            updater.check_update(deb, signature, "2.1.0", public)


# --- The package ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("version", "installed", "message"),
    [
        ("2.0.0", "2.1.0", "più vecchia"),
        ("2.1.0", "2.1.0", "già installata"),
        ("2.9.0", "2.10.0", "più vecchia"),  # numbers, not text: 2.9 < 2.10
    ],
)
def test_only_a_higher_version_is_installed(
    tmp_path: Path, keys: tuple[str, str], version: str, installed: str, message: str
) -> None:
    private, public = keys
    deb = make_deb(tmp_path, version=version)

    with pytest.raises(updater.UpdateRejected, match=message):
        updater.check_update(deb, sign(deb, private), installed, public)


def test_an_older_version_needs_a_confirmation(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path, version="1.0.0")
    signature = sign(deb, private)

    with pytest.raises(updater.DowngradeNotConfirmed) as refused:
        updater.check_update(deb, signature, "3.0.4", public)

    assert (refused.value.installed_version, refused.value.version) == ("3.0.4", "1.0.0")
    assert updater.check_update(deb, signature, "3.0.4", public, allow_downgrade=True) == "1.0.0"


def test_the_same_version_is_refused_even_when_going_back_is_allowed(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path, version="1.0.0")

    with pytest.raises(updater.UpdateRejected, match="già installata"):
        updater.check_update(deb, sign(deb, private), "1.0.0", public, allow_downgrade=True)


def test_a_confirmed_downgrade_still_needs_a_valid_signature(tmp_path: Path, keys: tuple[str, str]) -> None:
    _, public = keys
    other_private, _ = updater.generate_key_pair()
    deb = make_deb(tmp_path, version="1.0.0")

    with pytest.raises(updater.UpdateRejected):
        updater.check_update(deb, sign(deb, other_private), "3.0.4", public, allow_downgrade=True)


def test_a_higher_two_digit_version_is_accepted(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path, version="2.10.0")

    assert updater.check_update(deb, sign(deb, private), "2.9.0", public) == "2.10.0"


def test_another_package_or_architecture_is_rejected_even_if_signed(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    other_name = make_deb(tmp_path, package="altro-programma")
    other_arch = make_deb(tmp_path, architecture="arm64")

    with pytest.raises(updater.UpdateRejected, match="non «dedalo»"):
        updater.check_update(other_name, sign(other_name, private), "2.1.0", public)
    with pytest.raises(updater.UpdateRejected, match="architettura"):
        updater.check_update(other_arch, sign(other_arch, private), "2.1.0", public)


def test_a_file_that_is_not_a_deb_is_rejected(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    fake = tmp_path / "finto.deb"
    fake.write_text("non sono un pacchetto", encoding="utf-8")

    with pytest.raises(updater.UpdateRejected, match="non è un pacchetto"):
        updater.check_update(fake, sign(fake, private), "2.1.0", public)


def test_an_unrecognised_version_is_rejected(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path, version="2.2.0~rc1")

    with pytest.raises(updater.UpdateRejected, match="non riconosciuta"):
        updater.check_update(deb, sign(deb, private), "2.1.0", public)


def test_the_command_that_installs_refuses_to_run_without_root(tmp_path: Path, keys: tuple[str, str]) -> None:
    private, public = keys
    deb = make_deb(tmp_path)

    with pytest.raises(PermissionError):
        updater.install_update(deb, sign(deb, private), public, status_file=tmp_path / "status.json")


def test_status_defaults_to_idle_and_reads_what_was_written(tmp_path: Path) -> None:
    status = tmp_path / "status.json"
    assert updater.read_status(status) == {"state": "idle", "message": ""}

    updater._write_status(status, "installing", "in corso")

    assert updater.read_status(status) == {"state": "installing", "message": "in corso"}


# --- Command, history ------------------------------------------------------------------------


def test_the_command_asks_to_go_back_only_when_confirmed(tmp_path: Path) -> None:
    deb, sig = tmp_path / "a.deb", tmp_path / "a.sig"

    plain = updater.update_command(deb, sig)
    back = updater.update_command(deb, sig, allow_downgrade=True, confirmed_by="umberto")

    assert plain == ["pkexec", "/opt/dedalo/dedalo", "--install-update", str(deb), str(sig)]
    assert back == [*plain, "--allow-downgrade", "--confirmed-by", "umberto"]


def test_the_name_written_to_the_history_cannot_break_the_line() -> None:
    assert updater.safe_username("mario.rossi") == "mario.rossi"
    assert updater.safe_username("evil\n2026 aggiornamento: falso") == "evil2026aggiornamentofalso"
    assert updater.safe_username("") == "-"


def test_a_confirmed_downgrade_is_marked_in_the_history(tmp_path: Path) -> None:
    import datetime

    when = datetime.datetime(2026, 12, 10, 12, 0, 0)
    history = tmp_path / "update-history.log"

    updater._append_history(history, updater.history_line("1.0.0", "1.0.1", False, "umberto", "installato", "umberto", when))
    updater._append_history(history, updater.history_line("1.0.1", "1.0.0", True, "umberto", "installato", "umberto", when))

    assert history.read_text(encoding="utf-8").splitlines() == [
        "2026-12-10T12:00:00 aggiornamento: 1.0.0 -> 1.0.1, esito: installato, utente del PC: umberto, confermato in Dedalo da: umberto",
        "2026-12-10T12:00:00 RITORNO A VERSIONE PRECEDENTE CONFERMATO: 1.0.1 -> 1.0.0, esito: installato, "
        "utente del PC: umberto, confermato in Dedalo da: umberto",
    ]
    assert oct(history.stat().st_mode & 0o777) == "0o644"


# --- Progress of the update started by the app ------------------------------------------------


class FakePkexec:
    """Stands in for the pkexec process: None while it runs, then its exit code."""

    def __init__(self, returncode: int | None) -> None:
        self.returncode = returncode

    def poll(self) -> int | None:
        return self.returncode


def write_status_at(status: Path, state: str, message: str, when: float) -> None:
    updater._write_status(status, state, message)
    os.utime(status, (when, when))


def test_progress_ignores_the_outcome_of_the_previous_update(tmp_path: Path) -> None:
    # Real case: the file still says "3.0.2 installed" when the 3.0.3 update starts.
    status = tmp_path / "status.json"
    write_status_at(status, "done", "Dedalo 3.0.2 installato", when=1000.0)

    assert updater.progress(FakePkexec(None), started_at=2000.0, status_file=status)["state"] == "waiting"


def test_progress_follows_the_installation_once_it_writes_the_file(tmp_path: Path) -> None:
    status = tmp_path / "status.json"
    write_status_at(status, "installing", "Installazione della versione 3.0.3...", when=2001.0)

    assert updater.progress(FakePkexec(None), 2000.0, status)["state"] == "installing"
    write_status_at(status, "done", "Dedalo 3.0.3 installato", when=2050.0)
    assert updater.progress(FakePkexec(0), 2000.0, status) == {"state": "done", "message": "Dedalo 3.0.3 installato"}


def test_progress_reports_a_cancelled_password(tmp_path: Path) -> None:
    status = tmp_path / "status.json"
    write_status_at(status, "done", "Dedalo 3.0.2 installato", when=1000.0)

    result = updater.progress(FakePkexec(126), 2000.0, status)

    assert result["state"] == "error"
    assert "Password non inserita" in result["message"]


def test_progress_reports_an_installer_that_stopped_without_an_outcome(tmp_path: Path) -> None:
    status = tmp_path / "status.json"
    write_status_at(status, "installing", "in corso", when=2001.0)

    result = updater.progress(FakePkexec(1), 2000.0, status)

    assert (result["state"], "codice 1" in result["message"]) == ("error", True)


def test_progress_without_an_update_reads_the_file(tmp_path: Path) -> None:
    status = tmp_path / "status.json"

    assert updater.progress(None, 0.0, status) == {"state": "idle", "message": ""}


def test_the_status_file_keeps_accented_text_readable(tmp_path: Path) -> None:
    # Readable in the file itself (and for anyone who greps the log), not as \u00e8 escapes.
    status = tmp_path / "status.json"

    updater._write_status(status, "error", "La firma non è valida")

    assert "La firma non è valida" in status.read_text(encoding="utf-8")


# --- Routes ------------------------------------------------------------------------------------


def controls(tmp_path: Path, started: list[Any], reject: str | None = None, older: bool = False) -> DesktopControls:
    def begin(package: Path, signature: Path, allow_downgrade: bool, confirmed_by: str) -> str:
        if reject:
            raise ValueError(reject)
        if older and not allow_downgrade:
            raise DowngradeNotConfirmed("3.0.4", "1.0.0")
        started.append((package, signature) if not older else (allow_downgrade, confirmed_by))
        return "1.0.0" if older else "2.2.0"

    return DesktopControls(
        request_shutdown=lambda: started.append((Path("shutdown"), Path("shutdown"))),
        start_update=begin,
        update_status=lambda: {"state": "idle", "message": ""},
        updates_dir=tmp_path / "updates",
    )


@pytest.fixture
def desktop_client(app: Any, client: TestClient, tmp_path: Path) -> Any:
    original = app.state.desktop_controls
    yield lambda **kwargs: setattr(app.state, "desktop_controls", controls(tmp_path, **kwargs)) or client
    app.state.desktop_controls = original


def test_on_a_server_install_the_desktop_routes_do_not_exist(client: TestClient, expert_headers: dict[str, str]) -> None:
    assert client.get("/about").json() == {"version": client.get("/about").json()["version"], "can_shutdown": False, "can_update": False}
    assert client.post("/app/shutdown", headers=expert_headers).status_code == 404
    assert client.get("/app/update/status", headers=expert_headers).status_code == 404


def test_about_reports_what_the_desktop_can_do(desktop_client: Any) -> None:
    started: list = []
    client = desktop_client(started=started)

    about = client.get("/about").json()

    assert (about["can_shutdown"], about["can_update"]) == (True, True)
    assert about["version"].count(".") == 2


def test_shutdown_needs_a_logged_in_user(desktop_client: Any, operator_headers: dict[str, str]) -> None:
    started: list = []
    client = desktop_client(started=started)

    assert client.post("/app/shutdown").status_code == 401
    assert client.post("/app/shutdown", headers=operator_headers).status_code == 200
    assert started == [(Path("shutdown"), Path("shutdown"))]


def test_an_update_needs_an_expert_and_both_files(
    desktop_client: Any, operator_headers: dict[str, str], expert_headers: dict[str, str]
) -> None:
    started: list = []
    client = desktop_client(started=started)
    files = {"package": ("a.deb", b"deb"), "signature": ("a.sig", b"sig")}

    assert client.post("/app/update", files=files, headers=operator_headers).status_code == 403
    assert client.post("/app/update", files={"package": ("a.deb", b"deb")}, headers=expert_headers).status_code == 400
    assert started == []

    accepted = client.post("/app/update", files=files, headers=expert_headers)

    assert (accepted.status_code, accepted.json()) == (202, {"version": "2.2.0"})
    package, signature = started[0]
    assert (package.read_bytes(), signature.read_bytes()) == (b"deb", b"sig")


def test_a_rejected_update_is_a_400_with_the_reason_and_leaves_no_files(
    desktop_client: Any, expert_headers: dict[str, str], tmp_path: Path
) -> None:
    client = desktop_client(started=[], reject="La firma non è valida")
    files = {"package": ("a.deb", b"deb"), "signature": ("a.sig", b"sig")}

    response = client.post("/app/update", files=files, headers=expert_headers)

    assert (response.status_code, response.json()["detail"]) == (400, "La firma non è valida")
    assert list((tmp_path / "updates").iterdir()) == []


def test_an_older_version_answers_409_until_confirmed(desktop_client: Any, expert_headers: dict[str, str], tmp_path: Path) -> None:
    started: list = []
    client = desktop_client(started=started, older=True)
    files = {"package": ("a.deb", b"deb"), "signature": ("a.sig", b"sig")}

    refused = client.post("/app/update", files=files, headers=expert_headers)

    assert refused.status_code == 409
    assert refused.json()["detail"] == {
        "message": "La versione 1.0.0 è più vecchia di quella installata (3.0.4).",
        "installed_version": "3.0.4",
        "version": "1.0.0",
    }
    assert started == [] and list((tmp_path / "updates").iterdir()) == []

    confirmed = client.post("/app/update", files=files, data={"allow_downgrade": "true"}, headers=expert_headers)

    assert (confirmed.status_code, confirmed.json()) == (202, {"version": "1.0.0"})
    assert started == [(True, "expert_demo")]
