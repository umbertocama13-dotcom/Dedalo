"""Report of the 3.0 consultation log.

* "unanswered": the searches still in the log that ended in "no_match" or with low
  confidence, i.e. what the experts still have to write.
* "usage": indicators over the whole log (live sessions plus the counters of the deleted
  ones), counted in SQL by chat_log_repository; here they are grouped and turned into shares.

A problem counts as "used" when an operator indicated it as the one that solved the fault
(outcome "resolved"), with the cause and the solution that did it.
"""

from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy import Connection

from app.repositories import chat_log_repository, problems_repository
from app.repositories import registry_repository as registry
from app.schemas.chat_log import (
    CauseUsage,
    ChatSessionOut,
    ChatUsageReport,
    LineUsage,
    NeverUsedProblem,
    OutcomeShare,
    ProblemUsage,
    SolutionUsage,
)
from app.services import chat_log_service

OUTCOME_ORDER = ("resolved", "not_resolved", "escalated", "open")
MOST_USED_LIMIT = 10


def unanswered(connection: Connection, **filters: Any) -> list[ChatSessionOut]:
    """Lists the searches still in the log that found nothing sure, newest first.

    Args:
        connection: Open database connection.
        **filters: date_from, date_to, line_id, component_id.
    """
    return chat_log_service.list_sessions(connection, unanswered_only=True, **filters)


def usage(connection: Connection, date_from: date | None = None, date_to: date | None = None, line_id: int | None = None) -> ChatUsageReport:
    """Computes the usage indicators.

    Args:
        connection: Open database connection.
        date_from: First day included.
        date_to: Last day included.
        line_id: Only consultations on this line.

    Returns:
        Totals, share per outcome and of "no_match", consultations per line, most used
        problems with the causes and solutions that solved them, never used problems.
    """
    rows = chat_log_repository.usage_breakdown(connection, date_from, date_to, line_id)
    total = sum(row["sessions"] for row in rows)

    by_outcome = dict.fromkeys(OUTCOME_ORDER, 0)
    no_match = 0
    lines: dict[int, dict[str, int]] = defaultdict(lambda: {"sessions": 0, "resolved": 0, "no_match": 0})
    # problem -> cause -> solution -> times (solution 0 = not given).
    resolved: dict[int, dict[int, dict[int, int]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for row in rows:
        count = row["sessions"]
        by_outcome[row["outcome"]] = by_outcome.get(row["outcome"], 0) + count
        lines[row["line_id"]]["sessions"] += count
        if row["last_status"] == "no_match":
            no_match += count
            lines[row["line_id"]]["no_match"] += count
        if row["outcome"] == "resolved":
            lines[row["line_id"]]["resolved"] += count
            if row["resolved_problem_id"]:
                resolved[row["resolved_problem_id"]][row["resolved_cause_position"]][row["resolved_solution_position"]] += count

    line_codes = {line["id"]: line["code"] for line in registry.list_lines(connection)}
    return ChatUsageReport(
        consultations=total,
        outcomes=[OutcomeShare(outcome=name, sessions=count, percentage=_percentage(count, total)) for name, count in by_outcome.items()],
        no_match=no_match,
        no_match_percentage=_percentage(no_match, total),
        by_line=[
            LineUsage(line_id=line, line_code=line_codes.get(line), **values)
            for line, values in sorted(lines.items(), key=lambda item: line_codes.get(item[0], ""))
        ],
        most_used=_most_used(connection, resolved),
        never_used=[NeverUsedProblem.model_validate(row) for row in chat_log_repository.never_resolving_problems(connection)],
    )


def _most_used(connection: Connection, resolved: dict[int, dict[int, dict[int, int]]]) -> list[ProblemUsage]:
    """The problems solved most often, with the causes and solutions that solved them, most frequent first.

    A problem, cause or solution deleted after being used keeps its counts: its text is then None.
    """
    totals = {problem_id: sum(sum(solutions.values()) for solutions in causes.values()) for problem_id, causes in resolved.items()}
    report = []
    for problem_id, times in sorted(totals.items(), key=lambda item: (-item[1], item[0]))[:MOST_USED_LIMIT]:
        problem = problems_repository.get_problem(connection, problem_id)
        current_causes = {cause["position"]: cause for cause in problem["causes"]} if problem else {}
        causes = []
        for position, solutions in resolved[problem_id].items():
            if position == 0:
                continue  # resolved without saying which cause
            cause = current_causes.get(position)
            texts = {solution["position"]: solution["description"] for solution in cause["solutions"]} if cause else {}
            causes.append(
                CauseUsage(
                    position=position,
                    description=cause["description"] if cause else None,
                    times_resolved=sum(solutions.values()),
                    solutions=[
                        SolutionUsage(position=number, description=texts.get(number), times_resolved=count)
                        for number, count in sorted(solutions.items(), key=lambda item: (-item[1], item[0]))
                        if number
                    ],
                )
            )
        report.append(
            ProblemUsage(
                problem_id=problem_id,
                description=problem["description"] if problem else None,
                times_resolved=times,
                causes=sorted(causes, key=lambda cause: (-cause.times_resolved, cause.position)),
            )
        )
    return report


def _percentage(part: int, total: int) -> float:
    """Share of the total in percent with one decimal; 0 when there is nothing to divide."""
    return round(100 * part / total, 1) if total else 0.0
