"""Output models of the system routes (version, shutdown, updates)."""

from typing import Literal

from pydantic import BaseModel


class AboutOut(BaseModel):
    """What the interface needs to know about the running program."""

    version: str
    # Show the "Chiudi Dedalo" button (the desktop app in the browser).
    can_shutdown: bool
    # Show "Aggiorna da file" (the Linux package).
    can_update: bool


class UpdateStatus(BaseModel):
    """Progress of the last update."""

    # "waiting": the administrator password is being asked; "done": installed, the app must be
    # closed and reopened to run the new version.
    state: Literal["idle", "waiting", "verifying", "installing", "done", "error"]
    message: str


class UpdateStarted(BaseModel):
    """The update was accepted and the administrator password is being asked."""

    version: str
