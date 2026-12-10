"""Data access for the consultation log of the 3.0 chat: chat_sessions, chat_turns, chat_usage_counters.

Only SQL, shared by MySQL and SQLite; the rules are in app/services/chat_log_service.py.
"""

from collections.abc import Sequence
from datetime import date, timedelta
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


# --- Expert views: list, delete, counters, report ------------------------------------------------

# Codes and names of the context are joined in, so the log can be shown and exported as it is.
_SELECT_SESSIONS = (
    "SELECT s.id, s.conversation_id, s.user_id, u.username, s.line_id, l.code AS line_code, "
    "       s.component_id, c.code AS component_code, c.name AS component_name, "
    "       s.model_id, m.name AS model_name, s.variant_id, v.code AS variant_code, "
    "       s.started_at, s.last_status, s.last_confidence, s.outcome, s.resolved_problem_id, "
    "       s.resolved_cause_position, s.resolved_solution_position, s.outcome_note, s.outcome_updated_at, s.closed_at "
    "FROM chat_sessions s "
    "LEFT JOIN users u ON u.id = s.user_id "
    "JOIN production_lines l ON l.id = s.line_id "
    "LEFT JOIN components c ON c.id = s.component_id "
    "LEFT JOIN product_models m ON m.id = s.model_id "
    "LEFT JOIN model_variants v ON v.id = s.variant_id "
)
_COUNTER_DIMENSIONS = (
    "stat_date",
    "line_id",
    "component_id",
    "model_id",
    "variant_id",
    "outcome",
    "last_status",
    "last_confidence",
    "resolved_problem_id",
    "resolved_cause_position",
    "resolved_solution_position",
)


def get_session_view(connection: Connection, conversation_id: str) -> dict[str, Any] | None:
    """Fetches a session with the codes and names of its context, or None."""
    row = connection.execute(text(f"{_SELECT_SESSIONS}WHERE s.conversation_id = :id"), {"id": conversation_id}).mappings().first()
    return dict(row) if row else None


