"""Turns logged searches with a known outcome into a calibration fixture of the customer.

Run from the backend/ folder. Two sources, usable together:

    # sessions still in the log of the configured database (backend/.env)
    .venv/bin/python -m scripts.export_calibration_fixture --from-log --output ../calibrazione/cliente.json
    # CSV files exported from the Report page before deleting the sessions
    .venv/bin/python -m scripts.export_calibration_fixture --from-csv dedalo_consultazioni.csv --output ../calibrazione/cliente.json

Then evaluate the thresholds on it, against the customer's database:

    .venv/bin/python -m scripts.evaluate_matching --fixture ../calibrazione/cliente.json --database dedalo

Only searches marked "Risolto" with the solving hypothesis become cases ("match": the
expected diagnosis must be among the top candidates). The other outcomes say nothing
certain about the knowledge base (an expert called may still have found a diagnosis), so
they are left out. The output never overwrites the example fixture of the tests.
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
from app.repositories import assets_repository, catalog_repository, sessions_repository

EXAMPLE_FIXTURE = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "operator_queries.json").resolve()


def cases_from_sessions(sessions: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Builds the fixture cases from resolved sessions.

    Args:
        sessions: Dicts with conversation_id, outcome, resolved_diagnostic_id, family_id,
            cycle_phase_id, machine_asset_id and first_text (first operator message).

    Returns:
        One "match" case per resolved session with a solving diagnosis, in input order.
    """
    cases = []
    for session in sessions:
        if session["outcome"] != "resolved" or not session.get("resolved_diagnostic_id") or not session.get("first_text"):
            continue
        cases.append(
            {
                "id": f"log-{session['conversation_id'][:8]}",
                "kind": "match",
                "query": session["first_text"],
                "family_id": session.get("family_id"),
                "cycle_phase_id": session.get("cycle_phase_id"),
                "machine_asset_id": session.get("machine_asset_id"),
                "expected": [int(session["resolved_diagnostic_id"])],
            }
        )
    return cases


def sessions_from_log(connection: Connection) -> list[dict[str, Any]]:
    """Reads the sessions still in the log with their first operator message.

    Args:
        connection: Open connection on the customer's database.

    Returns:
        Session dicts in the format of ``cases_from_sessions``.
    """
    sessions = []
    for row in sessions_repository.list_sessions(connection):
        turns = sessions_repository.list_turns(connection, row["id"])
        sessions.append({**row, "first_text": turns[0]["operator_text"] if turns else None})
    return sessions


def sessions_from_csv(data: bytes, connection: Connection) -> list[dict[str, Any]]:
    """Reads a sessions CSV exported from the Report page (one line per turn).

    The export has names and codes, not ids: family, phase and machine are resolved
    against the database, so the CSV must come from the same installation.

    Args:
        data: Content of the CSV file.
        connection: Open connection on the customer's database.

    Returns:
        Session dicts in the format of ``cases_from_sessions``.
    """
    families = {row["family_name"].casefold(): row["id"] for row in catalog_repository.list_families(connection)}
    phases = {(row["family_id"], row["phase_number"]): row["id"] for row in catalog_repository.list_all_phases(connection)}
    machines = {row["code"].casefold(): row["id"] for row in assets_repository.list_assets_of_type(connection, "machine")}

    sessions: dict[str, dict[str, Any]] = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"):
        session = sessions.setdefault(row["conversation_id"], {"conversation_id": row["conversation_id"], "turns": []})
        session["turns"].append((int(row["turn_index"]), _unprotect(row["operator_text"])))
        family_id = families.get(row["family_name"].casefold()) if row["family_name"] else None
        session.update(
            {
                "outcome": row["outcome"],
                "resolved_diagnostic_id": int(row["resolved_diagnostic_id"]) if row["resolved_diagnostic_id"] else None,
                "family_id": family_id,
                "cycle_phase_id": phases.get((family_id, int(row["phase_number"]))) if row["phase_number"] and family_id else None,
                "machine_asset_id": machines.get(row["machine_code"].casefold()) if row["machine_code"] else None,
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
    parser.add_argument("--from-log", action="store_true", help="read the sessions still in the log of the database")
    parser.add_argument("--from-csv", nargs="*", default=[], type=Path, help="sessions CSV exported from the Report page")
    parser.add_argument("--database", default=None, help="MySQL database (default: DB_NAME of backend/.env)")
    parser.add_argument("--output", required=True, type=Path, help="fixture of the customer to write (JSON)")
    args = parser.parse_args()

    if args.output.resolve() == EXAMPLE_FIXTURE:
        parser.error("refusing to overwrite the example fixture of the tests: choose another --output")
    if not args.from_log and not args.from_csv:
        parser.error("give --from-log and/or --from-csv")

    engine = create_db_engine(get_settings(), args.database)
    try:
        with engine.connect() as connection:
            sessions = sessions_from_log(connection) if args.from_log else []
            for path in args.from_csv:
                sessions += sessions_from_csv(path.read_bytes(), connection)
    finally:
        engine.dispose()

    # The same conversation can be both in the log and in an older export: keep it once.
    unique = list({session["conversation_id"]: session for session in sessions}.values())
    cases = cases_from_sessions(unique)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps({"description": "Calibration cases from the consultation log of this installation.", "queries": cases},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"{len(cases)} cases written to {args.output} (from {len(unique)} sessions)")


if __name__ == "__main__":
    main()
