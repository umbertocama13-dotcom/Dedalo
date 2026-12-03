"""Calibration fixture from the consultation log of the 3.0 chat, on MySQL and SQLite.

Reuses the registry, problems and helpers of tests/test_chat.py.
"""

import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection

from scripts import export_calibration_fixture as export
from tests.test_chat import ROBOT, ask, problems, registry  # noqa: F401 - fixtures are found by name


def test_only_resolved_searches_with_a_problem_become_cases() -> None:
    sessions = [
        {"conversation_id": "a" * 36, "outcome": "resolved", "resolved_problem_id": 7, "line_code": "L01",
         "component_code": "R20", "model_name": None, "variant_code": None, "first_text": "il robot sbaglia la presa"},
        {"conversation_id": "b" * 36, "outcome": "resolved", "resolved_problem_id": None, "line_code": "L01", "first_text": "x"},
        {"conversation_id": "c" * 36, "outcome": "escalated", "resolved_problem_id": None, "line_code": "L01", "first_text": "y"},
    ]

    cases = export.cases_from_sessions(sessions)

    assert cases == [
        {"id": "log-aaaaaaaa", "kind": "match", "query": "il robot sbaglia la presa", "line": "L01", "component": "R20", "expected": [7]}
    ]


def test_log_and_csv_export_give_the_same_case(
    client: TestClient,
    operator_headers: dict[str, str],
    expert_headers: dict[str, str],
    registry: dict[str, int],  # noqa: F811
    problems: dict[str, int],  # noqa: F811
    db_connection: Connection,
) -> None:
    conversation = str(uuid.uuid4())
    context = {"component_id": registry["L01-R20"], "model_id": registry["Motore 4500"], "variant_id": registry["M-4501"]}
    ask(client, operator_headers, registry["L01"], ROBOT, conversation_id=conversation, **context)
    client.post(
        f"/chat/sessions/{conversation}/outcome",
        headers=operator_headers,
        json={"outcome": "resolved", "resolved_problem_id": problems["robot"], "resolved_cause_position": 1},
    )
    csv_bytes = client.get("/chat/sessions/export", headers=expert_headers).content

    from_log = export.cases_from_sessions(export.sessions_from_log(db_connection))
    from_csv = export.cases_from_sessions(export.sessions_from_csv(csv_bytes))

    assert from_log == from_csv
    assert from_log == [
        {
            "id": f"log-{conversation[:8]}",
            "kind": "match",
            "query": ROBOT,
            "line": "L01",
            "component": "R20",
            "model": "Motore 4500",
            "variant": "M-4501",
            "expected": [problems["robot"]],
        }
    ]


def test_the_example_fixture_is_never_overwritten(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["export", "--from-log", "--output", str(export.EXAMPLE_FIXTURE)])
    before = Path(export.EXAMPLE_FIXTURE).read_bytes()

    with pytest.raises(SystemExit):
        export.main()

    assert Path(export.EXAMPLE_FIXTURE).read_bytes() == before
    assert "queries" in json.loads(before)
