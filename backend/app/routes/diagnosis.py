from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.dependencies import AppAIProvider, AppMatcher, AppSettings, CurrentUser, DbConnection, ExpertUser
from app.schemas.common import MessageResponse
from app.schemas.diagnosis import DiagnosisRequest, DiagnosisResponse
from app.schemas.sessions import OutcomeIn, SessionOut
from app.services import consultation_log_service, diagnosis_service

router = APIRouter(prefix="/diagnosis", tags=["diagnosis"])


@router.post("", response_model=DiagnosisResponse)
def diagnose(
    body: DiagnosisRequest,
    user: CurrentUser,
    connection: DbConnection,
    matcher: AppMatcher,
    ai_provider: AppAIProvider,
    settings: AppSettings,
) -> DiagnosisResponse:
    """Answers one turn of the diagnosis conversation.

    Always 200 when the request is valid: "no_match" is an expected answer, not an error.
    With a conversation_id the turn is also written to the consultation log.
    """
    response = diagnosis_service.diagnose(connection, body, matcher, ai_provider, settings)
    consultation_log_service.record_turn(connection, body, response, user.id, settings)
    return response


# --- Consultation log -----------------------------------------------------------------
# The fixed path "/sessions/export" is declared before "/sessions/{conversation_id}".


@router.get("/sessions/export", response_class=Response)
def export_sessions(
    _: ExpertUser,
    connection: DbConnection,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Response:
    """Downloads the logged sessions as CSV, one line per turn (expert only)."""
    content = consultation_log_service.export_sessions_csv(connection, date_from=date_from, date_to=date_to)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="dedalo_consultazioni.csv"'},
    )


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    _: ExpertUser,
    connection: DbConnection,
    date_from: date | None = None,
    date_to: date | None = None,
    family_id: Annotated[int | None, Query(gt=0)] = None,
    station_asset_id: Annotated[int | None, Query(gt=0)] = None,
    machine_asset_id: Annotated[int | None, Query(gt=0)] = None,
    unanswered_only: bool = False,
) -> list[SessionOut]:
    """Lists the logged sessions with their turns, newest first (expert only)."""
    return consultation_log_service.list_sessions(
        connection,
        date_from=date_from,
        date_to=date_to,
        family_id=family_id,
        station_asset_id=station_asset_id,
        machine_asset_id=machine_asset_id,
        unanswered_only=unanswered_only,
    )


@router.get("/sessions/{conversation_id}", response_model=SessionOut)
def get_session(conversation_id: UUID, _: ExpertUser, connection: DbConnection) -> SessionOut:
    """Returns one logged session with its turns (expert only)."""
    return consultation_log_service.get_session(connection, str(conversation_id))


@router.post("/sessions/{conversation_id}/outcome", response_model=SessionOut)
def set_outcome(conversation_id: UUID, body: OutcomeIn, _: CurrentUser, connection: DbConnection) -> SessionOut:
    """Stores how the conversation ended; a new outcome overwrites the previous one."""
    return consultation_log_service.set_outcome(connection, str(conversation_id), body)


@router.delete("/sessions/{conversation_id}", response_model=MessageResponse)
def discard_session(conversation_id: UUID, _: ExpertUser, connection: DbConnection) -> MessageResponse:
    """Deletes a session after folding it into the usage counters (expert only)."""
    consultation_log_service.discard_session(connection, str(conversation_id))
    return MessageResponse(message="Session deleted")
