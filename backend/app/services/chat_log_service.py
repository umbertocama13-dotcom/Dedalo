"""Consultation log of the 3.0 chat: turns written by the chat, outcome given by the operator.

* Every chat request that carries a ``conversation_id`` adds a turn to its session. Writing
  the log never makes the chat fail: the write runs in a savepoint, and an error is logged
  and rolled back alone, while the operator still gets the answer.
* The outcome can be given and changed any time: the last one counts. A resolved outcome may
  name the problem, its cause number and the solution number that solved it; they are
  checked against the problem as it is now.
* Sessions stay until an expert deletes them, one by one: by discarding them or by turning
  them into a new problem. Before the delete, the session is folded into
  ``chat_usage_counters`` in the same transaction, so the usage indicators never lose it.

Status codes: 404 for a conversation or a problem that does not exist, 400 for a cause or
solution number the problem does not have.
"""

import json
import logging
from datetime import date
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.config import Settings
from app.repositories import chat_log_repository, problems_repository
from app.schemas.chat import ChatOutcomeIn, ChatOutcomeOut, ChatRequest, ChatResponse
from app.schemas.chat_log import ChatSessionOut, ChatTurnOut
from app.services.csv_service import export_rows_csv

logger = logging.getLogger(__name__)

EXPORT_COLUMNS = (
    "conversation_id",
    "started_at",
    "username",
    "line_code",
    "component_code",
    "model_name",
    "variant_code",
    "turn_index",
    "operator_text",
    "status",
    "confidence",
    "hypotheses",
    "outcome",
    "resolved_problem_id",
    "resolved_cause_position",
    "resolved_solution_position",
    "outcome_note",
)


def record_turn(connection: Connection, request: ChatRequest, response: ChatResponse, user_id: int, settings: Settings) -> None:
    """Adds the turn to the session of its conversation, creating the session on the first turn.

    Does nothing without ``conversation_id``. Never raises: a failed write is logged and
    rolled back to the savepoint, leaving the request transaction usable.

    Args:
        connection: Request connection, inside its transaction.
        request: The chat request (context, messages, conversation id).
        response: The answer sent to the operator.
        user_id: Authenticated user; stored only when LOG_USER_ID is true.
        settings: Settings with the privacy option.
    """
    if request.conversation_id is None:
        return
    try:
        with connection.begin_nested():
            _write_turn(connection, request, response, user_id if settings.log_user_id else None)
    except Exception:
        # The log is secondary: the operator must get the answer whatever happens here.
        logger.exception("Consultation log not written for conversation %s", request.conversation_id)


def _write_turn(connection: Connection, request: ChatRequest, response: ChatResponse, user_id: int | None) -> None:
    """Writes session and turn; called inside a savepoint."""
    conversation_id = str(request.conversation_id)
    session = chat_log_repository.get_session(connection, conversation_id)
    if session is None:
        session_id = chat_log_repository.insert_session(
            connection,
            {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "line_id": request.line_id,
                "component_id": request.component_id,
                "model_id": request.model_id,
                "variant_id": request.variant_id,
                "last_status": response.status,
                "last_confidence": response.confidence,
            },
        )
    else:
        session_id = session["id"]
        chat_log_repository.update_last_answer(connection, session_id, response.status, response.confidence)

    operator_text = next(message.content for message in reversed(request.messages) if message.role == "operator")
    hypotheses = [
        {"problem_id": item.problem_id, "score": round(item.score, 4), "probability": item.probability} for item in response.hypotheses
    ]
    chat_log_repository.insert_turn(
        connection,
        {
            "session_id": session_id,
            "turn_index": chat_log_repository.count_turns(connection, session_id),
            "operator_text": operator_text,
            "status": response.status,
            "confidence": response.confidence,
            "mode": response.mode,
            "ai_fallback": response.ai_fallback,
            "hypotheses_json": json.dumps(hypotheses),
            "unknown_probability": response.unknown_probability,
        },
    )


