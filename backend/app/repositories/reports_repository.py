"""Usage indicators of the report, computed in SQL on both sources of the log.

Every indicator adds up the deleted sessions (usage_counters, one row per combination of
dimensions with its session_count) and the sessions still in the log (diagnosis_sessions,
one row each). In usage_counters a missing value is 0 / 'none' instead of NULL (see
migration 0004), so the live sessions are mapped to the same convention before the UNION.
DATE() returns the day of a DATETIME on MySQL and SQLite alike.
"""

from datetime import date
from typing import Any

from sqlalchemy import Connection, text


def _filters(
    date_from: date | None, date_to: date | None, family_id: int | None, station_asset_id: int | None
) -> tuple[str, str, dict[str, Any]]:
    """Builds the WHERE clauses for the counters and for the live sessions.

    Returns:
        The counters clause, the sessions clause and the shared parameters.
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
    if family_id is not None:
        counters.append("family_id = :family_id")
        sessions.append("family_id = :family_id")
        params["family_id"] = family_id
    if station_asset_id is not None:
        counters.append("station_asset_id = :station_asset_id")
        sessions.append("station_asset_id = :station_asset_id")
        params["station_asset_id"] = station_asset_id
    # Only fixed SQL fragments are joined here; every value travels as a bound parameter.
    def where(clauses: list[str]) -> str:
        return f"WHERE {' AND '.join(clauses)} " if clauses else ""

    return where(counters), where(sessions), params


def usage_breakdown(
    connection: Connection,
    date_from: date | None = None,
    date_to: date | None = None,
    family_id: int | None = None,
    station_asset_id: int | None = None,
) -> list[dict[str, Any]]:
    """Counts the consultations by outcome, search status and solving diagnosis.

    Args:
        connection: Open database connection.
        date_from: First day included.
        date_to: Last day included.
        family_id: Only consultations of this family.
        station_asset_id: Only consultations on this station.

    Returns:
        One row per (outcome, last_status, resolved_diagnostic_id) with its "sessions" count;
        resolved_diagnostic_id is 0 when there is none.
    """
    counters_where, sessions_where, params = _filters(date_from, date_to, family_id, station_asset_id)
    rows = connection.execute(
        text(
            "SELECT outcome, last_status, resolved_diagnostic_id, SUM(sessions) AS sessions FROM ("
            f"  SELECT outcome, last_status, resolved_diagnostic_id, session_count AS sessions FROM usage_counters {counters_where}"
            "  UNION ALL "
            "  SELECT outcome, last_status, COALESCE(resolved_diagnostic_id, 0) AS resolved_diagnostic_id, 1 AS sessions "
            f"  FROM diagnosis_sessions {sessions_where}"
            ") AS log GROUP BY outcome, last_status, resolved_diagnostic_id"
        ),
        params,
    ).mappings().all()
    return [{**dict(row), "sessions": int(row["sessions"])} for row in rows]


def never_used_diagnostics(connection: Connection) -> list[dict[str, Any]]:
    """Lists the validated diagnostics never indicated as the solution of a problem.

    The whole log counts (deleted and live sessions), regardless of the report filters:
    "never" means never.

    Args:
        connection: Open database connection.

    Returns:
        Rows with id, symptom_description and affected_component, ordered by id.
    """
    rows = connection.execute(
        text(
            "SELECT id, symptom_description, affected_component FROM diagnostics "
            "WHERE validation_status = 'validated' "
            "  AND id NOT IN (SELECT resolved_diagnostic_id FROM usage_counters) "
            "  AND id NOT IN (SELECT resolved_diagnostic_id FROM diagnosis_sessions WHERE resolved_diagnostic_id IS NOT NULL) "
            "ORDER BY id"
        )
    ).mappings().all()
    return [dict(row) for row in rows]
