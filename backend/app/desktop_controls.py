"""What only the desktop app can do: quit itself and install an update.

The launcher builds this object and gives it to ``create_app``; a server install has none,
so the routes of app/routes/system.py answer 404 there. The functions are passed in
instead of imported, so the backend does not depend on the desktop package.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class DowngradeNotConfirmed(Exception):
    """The update is an older version: the interface must ask the expert to confirm it."""

    def __init__(self, installed_version: str, version: str) -> None:
        super().__init__(f"{version} is older than the installed {installed_version}")
        self.installed_version = installed_version
        self.version = version


@dataclass(frozen=True)
class DesktopControls:
    """Actions and state offered to the interface of the desktop app."""

    # Stops the server (closing the browser tab does not).
    request_shutdown: Callable[[], None] | None
    # Checks an update and starts its installation: (package, signature, allow_downgrade,
    # Dedalo username) -> version. None where updates are not available. Raises
    # DowngradeNotConfirmed for an older version not yet confirmed, ValueError with a message
    # for the customer if the update is rejected.
    start_update: Callable[[Path, Path, bool, str], str] | None
    update_status: Callable[[], dict[str, Any]]
    # Folder (in the user's data) where the uploaded files wait.
    updates_dir: Path
