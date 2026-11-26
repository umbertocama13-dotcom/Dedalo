"""What only the desktop app can do: quit itself and install an update.

The launcher builds this object and gives it to ``create_app``; a server install has none,
so the routes of app/routes/system.py answer 404 there. The functions are passed in
instead of imported, so the backend does not depend on the desktop package.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class DesktopControls:
    """Actions and state offered to the interface of the desktop app."""

    # Stops the server (closing the browser tab does not).
    request_shutdown: Callable[[], None] | None
    # Checks an update and starts its installation; None where updates are not available.
    # Raises ValueError with a message for the customer if the update is rejected.
    start_update: Callable[[Path, Path], str] | None
    update_status: Callable[[], dict[str, Any]]
    # Folder (in the user's data) where the uploaded files wait.
    updates_dir: Path
