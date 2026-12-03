"""Data access for the consultation log of the 3.0 chat: chat_sessions, chat_turns, chat_usage_counters.

Only SQL, shared by MySQL and SQLite; the rules are in app/services/chat_log_service.py.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, bindparam, text

_SESSION_COLUMNS = (
    "id, conversation_id, user_id, line_id, component_id, model_id, variant_id, started_at, last_status, "
    "last_confidence, outcome, resolved_problem_id, resolved_cause_position, resolved_solution_position, "
    "outcome_note, outcome_updated_at, closed_at"
)


def get_session(connection: Connection, conversation_id: str) -> dict[str, Any] | None:
    """Fetches the session of a conversation, or None if it is not in the log."""
    row = connection.execute(
        text(f"SELECT {_SESSION_COLUMNS} FROM chat_sessions WHERE conversation_id = :id"), {"id": conversation_id}
    ).mappings().first()
    return dict(row) if row else None


def insert_session(connection: Connection, values: dict[str, Any]) -> int:
    """Creates the session of a conversation at its first turn.

    Args:
        connection: Open database connection.
        values: conversation_id, user_id, line_id, component_id, model_id, variant_id,
            last_status, last_confidence.

    Returns:
        The id of the new session.
    """
    result = connection.execute(
        text(
            "INSERT INTO chat_sessions (conversation_id, user_id, line_id, component_id, model_id, variant_id, "
            "last_status, last_confidence) VALUES (:conversation_id, :user_id, :line_id, :component_id, :model_id, "
            ":variant_id, :last_status, :last_confidence)"
        ),
        values,
    )
    return int(result.lastrowid)


def update_last_answer(connection: Connection, session_id: int, last_status: str, last_confidence: str | None) -> None:
    connection.execute(
        text("UPDATE chat_sessions SET last_status = :status, last_confidence = :confidence WHERE id = :id"),
        {"id": session_id, "status": last_status, "confidence": last_confidence},
    )


def count_turns(connection: Connection, session_id: int) -> int:
    return connection.execute(text("SELECT COUNT(*) FROM chat_turns WHERE session_id = :id"), {"id": session_id}).scalar_one()


def insert_turn(connection: Connection, values: dict[str, Any]) -> None:
    """Adds a turn: session_id, turn_index, operator_text, status, confidence, mode, ai_fallback,
    hypotheses_json, unknown_probability."""
    connection.execute(
        text(
            "INSERT INTO chat_turns (session_id, turn_index, operator_text, status, confidence, mode, ai_fallback, "
            "hypotheses_json, unknown_probability) VALUES (:session_id, :turn_index, :operator_text, :status, "
            ":confidence, :mode, :ai_fallback, :hypotheses_json, :unknown_probability)"
        ),
        values,
    )


def list_turns(connection: Connection, session_id: int) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            "SELECT turn_index, operator_text, status, confidence, mode, ai_fallback, hypotheses_json, "
            "unknown_probability, created_at FROM chat_turns WHERE session_id = :id ORDER BY turn_index"
        ),
        {"id": session_id},
    ).mappings()
    return [{**row, "ai_fallback": bool(row["ai_fallback"])} for row in rows]


def update_outcome(
    connection: Connection,
    session_id: int,
    outcome: str,
    problem_id: int | None,
    cause_position: int | None,
    solution_position: int | None,
    note: str | None,
) -> None:
    """Stores the outcome, overwriting the previous one; a final outcome also closes the session."""
    connection.execute(
        text(
            "UPDATE chat_sessions SET outcome = :outcome, resolved_problem_id = :problem_id, "
            "resolved_cause_position = :cause_position, resolved_solution_position = :solution_position, "
            "outcome_note = :note, outcome_updated_at = CURRENT_TIMESTAMP, "
            "closed_at = CASE WHEN :outcome = 'open' THEN NULL ELSE CURRENT_TIMESTAMP END WHERE id = :id"
        ),
        {
            "id": session_id,
            "outcome": outcome,
            "problem_id": problem_id,
            "cause_position": cause_position,
            "solution_position": solution_position,
            "note": note,
        },
    )


def resolved_cause_counts(connection: Connection, problem_ids: Sequence[int]) -> dict[int, dict[int, int]]:
    """Counts how many times each cause solved its problem, in the log and in the counters.

    Sessions still in the log and those already folded into chat_usage_counters (deleted
    sessions) are added up, so deleting a session never changes the order of the causes.

    Args:
        connection: Open database connection.
        problem_ids: Problems whose causes are counted.

    Returns:
        problem id -> cause number -> times it solved the problem; problems without any
        resolved cause are absent.
    """
    if not problem_ids:
        return {}
    statement = text(
        "SELECT problem_id, cause_position, SUM(times) AS times FROM ("
        "  SELECT resolved_problem_id AS problem_id, resolved_cause_position AS cause_position, COUNT(*) AS times "
        "  FROM chat_sessions WHERE outcome = 'resolved' AND resolved_problem_id IN :ids "
        "    AND resolved_cause_position IS NOT NULL "
        "  GROUP BY resolved_problem_id, resolved_cause_position "
        "  UNION ALL "
        "  SELECT resolved_problem_id, resolved_cause_position, SUM(session_count) "
        "  FROM chat_usage_counters WHERE outcome = 'resolved' AND resolved_problem_id IN :ids "
        "    AND resolved_cause_position > 0 "
        "  GROUP BY resolved_problem_id, resolved_cause_position"
        ") counted GROUP BY problem_id, cause_position"
    ).bindparams(bindparam("ids", expanding=True))
    counts: dict[int, dict[int, int]] = {}
    for problem_id, cause_position, times in connection.execute(statement, {"ids": list(problem_ids)}):
        counts.setdefault(problem_id, {})[cause_position] = int(times)
    return counts