def set_outcome(connection: Connection, conversation_id: str, data: ChatOutcomeIn) -> ChatOutcomeOut:
    """Stores the outcome of a conversation, overwriting the previous one.

    Args:
        connection: Open database connection.
        conversation_id: UUID of the conversation.
        data: Outcome, optional problem / cause / solution that solved it, note.

    Returns:
        The stored outcome.

    Raises:
        HTTPException: 404 if the conversation or the problem do not exist, 400 if the
            problem has no such cause or the cause no such solution.
    """
    session = chat_log_repository.get_session(connection, conversation_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found in the log")
    if data.resolved_problem_id is not None:
        _check_resolution(connection, data)
    chat_log_repository.update_outcome(
        connection,
        session["id"],
        data.outcome,
        data.resolved_problem_id,
        data.resolved_cause_position,
        data.resolved_solution_position,
        data.note or None,
    )
    return ChatOutcomeOut.model_validate({**chat_log_repository.get_session(connection, conversation_id)})


def _check_resolution(connection: Connection, data: ChatOutcomeIn) -> None:
    """Checks that problem, cause number and solution number exist."""
    problem = problems_repository.get_problem(connection, data.resolved_problem_id)
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found")
    if data.resolved_cause_position is None:
        return
    cause = next((cause for cause in problem["causes"] if cause["position"] == data.resolved_cause_position), None)
    if cause is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"The problem has no cause {data.resolved_cause_position}")
    if data.resolved_solution_position is not None and data.resolved_solution_position not in {s["position"] for s in cause["solutions"]}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"The cause has no solution {data.resolved_solution_position}"
        )


def get_session(connection: Connection, conversation_id: str) -> ChatSessionOut:
    """Fetches a logged session with its turns.

    Raises:
        HTTPException: 404 if it is not in the log.
    """
    row = chat_log_repository.get_session_view(connection, conversation_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found in the log")
    return _with_turns(connection, row)


def list_sessions(connection: Connection, **filters: Any) -> list[ChatSessionOut]:
    """Lists the sessions still in the log, newest first, with their turns.

    Args:
        connection: Open database connection.
        **filters: Filters of ``chat_log_repository.list_sessions``.
    """
    return [_with_turns(connection, row) for row in chat_log_repository.list_sessions(connection, **filters)]


def discard_session(connection: Connection, conversation_id: str) -> None:
    """Folds a session into the usage counters, then deletes it with its turns.

    Both happen in the caller's transaction: if anything fails, neither is kept.

    Raises:
        HTTPException: 404 if it is not in the log.
    """
    row = chat_log_repository.get_session(connection, conversation_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found in the log")
    chat_log_repository.increment_counter(
        connection,
        {
            "stat_date": _as_date(row["started_at"]),
            "line_id": row["line_id"],
            "component_id": row["component_id"] or 0,
            "model_id": row["model_id"] or 0,
            "variant_id": row["variant_id"] or 0,
            "outcome": row["outcome"],
            "last_status": row["last_status"],
            "last_confidence": row["last_confidence"] or "none",
            "resolved_problem_id": row["resolved_problem_id"] or 0,
            "resolved_cause_position": row["resolved_cause_position"] or 0,
            "resolved_solution_position": row["resolved_solution_position"] or 0,
        },
    )
    chat_log_repository.delete_session(connection, row["id"])


def export_sessions_csv(connection: Connection, **filters: Any) -> bytes:
    """Exports the sessions still in the log as CSV, one line per turn.

    Meant to be used before deleting: the deleted sessions keep only their counters, and the
    operators' sentences are what the calibration of the thresholds needs.

    Args:
        connection: Open database connection.
        **filters: Filters of ``chat_log_repository.list_sessions``.

    Returns:
        The CSV file content.
    """
    rows = []
    for session in list_sessions(connection, **filters):
        base = session.model_dump(exclude={"turns"})
        for turn in session.turns:
            hypotheses = json.loads(turn.hypotheses_json)
            rows.append(
                {
                    **base,
                    "turn_index": turn.turn_index,
                    "operator_text": turn.operator_text,
                    "status": turn.status,
                    "confidence": turn.confidence,
                    "hypotheses": " ".join(f"{item['problem_id']}:{item['probability']}%" for item in hypotheses),
                }
            )
    return export_rows_csv(EXPORT_COLUMNS, rows)


def _with_turns(connection: Connection, row: dict[str, Any]) -> ChatSessionOut:
    turns = [ChatTurnOut.model_validate(turn) for turn in chat_log_repository.list_turns(connection, row["id"])]
    return ChatSessionOut.model_validate({**row, "turns": turns})


def _as_date(value: Any) -> date:
    """Turns started_at into a date (SQLite may return the DATETIME as text)."""
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return value.date()
