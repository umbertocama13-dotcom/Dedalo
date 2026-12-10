"""Updates of the Linux package: signature check, package check and installation.

The supplier sends the customer a ``dedalo_X.Y.Z_amd64.deb`` and a signature file. The
customer picks both in the app ("Aggiorna da file"); the app asks for the administrator
password through polkit (``pkexec``) and runs ``dedalo --install-update`` as root. That
command is the only gate: it does not trust the app that started it.

What it checks, in this order, on a COPY of the files kept in a folder only root can
write (the user could otherwise swap the package after the check):

1. the Ed25519 signature of the package (the public key ships with the program, the
   private key stays with the supplier);
2. that the package is "dedalo" for this architecture;
3. that its version is higher than the installed one. A LOWER version (going back) is
   installed only when the expert confirmed it after reading the risks: the database may
   already be migrated, and then the older program refuses to start until the backup is
   restored. The same version is never reinstalled.

Every installation run by this command is appended to a history file only root can write
(``HISTORY_FILE``), so a confirmed downgrade always leaves a trace.

Only then it installs the package with apt. The running app is NOT stopped: it keeps
answering the interface, which shows the progress and, at the end, asks the customer to close
and reopen it. On Linux replacing the files of a running program is safe: the process keeps
using the copies it already opened, and during the installation it only runs code loaded at
startup (status and shutdown). The user's data (~/.local/share/dedalo) is never touched: the
new version migrates it at the next start, after the automatic backup of the database.

The signature covers the SHA-256 of the file, read in chunks (a package can weigh
hundreds of MB, and the library signs a whole message held in memory).
"""

import base64
import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

# "cryptography" is imported inside the functions that need it: the Windows package does not
# ship it, and the launcher imports this module on every platform.

logger = logging.getLogger(__name__)

PACKAGE_NAME = "dedalo"
# Where the package puts the program: run as root, through pkexec, to install an update.
INSTALL_BINARY = Path("/opt/dedalo/dedalo")
# Written by the root command, readable by everybody: the app shows it in the interface.
# Not in the user's folder: a root process must never write to a path the user controls.
STATUS_FILE = Path("/var/lib/dedalo/update-status.json")
# One line per installation, appended by the root command: who, from which version to which,
# whether it was a confirmed downgrade, and how it ended. Same folder, same reason as above.
HISTORY_FILE = Path("/var/lib/dedalo/update-history.log")
ACCEPTED_ARCHITECTURES = {"amd64", "all"}
# The digest is signed with a label, so a signature made for another purpose never validates.
SIGNED_LABEL = b"dedalo-update-v1\n"
CHUNK_BYTES = 1024 * 1024
# pkexec ends with these codes when the password dialog is dismissed or the user is not authorized.
PKEXEC_NOT_AUTHORIZED = {126, 127}
_VERSION_PATTERN = re.compile(r"^\d+(\.\d+)*$")


class UpdateRejected(Exception):
    """The update must not be installed; the message is shown to the customer (Italian)."""


class DowngradeNotConfirmed(UpdateRejected):
    """The package is older than the installed version, and going back was not confirmed."""

    def __init__(self, installed_version: str, version: str) -> None:
        super().__init__(
            f"La versione {version} è più vecchia di quella installata ({installed_version}): "
            "per tornare indietro serve una conferma."
        )
        self.installed_version = installed_version
        self.version = version


# --- Keys and signature ------------------------------------------------------------------


def generate_key_pair() -> tuple[str, str]:
    """Creates an Ed25519 key pair.

    Returns:
        The private and the public key, each as base64 text of the 32 raw bytes.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private = Ed25519PrivateKey.generate()
    private_bytes = private.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    public_bytes = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(private_bytes).decode(), base64.b64encode(public_bytes).decode()


def sign_package(package: Path, private_key_b64: str) -> str:
    """Signs a package file.

    Args:
        package: The .deb to sign.
        private_key_b64: Private key as made by ``generate_key_pair``.

    Returns:
        The signature as base64 text, to be saved next to the package.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key_b64))
    return base64.b64encode(private.sign(_signed_message(package))).decode()


