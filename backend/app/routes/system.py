"""System routes: version, quit (desktop app) and update from file (Linux package).

/about is public: the login page can show the version. The others exist only when the
launcher gave the app its DesktopControls; on a server install they answer 404.
"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status

from app.dependencies import CurrentUser, ExpertUser
from app.desktop_controls import DesktopControls
from app.schemas.common import MessageResponse
from app.schemas.system import AboutOut, UpdateStarted, UpdateStatus
from app.version import __version__

router = APIRouter(tags=["system"])

# A package with the program (the model is a separate package): generous, but not unlimited.
MAX_UPDATE_BYTES = 1_000_000_000
MAX_SIGNATURE_BYTES = 4096
CHUNK_BYTES = 1024 * 1024


def _controls(request: Request) -> DesktopControls:
    """Returns the desktop controls, or 404 on a server install."""
    controls: DesktopControls | None = getattr(request.app.state, "desktop_controls", None)
    if controls is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available in this installation")
    return controls


@router.get("/about", response_model=AboutOut)
def about(request: Request) -> AboutOut:
    """Version of the program and which desktop functions are available."""
    controls: DesktopControls | None = getattr(request.app.state, "desktop_controls", None)
    return AboutOut(
        version=__version__,
        can_shutdown=controls is not None and controls.request_shutdown is not None,
        can_update=controls is not None and controls.start_update is not None,
    )


@router.post("/app/shutdown", response_model=MessageResponse)
def shutdown(request: Request, _: CurrentUser) -> MessageResponse:
    """Stops the program (desktop app in the browser); any logged-in user may."""
    controls = _controls(request)
    if controls.request_shutdown is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available in this installation")
    controls.request_shutdown()
    return MessageResponse(message="Dedalo is closing")


@router.post("/app/update", response_model=UpdateStarted, status_code=status.HTTP_202_ACCEPTED)
def start_update(
    request: Request,
    _: ExpertUser,
    package: Annotated[UploadFile, File(description="The .deb received from the supplier")],
    signature: Annotated[UploadFile, File(description="Its signature file")],
) -> UpdateStarted:
    """Checks the update and starts its installation (expert only).

    The signature is checked here to answer at once, before asking for the password; the
    command that installs checks it again as administrator, and that one is what counts.
    """
    controls = _controls(request)
    if controls.start_update is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available in this installation")
    controls.updates_dir.mkdir(parents=True, exist_ok=True)
    package_path = controls.updates_dir / "dedalo-update.deb"
    signature_path = controls.updates_dir / "dedalo-update.sig"
    _save_upload(package, package_path, MAX_UPDATE_BYTES)
    _save_upload(signature, signature_path, MAX_SIGNATURE_BYTES)
    try:
        version = controls.start_update(package_path, signature_path)
    except ValueError as rejection:
        package_path.unlink(missing_ok=True)
        signature_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(rejection)) from rejection
    return UpdateStarted(version=version)


@router.get("/app/update/status", response_model=UpdateStatus)
def update_status(request: Request, _: ExpertUser) -> UpdateStatus:
    """Progress of the last update (expert only)."""
    return UpdateStatus.model_validate(_controls(request).update_status())


def _save_upload(upload: UploadFile, path: Path, limit: int) -> None:
    """Copies an uploaded file to disk in chunks, refusing one larger than the limit.

    Args:
        upload: The uploaded file.
        path: Destination.
        limit: Maximum size in bytes.

    Raises:
        HTTPException: 400 if the file is too large.
    """
    written = 0
    with path.open("wb") as destination:
        while chunk := upload.file.read(CHUNK_BYTES):
            written += len(chunk)
            if written > limit:
                destination.close()
                path.unlink(missing_ok=True)
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File troppo grande")
            destination.write(chunk)
