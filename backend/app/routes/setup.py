"""First-start setup endpoints: public, but POST /setup works only while there are no users."""

from pathlib import Path

from fastapi import APIRouter, status

from app.dependencies import AppSettings, DbConnection
from app.schemas.users import SetupIn, SetupResult, SetupStatus
from app.services import setup_service

router = APIRouter(prefix="/setup", tags=["setup"])


@router.get("/status", response_model=SetupStatus)
def get_setup_status(connection: DbConnection, settings: AppSettings) -> SetupStatus:
    """Tells the frontend whether to show the first-start screen and the sample-data option."""
    sample_csv = settings.sample_diagnostics_csv
    return SetupStatus(
        needs_setup=setup_service.needs_setup(connection),
        sample_diagnostics_available=bool(sample_csv) and Path(sample_csv).is_file(),
    )


@router.post("", response_model=SetupResult, status_code=status.HTTP_201_CREATED)
def run_setup(body: SetupIn, connection: DbConnection, settings: AppSettings) -> SetupResult:
    """Creates the first expert (409 once any user exists)."""
    def path(value: str) -> Path | None:
        return Path(value) if value else None

    return setup_service.create_first_expert(
        connection,
        body,
        path(settings.sample_diagnostics_csv),
        sample_registry=path(settings.sample_registry_csv),
        sample_problems=path(settings.sample_problems_csv),
    )
