"""Where the desktop app finds its read-only resources and keeps the user's data.

Resources (frontend build, migrations, SQL seed, sample CSV, ONNX model) use the same relative
layout in the repository and in the PyInstaller bundle, so one set of paths serves both.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

MODEL_FOLDER = "sentence-bert-base-italian-xxl-uncased"
# Where the dedalo-modello package puts the model.
SYSTEM_MODEL_DIR = Path("/usr/share/dedalo-modello")


@dataclass(frozen=True)
class DesktopPaths:
    """Resource and data locations of one desktop installation."""

    resources: Path
    data: Path

    @property
    def database_file(self) -> Path:
        return self.data / "dedalo.db"

    @property
    def env_file(self) -> Path:
        return self.data / "dedalo.env"

    @property
    def log_file(self) -> Path:
        return self.data / "logs" / "dedalo.log"

    @property
    def lock_file(self) -> Path:
        return self.data / "dedalo.lock"

    @property
    def migrations_dir(self) -> Path:
        # The schema lives only in the Alembic migrations (env.py + versions/), bundled as files
        # because Alembic loads them from disk by path, not through the import system.
        return self.resources / "backend" / "migrations"

    @property
    def catalog_seed(self) -> Path:
        return self.resources / "database" / "seed_catalog.sql"

    @property
    def sample_csv(self) -> Path:
        return self.resources / "database" / "sample_diagnostics.csv"

    @property
    def sample_registry_csv(self) -> Path:
        return self.resources / "database" / "sample_registry.csv"

    @property
    def sample_problems_csv(self) -> Path:
        return self.resources / "database" / "sample_problems.csv"

    @property
    def frontend_dist(self) -> Path:
        return self.resources / "frontend" / "dist"

    @property
    def update_public_key(self) -> Path:
        # Public half of the key that signs the updates; absent in development, and then
        # the update from file is not offered.
        return self.resources / "update_public_key.txt"

    @property
    def url_file(self) -> Path:
        return self.data / "dedalo.url"

    @property
    def model_dir(self) -> Path:
        bundled = self.resources / "backend" / "models" / MODEL_FOLDER
        # On Linux the model is a package of its own (dedalo-modello): it weighs ~420 MB and
        # almost never changes, so an update of the program does not have to carry it.
        system = SYSTEM_MODEL_DIR / MODEL_FOLDER
        return system if system.exists() and not bundled.exists() else bundled


def resource_dir() -> Path:
    """Returns the folder holding the bundled resources.

    Returns:
        PyInstaller's extraction folder when packaged, otherwise the repository root.
    """
    # PyInstaller sets sys._MEIPASS to the folder where the bundled files live.
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle is not None:
        return Path(bundle)
    return Path(__file__).resolve().parents[2]


def user_data_dir() -> Path:
    """Returns the per-user folder for database, configuration and logs.

    DEDALO_DATA_DIR overrides it, e.g. to try the app without touching a real installation.

    Returns:
        %LOCALAPPDATA%\\Dedalo on Windows, $XDG_DATA_HOME/dedalo (or ~/.local/share/dedalo) elsewhere.
    """
    override = os.environ.get("DEDALO_DATA_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Dedalo"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "dedalo"


def get_paths() -> DesktopPaths:
    """Returns the paths of the current installation."""
    return DesktopPaths(resources=resource_dir(), data=user_data_dir())
