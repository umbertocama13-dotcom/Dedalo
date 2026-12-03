"""Turns logged searches with a known outcome into a calibration fixture of the customer.

Run from the backend/ folder. Two sources, usable together:

    # searches still in the log of the configured database (backend/.env)
    .venv/bin/python -m scripts.export_calibration_fixture --from-log --output ../calibrazione/cliente.json
    # CSV files exported from the Report page before deleting the searches
    .venv/bin/python -m scripts.export_calibration_fixture --from-csv dedalo_ricerche.csv --output ../calibrazione/cliente.json

Then evaluate the thresholds on it, against the customer's database:

    .venv/bin/python -m scripts.evaluate_matching --fixture ../calibrazione/cliente.json --database dedalo

Only searches marked "Risolto" with the solving problem become cases ("match": the expected
problem must be among the top candidates). The other outcomes say nothing certain about the
knowledge base (an expert called may still have found a problem), so they are left out.
The context is written with codes (line, component, model, variant), as in the example
fixture. The output never overwrites the example fixture of the tests.
"""

import argparse
import csv
import io
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from sqlalchemy import Connection

from app.config import get_settings
from app.db import create_db_engine
from app.repositories import chat_log_repository

EXAMPLE_FIXTURE = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "problem_queries.json").resolve()


def cases_from_sessions(sessions: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Builds the fixture cases from resolved searches.

    Args:
        sessions: Dicts with conversation_id, outcome, resolved_problem_id, line_code,
            component_code, model_name, variant_code and first_text (first operator message).

    Returns:
        One "match" case per resolved search with a solving problem, in input order.
    """
    cases = []
    for session in sessions:
        if session["outcome"] != "resolved" or not session.get("resolved_problem_id") or not session.get("first_text"):
            continue
        case: dict[str, Any] = {
            "id": f"log-{session['conversation_id'][:8]}",
            "kind": "match",
            "query": session["first_text"],
            "line": session["line_code"],
        }
        for key, column in (("component", "component_code"), ("model", "model_name"), ("variant", "variant_code")):
            if session.get(column):
                case[key] = session[column]
        case["expected"] = [int(session["resolved_problem_id"])]
        cases.append(case)
    return cases


def sessions_from_log(connection: Connection) -> list[dict[str, Any]]:
    """Reads the searches still in the log with their first operator message.

    Args:
        connection: Open connection on the customer's database.

    Returns:
        Session dicts in the format of ``cases_from_sessions``.
    """
    sessions = []
    for row in chat_log_repository.list_sessions(connection):
        turns = chat_log_repository.list_turns(connection, row["id"])
        sessions.append({**row, "first_text": turns[0]["operator_text"] if turns else None})
    return sessions


def sessions_from_csv(data: bytes) -> list[dict[str, Any]]:
    """Reads a searches CSV exported from the Report page (one line per turn).

    Args:
        data: Content of the CSV file.

    Returns:
        Session dicts in the format of ``cases_from_sessions``.
    """
    sessions: dict[str, dict[str, Any]] = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"):
        session = sessions.setdefault(row["conversation_id"], {"conversation_id": row["conversation_id"], "turns": []})
        session["turns"].append((int(row["turn_index"]), _unprotect(row["operator_text"])))
        session.update(
            {
                "outcome": row["outcome"],
                "resolved_problem_id": int(row["resolved_problem_id"]) if row["resolved_problem_id"] else None,
                "line_code": _unprotect(row["line_code"]),
                "component_code": _unprotect(row["component_code"]) or None,
                "model_name": _unprotect(row["model_name"]) or None,
                "variant_code": _unprotect(row["variant_code"]) or None,
            }
        )
    for session in sessions.values():
        session["first_text"] = min(session.pop("turns"))[1]
    return list(sessions.values())


def _unprotect(value: str) -> str:
    """Removes the apostrophe the CSV export adds before texts Excel would run as formulas."""
    return value[1:] if value.startswith("'") and value[1:2] in ("=", "+", "-", "@") else value


def main() -> None:
    """Parses arguments, collects the cases and writes the fixture."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from-log", action="store_true", help="read the searches still in the log of the database")
    parser.add_argument("--from-csv", nargs="*", default=[], type=Path, help="searches CSV exported from the Report page")
    parser.add_argument("--database", default=None, help="MySQL database (default: DB_NAME of backend/.env)")
    parser.add_argument("--output", required=True, type=Path, help="fixture of the customer to write (JSON)")
    args = parser.parse_args()

    if args.output.resolve() == EXAMPLE_FIXTURE:
        parser.error("refusing to overwrite the example fixture of the tests: choose another --output")
    if not args.from_log and not args.from_csv:
        parser.error("give --from-log and/or --from-csv")

    sessions = []
    if args.from_log:
        engine = create_db_engine(get_settings(), args.database)
        try:
            with engine.connect() as connection:
                sessions = sessions_from_log(connection)
        finally:
            engine.dispose()
    for path in args.from_csv:
        sessions += sessions_from_csv(path.read_bytes())

    # The same conversation can be both in the log and in an older export: keep it once.
    unique = list({session["conversation_id"]: session for session in sessions}.values())
    cases = cases_from_sessions(unique)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps({"description": "Calibration cases from the consultation log of this installation.", "queries": cases},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"{len(cases)} cases written to {args.output} (from {len(unique)} searches)")


if __name__ == "__main__":
    main()