def verify_signature(package: Path, signature_b64: str, public_key_b64: str) -> None:
    """Checks the signature of a package.

    Args:
        package: The .deb received by the customer.
        signature_b64: Content of the signature file.
        public_key_b64: Public key that ships with the program.

    Raises:
        UpdateRejected: If the signature is not valid for this file and this key.
    """
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        public = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
        public.verify(base64.b64decode(signature_b64.strip()), _signed_message(package))
    except (InvalidSignature, ValueError):
        # A damaged signature file, a damaged package and a package not made by the
        # supplier all look the same here, and all mean: do not install.
        raise UpdateRejected(
            "La firma non è valida: il file è danneggiato oppure non proviene dal fornitore di Dedalo. "
            "Non è stato installato nulla."
        ) from None


def _signed_message(package: Path) -> bytes:
    """Returns the label followed by the SHA-256 digest of the file (read in chunks)."""
    digest = hashlib.sha256()
    with package.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            digest.update(chunk)
    return SIGNED_LABEL + digest.digest()


# --- The package -------------------------------------------------------------------------


def read_package_info(package: Path) -> dict[str, str]:
    """Reads name, version and architecture of a .deb with dpkg-deb.

    Args:
        package: The .deb file.

    Returns:
        Dict with Package, Version and Architecture.

    Raises:
        UpdateRejected: If the file is not a valid Debian package.
    """
    result = subprocess.run(
        ["dpkg-deb", "-f", str(package), "Package", "Version", "Architecture"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise UpdateRejected("Il file scelto non è un pacchetto .deb valido.")
    info = {}
    for line in result.stdout.splitlines():
        key, _, value = line.partition(":")
        info[key.strip()] = value.strip()
    return info


def parse_version(version: str) -> tuple[int, ...]:
    """Turns "2.10.0" into (2, 10, 0), so that 2.10.0 is higher than 2.9.0.

    Args:
        version: Dotted numbers only.

    Returns:
        The numbers.

    Raises:
        UpdateRejected: If the version is not made of dotted numbers (Dedalo versions are).
    """
    if not _VERSION_PATTERN.match(version):
        raise UpdateRejected(f"Versione «{version}» non riconosciuta.")
    return tuple(int(part) for part in version.split("."))


def check_update(
    package: Path, signature: Path, installed_version: str, public_key_b64: str, allow_downgrade: bool = False
) -> str:
    """Decides whether an update can be installed.

    Args:
        package: The .deb.
        signature: Its signature file.
        installed_version: Version of Dedalo that is installed now.
        public_key_b64: Public key that ships with the program.
        allow_downgrade: True once the expert confirmed going back to an older version.

    Returns:
        The version of the package.

    Raises:
        DowngradeNotConfirmed: If the package is older and ``allow_downgrade`` is False.
        UpdateRejected: With the reason, if the update must not be installed.
    """
    verify_signature(package, signature.read_text(encoding="utf-8"), public_key_b64)
    info = read_package_info(package)
    if info.get("Package") != PACKAGE_NAME:
        raise UpdateRejected(f"Il pacchetto è «{info.get('Package')}», non «{PACKAGE_NAME}».")
    if info.get("Architecture") not in ACCEPTED_ARCHITECTURES:
        raise UpdateRejected(f"Il pacchetto è per un'architettura diversa ({info.get('Architecture')}).")
    new_version = info.get("Version", "")
    if parse_version(new_version) < parse_version(installed_version) and not allow_downgrade:
        raise DowngradeNotConfirmed(installed_version, new_version)
    if parse_version(new_version) == parse_version(installed_version):
        raise UpdateRejected(f"La versione {new_version} è già installata.")
    return new_version


# --- The command run as root -------------------------------------------------------------


def install_update(
    package: Path,
    signature: Path,
    public_key_b64: str,
    status_file: Path = STATUS_FILE,
    installed_version: str | None = None,
    allow_downgrade: bool = False,
    confirmed_by: str = "",
    history_file: Path = HISTORY_FILE,
) -> int:
    """Verifies and installs an update. Runs as root (``dedalo --install-update``).

    Args:
        package: The .deb chosen by the customer.
        signature: Its signature file.
        public_key_b64: Public key that ships with the program.
        status_file: Where the progress is written for the interface.
        installed_version: Installed version; read from dpkg when None.
        allow_downgrade: True if the expert confirmed installing an older version.
        confirmed_by: Dedalo user who started the update, written to the history.
        history_file: Where every installation is recorded.

    Returns:
        0 on success, 2 if the update was rejected, 1 if the installation failed.
    """
    if os.geteuid() != 0:
        raise PermissionError("install_update must run as root")
    installed = installed_version or _installed_version()
    # A folder only root can enter: from here on nothing the user can change is trusted.
    with tempfile.TemporaryDirectory(prefix="dedalo-update-", dir="/var/tmp") as tmp:
        os.chmod(tmp, 0o700)
        package_copy, signature_copy = Path(tmp) / "dedalo.deb", Path(tmp) / "dedalo.sig"
        try:
            _write_status(status_file, "verifying", "Verifica dell'aggiornamento...")
            shutil.copyfile(package, package_copy)
            shutil.copyfile(signature, signature_copy)
            version = check_update(package_copy, signature_copy, installed, public_key_b64, allow_downgrade)
        except UpdateRejected as rejection:
            _write_status(status_file, "error", str(rejection))
            return 2
        except OSError as error:
            _write_status(status_file, "error", f"Impossibile leggere i file dell'aggiornamento: {error}")
            return 2

        downgrade = parse_version(version) < parse_version(installed)
        record = {"installed": installed, "version": version, "downgrade": downgrade, "confirmed_by": confirmed_by}
        _write_status(status_file, "installing", f"Installazione della versione {version}...")
        # apt resolves dependencies and replaces the files; the user's data is outside the package.
        # apt refuses an older version unless told explicitly: only after the expert's confirmation.
        result = subprocess.run(
            ["apt-get", "install", "-y", *(["--allow-downgrades"] if downgrade else []), str(package_copy)],
            capture_output=True,
            text=True,
            env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"},
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ["errore sconosciuto"]
            _write_status(status_file, "error", f"Installazione non riuscita: {detail[0]}")
            _append_history(history_file, history_line(**record, outcome="non riuscito"))
            return 1
    _append_history(history_file, history_line(**record, outcome="installato"))
    _write_status(status_file, "done", f"Dedalo {version} installato: chiudi e riapri l'applicazione.")
    return 0


def read_status(status_file: Path = STATUS_FILE) -> dict[str, Any]:
    """Reads the progress of the last update.

    Args:
        status_file: File written by ``install_update``.

    Returns:
        {"state": "idle" | "verifying" | "installing" | "done" | "error", "message": str}.
    """
    try:
        return json.loads(status_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "idle", "message": ""}


def progress(process: subprocess.Popen[bytes] | None, started_at: float, status_file: Path = STATUS_FILE) -> dict[str, Any]:
    """Tells the interface how the update started by this app is going.

    The status file keeps the outcome of the previous update until the new one writes it:
    only a file written after ``started_at`` belongs to this update.

    Args:
        process: The pkexec process of ``start_update``, or None if no update was started.
        started_at: When it was started (time.time()).
        status_file: File written by ``install_update``.

    Returns:
        {"state": ..., "message": ...}; "waiting" while the administrator password is asked.
    """
    if process is None:
        return read_status(status_file)
    try:
        fresh = status_file.stat().st_mtime >= started_at
    except OSError:
        fresh = False
    status = read_status(status_file) if fresh else None
    returncode = process.poll()
    if returncode is None:
        return status or {"state": "waiting", "message": "In attesa della password di amministratore."}
    if status is not None and status["state"] in ("done", "error"):
        return status
    if returncode in PKEXEC_NOT_AUTHORIZED:
        return {"state": "error", "message": "Password non inserita: l'aggiornamento non è stato installato."}
    return {"state": "error", "message": f"L'aggiornamento si è interrotto (codice {returncode}): nulla è stato installato."}


def update_command(
    package: Path, signature: Path, allow_downgrade: bool = False, confirmed_by: str = "", polkit_tool: str = "pkexec"
) -> list[str]:
    """Builds the command that installs an update as administrator, through polkit.

    Args:
        package: The .deb chosen by the customer.
        signature: Its signature file.
        allow_downgrade: True if the expert confirmed installing an older version.
        confirmed_by: Dedalo user who started the update (for the history).
        polkit_tool: The command that asks for the password (``pkexec``).

    Returns:
        The argument list (never a shell string: a file name cannot run anything else).
    """
    command = [polkit_tool, str(INSTALL_BINARY), "--install-update", str(package), str(signature)]
    if allow_downgrade:
        command.append("--allow-downgrade")
    if confirmed_by:
        command += ["--confirmed-by", safe_username(confirmed_by)]
    return command


def start_update(
    package: Path, signature: Path, allow_downgrade: bool = False, confirmed_by: str = "", polkit_tool: str = "pkexec"
) -> subprocess.Popen[bytes]:
    """Launches the installation through polkit, which asks the administrator password.

    Args:
        package: The .deb chosen by the customer.
        signature: Its signature file.
        allow_downgrade: True if the expert confirmed installing an older version.
        confirmed_by: Dedalo user who started the update (for the history).
        polkit_tool: The command that asks for the password (``pkexec``).

    Returns:
        The running process; it ends when the installation ends (the app keeps running).
    """
    return subprocess.Popen(update_command(package, signature, allow_downgrade, confirmed_by, polkit_tool), start_new_session=True)


def safe_username(name: str) -> str:
    """Keeps only the characters a Dedalo username may have, so the history stays one clean line."""
    return re.sub(r"[^A-Za-z0-9._-]", "", name)[:50] or "-"


def history_line(
    installed: str, version: str, downgrade: bool, confirmed_by: str, outcome: str, os_user: str | None = None, when: datetime.datetime | None = None
) -> str:
    """Formats one line of the update history.

    Args:
        installed: Version installed before.
        version: Version of the package.
        downgrade: True when going back to an older version (always a confirmed one).
        confirmed_by: Dedalo user who started the update.
        outcome: "installato" or "non riuscito".
        os_user: User of the PC who gave the administrator password; from pkexec when None.
        when: Time of the record; now when None.

    Returns:
        The line, without the final newline.
    """
    moment = (when or datetime.datetime.now()).isoformat(timespec="seconds")
    kind = "RITORNO A VERSIONE PRECEDENTE CONFERMATO" if downgrade else "aggiornamento"
    user = os_user if os_user is not None else _pkexec_user()
    return (
        f"{moment} {kind}: {installed} -> {version}, esito: {outcome}, "
        f"utente del PC: {user}, confermato in Dedalo da: {safe_username(confirmed_by)}"
    )


def _pkexec_user() -> str:
    """Name of the user who started pkexec (it sets PKEXEC_UID), or "?" if unknown."""
    # Imported here: pwd exists only on Unix, and the Windows launcher imports this module too.
    import pwd

    try:
        return pwd.getpwuid(int(os.environ["PKEXEC_UID"])).pw_name
    except (KeyError, ValueError):
        return "?"


def _append_history(history_file: Path, line: str) -> None:
    """Appends a line to the update history (world-readable, written by root only)."""
    history_file.parent.mkdir(parents=True, exist_ok=True)
    with history_file.open("a", encoding="utf-8") as history:
        history.write(line + "\n")
    history_file.chmod(0o644)
    logger.info("Update history: %s", line)


def _installed_version() -> str:
    """Asks dpkg which version of Dedalo is installed."""
    result = subprocess.run(
        ["dpkg-query", "-W", "-f=${Version}", PACKAGE_NAME], capture_output=True, text=True, check=False
    )
    if result.returncode != 0 or not result.stdout:
        raise UpdateRejected("Dedalo non risulta installato come pacchetto: l'aggiornamento da file non è disponibile.")
    return result.stdout.strip()


def _write_status(status_file: Path, state: str, message: str) -> None:
    """Writes the progress where the interface can read it (world-readable)."""
    status_file.parent.mkdir(parents=True, exist_ok=True)
    status_file.write_text(json.dumps({"state": state, "message": message}, ensure_ascii=False), encoding="utf-8")
    status_file.chmod(0o644)
    logger.info("Update %s: %s", state, message)
