"""Report of the consultation log (point 1.4 of update.md).

* "unanswered": the searches that ended in "no_match" or with low confidence, i.e. what
  the experts still have to write; they are the sessions still in the log.
* "usage": indicators over the whole log. The counting is done in SQL
  (reports_repository); here only shares are turned into percentages.

A diagnosis counts as "used" when an operator indicated it as the one that solved the
problem (outcome "resolved"): the log keeps that for deleted sessions too, while the
hypotheses merely shown are kept only for the sessions still in the log.
"""

from datetime import date
from typing import Any

from sqlalchemy import Connection

from app.repositories import diagnostics_repository, reports_repository
from app.schemas.reports import DiagnosticUsage, NeverUsedDiagnostic, OutcomeShare, UsageReport
from app.schemas.sessions import SessionOut
from app.services import consultation_log_service

OUTCOME_ORDER = ("resolved", "not_resolved", "escalated", "open")
MOST_USED_LIMIT = 10


def unanswered(connection: Connection, **filters: Any) -> list[SessionOut]:
    """Lists the searches still in the log that found nothing sure, newest first.

    Args:
        connection: Open database connection.
        **filters: date_from, date_to, family_id, station_asset_id, machine_asset_id.

    Returns:
        The sessions with their turns.
    """
    return consultation_log_service.list_sessions(connection, unanswered_only=True, **filters)


def usage(
    connection: Connection,
    date_from: date | None = None,
    date_to: date | None = None,
    family_id: int | None = None,
    station_asset_id: int | None = None,
) -> UsageReport:
    """Computes the usage indicators.

    Args:
        connection: Open database connection.
        date_from: First day included.
        date_to: Last day included.
        family_id: Only consultations of this family.
        station_asset_id: Only consultations on this station.

    Returns:
        Totals, share per outcome, share of "no_match", most and never used diagnoses.
    """
    rows = reports_repository.usage_breakdown(connection, date_from, date_to, family_id, station_asset_id)
    total = sum(row["sessions"] for row in rows)

    by_outcome = {outcome: 0 for outcome in OUTCOME_ORDER}
    resolved_counts: dict[int, int] = {}
    no_match = 0
    for row in rows:
        by_outcome[row["outcome"]] = by_outcome.get(row["outcome"], 0) + row["sessions"]
        if row["last_status"] == "no_match":
            no_match += row["sessions"]
        if row["resolved_diagnostic_id"]:
            resolved_counts[row["resolved_diagnostic_id"]] = resolved_counts.get(row["resolved_diagnostic_id"], 0) + row["sessions"]

    most_used = []
    for diagnostic_id, times in sorted(resolved_counts.items(), key=lambda item: (-item[1], item[0]))[:MOST_USED_LIMIT]:
        # A diagnosis deleted after being used keeps its counts: its texts are then unknown.
        current = diagnostics_repository.get_diagnostic(connection, diagnostic_id)
        most_used.append(
            DiagnosticUsage(
                diagnostic_id=diagnostic_id,
                symptom_description=current["symptom_description"] if current else None,
                affected_component=current["affected_component"] if current else None,
                times_resolved=times,
            )
        )

    return UsageReport(
        consultations=total,
        outcomes=[OutcomeShare(outcome=name, sessions=count, percentage=_percentage(count, total)) for name, count in by_outcome.items()],
        no_match=no_match,
        no_match_percentage=_percentage(no_match, total),
        most_used=most_used,
        never_used=[NeverUsedDiagnostic.model_validate(row) for row in reports_repository.never_used_diagnostics(connection)],
    )


def _percentage(part: int, total: int) -> float:
    """Share of the total in percent with one decimal; 0 when there is nothing to divide."""
    return round(100 * part / total, 1) if total else 0.0
