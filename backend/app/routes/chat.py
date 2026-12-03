"""Endpoints of the 3.0 chat: one turn of the conversation, and its outcome. Open to every authenticated user."""

from uuid import UUID

from fastapi import APIRouter

from app.dependencies import AppAIProvider, AppMatcher, AppSettings, CurrentUser, DbConnection
from app.schemas.chat import ChatOutcomeIn, ChatOutcomeOut, ChatRequest, ChatResponse
from app.services import chat_log_service, chat_service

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
