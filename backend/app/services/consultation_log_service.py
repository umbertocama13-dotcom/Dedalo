"""Consultation log: what operators asked, what Dedalo answered, how it ended.

* Every /diagnosis request that carries a ``conversation_id`` adds a turn to its session.
  Writing the log never makes the diagnosis fail: the write runs in a savepoint, and an
  error is logged and rolled back alone, while the operator still gets the answer.
* The outcome can be given and changed any time: the last one counts.
* Sessions stay until an expert deletes them, one by one: by discarding them or by
  turning them into a new diagnosis. Before the delete, the session is folded into
  ``usage_counters`` in the same transaction, so the usage indicators never lose it.

Status codes: 404 for a conversation or a diagnosis that does not exist.
"""

import json
import logging
from datetime import date
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.config import Settings
from app.repositories import assets_repository, diagnostics_repository, sessions_repository
from app.schemas.diagnosis import DiagnosisRequest, DiagnosisResponse
from app.schemas.sessions import OutcomeIn, SessionOut, TurnOut
from app.services.csv_service import export_rows_csv

logger = logging.getLogger(__name__)

EXPORT_COLUMNS = (
    "conversation_id",
    "started_at",
    "username",
    "family_name",
    "phase_number",
    "station_code",
    "machine_code",
    "turn_index",
    "operator_text",
    "status",
    "confidence",
    "hypotheses",
    "outcome",
    "resolved_diagnostic_id",
    "outcome_note",
)


def record_turn(
    connection: Connection, request: DiagnosisRequest, response: DiagnosisResponse, user_id: int, settings: Settings
) -> None:
    """Adds the turn to the session of its conversation, creating the session on the first turn.

    Does nothing without ``conversation_id``. Never raises: a failed write is logged and
    rolled back to the savepoint, leaving the request transaction usable.

    Args:
        connection: Request connection, inside its transaction.
        request: The diagnosis request (context, messages, conversation id).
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


def _conversation_key(request: DiagnosisRequest) -> str:
    """The conversation id as stored: the canonical lowercase UUID text."""
    return str(request.conversation_id)


def _write_turn(connection: Connection, request: DiagnosisRequest, response: DiagnosisResponse, user_id: int | None) -> None:
    """Writes session and turn; called inside a savepoint."""
    session = sessions_repository.get_session(connection, _conversation_key(request))
    if session is None:
        session_id = sessions_repository.insert_session(
            connection,
            {
                "conversation_id": _conversation_key(request),
                "user_id": user_id,
                "family_id": request.family_id,
                "cycle_phase_id": request.cycle_phase_id,
                "station_asset_id": request.station_asset_id,
                "machine_asset_id": request.machine_asset_id,
                "last_status": response.status,
                "last_confidence": response.confidence,
            },
        )
    else:
        session_id = session["id"]
        sessions_repository.update_last_answer(connection, session_id, response.status, response.confidence)

    operator_text = next(message.content for message in reversed(request.messages) if message.role == "operator")
    hypotheses = [
        {"diagnostic_id": item.diagnostic_id, "score": round(item.score, 4), "probability": item.probability}
        for item in response.hypotheses
    ]
    sessions_repository.insert_turn(
        connection,
        {
            "session_id": session_id,
            "turn_index": sessions_repository.count_turns(connection, session_id),
            "operator_text": operator_text,
            "status": response.status,
            "confidence": response.confidence,
            "mode": response.mode,
            "ai_fallback": response.ai_fallback,
            "hypotheses_json": json.dumps(hypotheses),
            "unknown_probability": response.unknown_probability,
        },
    )


def get_session(connection: Connection, conversation_id: str) -> SessionOut:
    """Fetches a session with its turns.

    Args:
        connection: Open database connection.
        conversation_id: UUID of the conversation.

    Returns:
        The session.

    Raises:
        HTTPException: 404 if it is not in the log.
    """
    row = _require_session(connection, conversation_id)
    turns = [TurnOut.model_validate(turn) for turn in sessions_repository.list_turns(connection, row["id"])]
    return SessionOut.model_validate({**row, "turns": turns})


def list_sessions(connection: Connection, **filters: Any) -> list[SessionOut]:
    """Lists the sessions still in the log, newest first, with their turns.

    Args:
        connection: Open database connection.
        **filters: Filters of ``sessions_repository.list_sessions``.

    Returns:
        The sessions.
    """
    return [
        SessionOut.model_validate(
            {**row, "turns": [TurnOut.model_validate(turn) for turn in sessions_repository.list_turns(connection, row["id"])]}
        )
        for row in sessions_repository.list_sessions(connection, **filters)
    ]


def set_outcome(connection: Connection, conversation_id: str, data: OutcomeIn) -> SessionOut:
    """Stores the outcome of a conversation, overwriting the previous one.

    Args:
        connection: Open database connection.
        conversation_id: UUID of the conversation.
        data: Outcome, optional solving diagnosis and note.

    Returns:
        The updated session.

    Raises:
        HTTPException: 404 if the conversation or the diagnosis do not exist.
    """
    row = _require_session(connection, conversation_id)
    if data.resolved_diagnostic_id is not None and diagnostics_repository.get_diagnostic(connection, data.resolved_diagnostic_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnostic not found")
    sessions_repository.update_outcome(connection, row["id"], data.outcome, data.resolved_diagnostic_id, data.note or None)
    return get_session(connection, conversation_id)


def discard_session(connection: Connection, conversation_id: str) -> None:
    """Folds a session into the usage counters, then deletes it with its turns.

    Both happen in the caller's transaction: if anything fails, neither is kept.

    Args:
        connection: Open database connection.
        conversation_id: UUID of the conversation.

    Raises:
        HTTPException: 404 if it is not in the log.
    """
    row = _require_session(connection, conversation_id)
    lines = assets_repository.list_assets_of_type(connection, "line")
    sessions_repository.increment_counter(
        connection,
        {
            "stat_date": _as_date(row["started_at"]),
            "family_id": row["family_id"] or 0,
            "cycle_phase_id": row["cycle_phase_id"] or 0,
            "line_asset_id": lines[0]["id"] if lines else 0,
            "station_asset_id": row["station_asset_id"] or 0,
            "outcome": row["outcome"],
            "last_status": row["last_status"],
            "last_confidence": row["last_confidence"] or "none",
            "resolved_diagnostic_id": row["resolved_diagnostic_id"] or 0,
        },
    )
    sessions_repository.delete_session(connection, row["id"])


def export_sessions_csv(connection: Connection, **filters: Any) -> bytes:
    """Exports the sessions still in the log as CSV, one line per turn.

    Meant to be used before deleting: the deleted sessions keep only their counters,
    and the operators' sentences are what the calibration of the thresholds needs.

    Args:
        connection: Open database connection.
        **filters: Filters of ``sessions_repository.list_sessions``.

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
                    "hypotheses": " ".join(f"{item['diagnostic_id']}:{item['probability']}%" for item in hypotheses),
                }
            )
    return export_rows_csv(EXPORT_COLUMNS, rows)


def _require_session(connection: Connection, conversation_id: str) -> dict[str, Any]:
    """Returns the session row or raises 404."""
    row = sessions_repository.get_session(connection, conversation_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found in the log")
    return row


def _as_date(value: Any) -> date:
    """Turns started_at into a date (SQLite may return the DATETIME as text)."""
    if isinstance(value, str):
        return date.fromisoformat(value[:10])
    return value.date()
