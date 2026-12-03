"""First-start setup endpoints: public, but POST /setup works only while there are no users."""

from pathlib import Path

from fastapi import APIRouter, status

from app.config import Settings
from app.dependencies import AppSettings, DbConnection
from app.schemas.users import SetupIn, SetupResult, SetupStatus
from app.services import setup_service

router = APIRouter(prefix="/setup", tags=["setup"])


def _sample_files(settings: Settings) -> tuple[Path | None, Path | None]:
    def path(value: str) -> Path | None:
        return Path(value) if value else None

    return path(settings.sample_registry_csv), path(settings.sample_problems_csv)


@router.get("/status", response_model=SetupStatus)
def get_setup_status(connection: DbConnection, settings: AppSettings) -> SetupStatus:
    """Tells the frontend whether to show the first-start screen and the sample-data option."""
    return SetupStatus(
        needs_setup=setup_service.needs_setup(connection),
        sample_diagnostics_available=setup_service.sample_data_available(*_sample_files(settings)),
    )


@router.post("", response_model=SetupResult, status_code=status.HTTP_201_CREATED)
def run_setup(body: SetupIn, connection: DbConnection, settings: AppSettings) -> SetupResult:
    """Creates the first expert (409 once any user exists)."""
    return setup_service.create_first_expert(connection, body, *_sample_files(settings))
