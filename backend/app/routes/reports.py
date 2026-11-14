"""Report endpoints (expert only): searches without an answer and usage indicators."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.dependencies import DbConnection, ExpertUser
from app.schemas.reports import UsageReport
from app.schemas.sessions import SessionOut
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/unanswered", response_model=list[SessionOut])
def unanswered(
    _: ExpertUser,
    connection: DbConnection,
    date_from: date | None = None,
    date_to: date | None = None,
    family_id: Annotated[int | None, Query(gt=0)] = None,
    station_asset_id: Annotated[int | None, Query(gt=0)] = None,
    machine_asset_id: Annotated[int | None, Query(gt=0)] = None,
) -> list[SessionOut]:
    """Searches still in the log that ended in "no_match" or with low confidence."""
    return report_service.unanswered(
        connection,
        date_from=date_from,
        date_to=date_to,
        family_id=family_id,
        station_asset_id=station_asset_id,
        machine_asset_id=machine_asset_id,
    )


@router.get("/usage", response_model=UsageReport)
def usage(
    _: ExpertUser,
    connection: DbConnection,
    date_from: date | None = None,
    date_to: date | None = None,
    family_id: Annotated[int | None, Query(gt=0)] = None,
    station_asset_id: Annotated[int | None, Query(gt=0)] = None,
) -> UsageReport:
    """Usage indicators over deleted and live sessions (the line is the installation's only one)."""
    return report_service.usage(connection, date_from, date_to, family_id, station_asset_id)
