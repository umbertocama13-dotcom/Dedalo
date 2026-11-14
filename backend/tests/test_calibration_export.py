"""Calibration fixture from the consultation log (point 1.7), on MySQL and SQLite."""

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from scripts import export_calibration_fixture as export

WELDING_CELL = "La cella di saldatura non completa il ciclo ed entra in allarme"


def test_only_resolved_sessions_with_a_solution_become_cases() -> None:
    sessions = [
        {"conversation_id": "a" * 36, "outcome": "resolved", "resolved_diagnostic_id": 26, "family_id": 3,
         "cycle_phase_id": None, "machine_asset_id": 8, "first_text": "la cella si pianta"},
        {"conversation_id": "b" * 36, "outcome": "resolved", "resolved_diagnostic_id": None, "first_text": "x"},
        {"conversation_id": "c" * 36, "outcome": "escalated", "resolved_diagnostic_id": None, "first_text": "y"},
    ]

    cases = export.cases_from_sessions(sessions)

    assert cases == [
        {"id": "log-aaaaaaaa", "kind": "match", "query": "la cella si pianta", "family_id": 3, "cycle_phase_id": None,
         "machine_asset_id": 8, "expected": [26]}
    ]


def resolved_search(client: TestClient, headers: dict[str, str]) -> str:
    conversation_id = str(uuid.uuid4())
    body = {"family_id": 3, "station_asset_id": 4, "machine_asset_id": 8, "conversation_id": conversation_id,
            "messages": [{"role": "operator", "content": WELDING_CELL}]}
    client.post("/diagnosis", json=body, headers=headers)
    client.post(f"/diagnosis/sessions/{conversation_id}/outcome", json={"outcome": "resolved", "resolved_diagnostic_id": 26}, headers=headers)
    return conversation_id


def test_log_and_csv_export_give_the_same_case(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str], db_connection: Connection
) -> None:
    resolved_search(client, operator_headers)
    csv_bytes = client.get("/diagnosis/sessions/export", headers=expert_headers).content

    from_log = export.cases_from_sessions(export.sessions_from_log(db_connection))
    from_csv = export.cases_from_sessions(export.sessions_from_csv(csv_bytes, db_connection))

    assert from_log == from_csv
    assert [(case["query"], case["family_id"], case["machine_asset_id"], case["expected"]) for case in from_log] == [
        (WELDING_CELL, 3, 8, [26])
    ]


def test_the_example_fixture_is_never_overwritten(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["export", "--from-log", "--output", str(export.EXAMPLE_FIXTURE)])
    before = Path(export.EXAMPLE_FIXTURE).read_bytes()

    with pytest.raises(SystemExit):
        export.main()

    assert Path(export.EXAMPLE_FIXTURE).read_bytes() == before
    assert "queries" in json.loads(before)