def list_sessions(
    connection: Connection,
    date_from: date | None = None,
    date_to: date | None = None,
    line_id: int | None = None,
    component_id: int | None = None,
    unanswered_only: bool = False,
) -> list[dict[str, Any]]:
    """Lists the sessions still in the log, newest first, with the codes of their context.

    Args:
        connection: Open database connection.
        date_from: First day included (by start date).
        date_to: Last day included.
        line_id: Only sessions on this line.
        component_id: Only sessions on this component.
        unanswered_only: Only sessions whose last answer was "no_match" or low confidence.

    Returns:
        Session rows as dicts.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if date_from is not None:
        conditions.append("s.started_at >= :date_from")
        params["date_from"] = date_from.isoformat()
    if date_to is not None:
        # Strictly before the next day: started_at has a time part.
        conditions.append("s.started_at < :date_after")
        params["date_after"] = (date_to + timedelta(days=1)).isoformat()
    for column, value in (("line_id", line_id), ("component_id", component_id)):
        if value is not None:
            conditions.append(f"s.{column} = :{column}")
            params[column] = value
    if unanswered_only:
        conditions.append("(s.last_status = 'no_match' OR s.last_confidence = 'low')")
    # Only fixed SQL fragments are joined here; every value travels as a bound parameter.
    where = f"WHERE {' AND '.join(conditions)} " if conditions else ""
    rows = connection.execute(text(f"{_SELECT_SESSIONS}{where}ORDER BY s.started_at DESC, s.id DESC"), params)
    return [dict(row) for row in rows.mappings()]


def delete_session(connection: Connection, session_id: int) -> None:
    """Deletes a session; its turns go with it (ON DELETE CASCADE)."""
    connection.execute(text("DELETE FROM chat_sessions WHERE id = :id"), {"id": session_id})


def increment_counter(connection: Connection, dimensions: dict[str, Any]) -> None:
    """Adds one session to the usage counter of its dimensions, creating the row if needed.

    Args:
        connection: Open database connection.
        dimensions: A value for every column of _COUNTER_DIMENSIONS, never None
            (0 or 'none' for a missing value, see migration 0008).
    """
    columns = ", ".join(_COUNTER_DIMENSIONS)
    values = ", ".join(f":{column}" for column in _COUNTER_DIMENSIONS)
    # The two backends spell the upsert differently; both rely on the UNIQUE key of the dimensions.
    if connection.dialect.name == "mysql":
        conflict = "ON DUPLICATE KEY UPDATE session_count = session_count + 1"
    else:
        conflict = f"ON CONFLICT ({columns}) DO UPDATE SET session_count = session_count + 1"
    connection.execute(
        text(f"INSERT INTO chat_usage_counters ({columns}, session_count) VALUES ({values}, 1) {conflict}"),
        {column: dimensions[column] for column in _COUNTER_DIMENSIONS} | {"stat_date": dimensions["stat_date"].isoformat()},
    )


def usage_breakdown(
    connection: Connection, date_from: date | None = None, date_to: date | None = None, line_id: int | None = None
) -> list[dict[str, Any]]:
    """Counts the consultations of the log and of the counters, by line, outcome and resolution.

    Missing values of the live sessions are mapped to 0, the convention of the counters,
    before the UNION. DATE() returns the day of a DATETIME on MySQL and SQLite alike.

    Args:
        connection: Open database connection.
        date_from: First day included.
        date_to: Last day included.
        line_id: Only consultations on this line.

    Returns:
        One row per (line_id, outcome, last_status, resolved_problem_id, resolved_cause_position,
        resolved_solution_position) with its "sessions" count.
    """
    counters: list[str] = []
    sessions: list[str] = []
    params: dict[str, Any] = {}
    if date_from is not None:
        counters.append("stat_date >= :date_from")
        sessions.append("DATE(started_at) >= :date_from")
        params["date_from"] = date_from.isoformat()
    if date_to is not None:
        counters.append("stat_date <= :date_to")
        sessions.append("DATE(started_at) <= :date_to")
        params["date_to"] = date_to.isoformat()
    if line_id is not None:
        counters.append("line_id = :line_id")
        sessions.append("line_id = :line_id")
        params["line_id"] = line_id

    def where(clauses: list[str]) -> str:
        return f"WHERE {' AND '.join(clauses)} " if clauses else ""

    keys = "line_id, outcome, last_status, resolved_problem_id, resolved_cause_position, resolved_solution_position"
    rows = connection.execute(
        text(
            f"SELECT {keys}, SUM(sessions) AS sessions FROM ("
            f"  SELECT {keys}, session_count AS sessions FROM chat_usage_counters {where(counters)}"
            "  UNION ALL "
            "  SELECT line_id, outcome, last_status, COALESCE(resolved_problem_id, 0), COALESCE(resolved_cause_position, 0), "
            f"         COALESCE(resolved_solution_position, 0), 1 FROM chat_sessions {where(sessions)}"
            f") counted GROUP BY {keys}"
        ),
        params,
    ).mappings()
    return [{**dict(row), "sessions": int(row["sessions"])} for row in rows]


def never_resolving_problems(connection: Connection) -> list[dict[str, Any]]:
    """Lists the validated problems never indicated as the solution, in the whole log (filters do not apply).

    Returns:
        Rows with id and description, ordered by id.
    """
    rows = connection.execute(
        text(
            "SELECT id, description FROM problems WHERE validation_status = 'validated' "
            "  AND id NOT IN (SELECT resolved_problem_id FROM chat_usage_counters WHERE outcome = 'resolved') "
            "  AND id NOT IN (SELECT resolved_problem_id FROM chat_sessions "
            "                 WHERE outcome = 'resolved' AND resolved_problem_id IS NOT NULL) "
            "ORDER BY id"
        )
    ).mappings()
    return [dict(row) for row in rows]
