"""Endpoints of the 3.0 chat.

A turn of the conversation and its outcome are open to every authenticated user; the log of
the searches and its report are expert-only.
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.dependencies import AppAIProvider, AppMatcher, AppSettings, CurrentUser, DbConnection, ExpertUser
from app.routes.downloads import CSV_RESPONSES, csv_download
from app.schemas.chat import ChatOutcomeIn, ChatOutcomeOut, ChatRequest, ChatResponse
from app.schemas.chat_log import ChatSessionOut, ChatUsageReport
from app.schemas.common import MessageResponse
from app.services import chat_log_service, chat_report_service, chat_service

Line = Annotated[int | None, Query(gt=0)]

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    user: CurrentUser,
    connection: DbConnection,
    matcher: AppMatcher,
    ai_provider: AppAIProvider,
    settings: AppSettings,
) -> ChatResponse:
    """Answers one turn of the conversation.

    Always 200 when the request is valid: "no_match" is an expected answer, not an error.
    With a conversation_id the turn is also written to the consultation log.
    """
    response = chat_service.chat(connection, body, matcher, ai_provider, settings)
    chat_log_service.record_turn(connection, body, response, user.id, settings)
    return response


@router.post("/sessions/{conversation_id}/outcome", response_model=ChatOutcomeOut)
def set_outcome(conversation_id: UUID, body: ChatOutcomeIn, _: CurrentUser, connection: DbConnection) -> ChatOutcomeOut:
    """Stores how the conversation ended, and which problem, cause and solution solved it."""
    return chat_log_service.set_outcome(connection, str(conversation_id), body)


# --- Log of the searches (expert only) -------------------------------------------------------------
# The fixed path "/sessions/export" is declared before "/sessions/{conversation_id}".


@router.get("/sessions/export", response_class=Response, responses=CSV_RESPONSES)
def export_sessions(_: ExpertUser, connection: DbConnection, date_from: date | None = None, date_to: date | None = None) -> Response:
    """Downloads the logged searches as CSV, one line per turn (expert only)."""
    content = chat_log_service.export_sessions_csv(connection, date_from=date_from, date_to=date_to)
    return csv_download(content, "dedalo_ricerche.csv")


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(
    _: ExpertUser,
    connection: DbConnection,
    date_from: date | None = None,
    date_to: date | None = None,
    line_id: Line = None,
    component_id: Line = None,
    unanswered_only: bool = False,
) -> list[ChatSessionOut]:
    """Lists the logged searches with their turns, newest first (expert only)."""
    return chat_log_service.list_sessions(
        connection, date_from=date_from, date_to=date_to, line_id=line_id, component_id=component_id, unanswered_only=unanswered_only
    )


@router.get("/sessions/{conversation_id}", response_model=ChatSessionOut)
def get_session(conversation_id: UUID, _: ExpertUser, connection: DbConnection) -> ChatSessionOut:
    """Returns one logged search with its turns (expert only)."""
    return chat_log_service.get_session(connection, str(conversation_id))


@router.delete("/sessions/{conversation_id}", response_model=MessageResponse)
def discard_session(conversation_id: UUID, _: ExpertUser, connection: DbConnection) -> MessageResponse:
    """Deletes a search after folding it into the usage counters (expert only)."""
    chat_log_service.discard_session(connection, str(conversation_id))
    return MessageResponse(message="Session deleted")


# --- Report (expert only) ------------------------------------------------------------------------


@router.get("/reports/unanswered", response_model=list[ChatSessionOut])
def unanswered(
    _: ExpertUser,
    connection: DbConnection,
    date_from: date | None = None,
    date_to: date | None = None,
    line_id: Line = None,
    component_id: Line = None,
) -> list[ChatSessionOut]:
    """Searches still in the log that ended in "no_match" or with low confidence (expert only)."""
    return chat_report_service.unanswered(connection, date_from=date_from, date_to=date_to, line_id=line_id, component_id=component_id)


@router.get("/reports/usage", response_model=ChatUsageReport)
def usage(_: ExpertUser, connection: DbConnection, date_from: date | None = None, date_to: date | None = None, line_id: Line = None) -> ChatUsageReport:
    """Usage indicators over deleted and live searches (expert only)."""
    return chat_report_service.usage(connection, date_from, date_to, line_id)
