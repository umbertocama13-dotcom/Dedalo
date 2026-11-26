"""Consultation log (point 1.3 of update.md), on MySQL and SQLite.

The diagnosis requests go through the real route; every test runs in a rolled-back
transaction. Seed: diagnostics 26-28 answer the welding-cell symptom of family 3;
line 2, station 4 ST20 with machine 8 NAS-20.
"""

import json
import logging
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.config import Settings
from app.repositories import sessions_repository
from app.schemas.diagnosis import DiagnosisRequest, DiagnosisResponse
from app.services import consultation_log_service

WELDING_CELL = "La cella di saldatura non completa il ciclo ed entra in allarme"


def turn(client: TestClient, headers: dict[str, str], conversation_id: str | None, text_: str = WELDING_CELL, **extra: Any) -> dict[str, Any]:
    body = {"family_id": 3, "station_asset_id": 4, "machine_asset_id": 8, "messages": [{"role": "operator", "content": text_}], **extra}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    response = client.post("/diagnosis", json=body, headers=headers)
    assert response.status_code == 200
    return response.json()


def count(connection: Connection, table: str) -> int:
    return connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()


@pytest.fixture
def conversation_id() -> str:
    return str(uuid.uuid4())


# --- Recording ----------------------------------------------------------------------------


def test_without_conversation_id_nothing_is_logged_and_the_answer_is_unchanged(
    client: TestClient, operator_headers: dict[str, str], db_connection: Connection, conversation_id: str
) -> None:
    plain = turn(client, operator_headers, None)
    logged = turn(client, operator_headers, conversation_id)

    assert plain == logged
    assert count(db_connection, "diagnosis_sessions") == 1  # only the second request


def test_each_turn_stores_text_answer_and_hypotheses(
    client: TestClient, operator_headers: dict[str, str], db_connection: Connection, conversation_id: str
) -> None:
    first = turn(client, operator_headers, conversation_id)
    turn(client, operator_headers, conversation_id, "il caffè della macchinetta è freddo")

    session = consultation_log_service.get_session(db_connection, conversation_id)
    assert (session.user_id, session.family_id, session.station_asset_id, session.machine_asset_id) == (2, 3, 4, 8)
    assert (session.outcome, session.last_status) == ("open", "no_match")
    assert [t.operator_text for t in session.turns] == [WELDING_CELL, "il caffè della macchinetta è freddo"]
    shown = json.loads(session.turns[0].hypotheses_json)
    assert [item["diagnostic_id"] for item in shown] == [h["diagnostic_id"] for h in first["hypotheses"]]
    assert session.turns[0].unknown_probability == first["unknown_probability"]


def test_privacy_option_stores_no_user(
    db_connection: Connection, settings: Settings, conversation_id: str
) -> None:
    request = DiagnosisRequest(family_id=3, messages=[{"role": "operator", "content": "x"}], conversation_id=conversation_id)
    response = DiagnosisResponse(status="no_match", mode="deterministic", message="m")

    consultation_log_service.record_turn(db_connection, request, response, user_id=2, settings=settings.model_copy(update={"log_user_id": False}))

    assert consultation_log_service.get_session(db_connection, conversation_id).user_id is None


def test_a_failing_log_write_never_breaks_the_diagnosis(
    db_connection: Connection, settings: Settings, caplog: pytest.LogCaptureFixture, conversation_id: str
) -> None:
    # A family that does not exist violates the foreign key of diagnosis_sessions.
    request = DiagnosisRequest(family_id=999, messages=[{"role": "operator", "content": "x"}], conversation_id=conversation_id)
    response = DiagnosisResponse(status="no_match", mode="deterministic", message="m")

    with caplog.at_level(logging.ERROR):
        consultation_log_service.record_turn(db_connection, request, response, user_id=2, settings=settings)

    assert "Consultation log not written" in caplog.text
    # The request transaction is still usable after the failed write.
    assert count(db_connection, "diagnosis_sessions") == 0


# --- Outcome ------------------------------------------------------------------------------


def test_outcome_is_overwritten_and_closes_the_session(
    client: TestClient, operator_headers: dict[str, str], conversation_id: str
) -> None:
    turn(client, operator_headers, conversation_id)
    url = f"/diagnosis/sessions/{conversation_id}/outcome"

    first = client.post(url, json={"outcome": "not_resolved", "note": "provato tutto"}, headers=operator_headers)
    second = client.post(url, json={"outcome": "resolved", "resolved_diagnostic_id": 26}, headers=operator_headers)

    assert first.status_code == 200 and first.json()["closed_at"] is not None
    data = second.json()
    assert (data["outcome"], data["resolved_diagnostic_id"], data["outcome_note"]) == ("resolved", 26, None)
    assert data["outcome_updated_at"] is not None


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"outcome": "not_resolved", "resolved_diagnostic_id": 26}, 400),  # diagnosis only with "resolved"
        ({"outcome": "resolved", "resolved_diagnostic_id": 999}, 404),
        ({"outcome": "maybe"}, 400),
    ],
)
def test_invalid_outcome_is_refused(
    client: TestClient, operator_headers: dict[str, str], conversation_id: str, payload: dict[str, Any], expected: int
) -> None:
    turn(client, operator_headers, conversation_id)
    assert client.post(f"/diagnosis/sessions/{conversation_id}/outcome", json=payload, headers=operator_headers).status_code == expected


def test_outcome_of_an_unknown_conversation_is_404(client: TestClient, operator_headers: dict[str, str], conversation_id: str) -> None:
    assert client.post(f"/diagnosis/sessions/{conversation_id}/outcome", json={"outcome": "resolved"}, headers=operator_headers).status_code == 404


# --- Delete, counters, export -------------------------------------------------------------


def test_discard_folds_the_session_into_the_counters_then_deletes_it(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str], db_connection: Connection
) -> None:
    ids = [str(uuid.uuid4()) for _ in range(3)]
    for cid in ids:
        turn(client, operator_headers, cid)
    client.post(f"/diagnosis/sessions/{ids[0]}/outcome", json={"outcome": "resolved", "resolved_diagnostic_id": 26}, headers=operator_headers)

    for cid in ids:
        assert client.delete(f"/diagnosis/sessions/{cid}", headers=expert_headers).status_code == 200

    assert count(db_connection, "diagnosis_sessions") == count(db_connection, "diagnosis_turns") == 0
    counters = sessions_repository.list_counters(db_connection)
    assert sum(row["session_count"] for row in counters) == 3
    resolved = [row for row in counters if row["outcome"] == "resolved"]
    assert [(row["resolved_diagnostic_id"], row["line_asset_id"], row["station_asset_id"], row["session_count"]) for row in resolved] == [(26, 2, 4, 1)]
    # Two open sessions with identical dimensions share one counter row (upsert).
    assert [row["session_count"] for row in counters if row["outcome"] == "open"] == [2]


def test_only_experts_list_export_and_delete(
    client: TestClient, operator_headers: dict[str, str], conversation_id: str
) -> None:
    turn(client, operator_headers, conversation_id)
    assert client.get("/diagnosis/sessions", headers=operator_headers).status_code == 403
    assert client.get("/diagnosis/sessions/export", headers=operator_headers).status_code == 403
    assert client.delete(f"/diagnosis/sessions/{conversation_id}", headers=operator_headers).status_code == 403


def test_export_has_one_line_per_turn(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str], conversation_id: str
) -> None:
    turn(client, operator_headers, conversation_id)
    turn(client, operator_headers, conversation_id, "=SOMMA(A1) non parte")

    content = client.get("/diagnosis/sessions/export", headers=expert_headers).content.decode("utf-8-sig")

    lines = content.strip().split("\r\n")
    assert lines[0].startswith('"conversation_id";"started_at";"username"')
    assert len(lines) == 3
    assert "'=SOMMA(A1) non parte" in content  # protected against Excel formulas


def test_list_filters_unanswered_sessions(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str]
) -> None:
    answered, unanswered = str(uuid.uuid4()), str(uuid.uuid4())
    turn(client, operator_headers, answered)
    turn(client, operator_headers, unanswered, "il caffè della macchinetta è freddo")

    listed = client.get("/diagnosis/sessions?unanswered_only=true", headers=expert_headers).json()

    assert [session["conversation_id"] for session in listed] == [unanswered]


# --- Diagnosis created from a search ------------------------------------------------------

NEW_DIAGNOSTIC = {
    "symptom_description": "La macchinetta del caffè eroga acqua fredda",
    "affected_component": "Resistenza",
    "probable_cause": "Resistenza interrotta.",
    "recommended_solution": "Sostituire la resistenza.",
}


def test_creating_a_diagnosis_from_a_search_deletes_the_search(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str], db_connection: Connection, conversation_id: str
) -> None:
    turn(client, operator_headers, conversation_id, "il caffè della macchinetta è freddo")

    created = client.post(f"/diagnostics?source_conversation_id={conversation_id}", json=NEW_DIAGNOSTIC, headers=expert_headers)

    assert created.status_code == 201
    assert sessions_repository.get_session(db_connection, conversation_id) is None
    assert sum(row["session_count"] for row in sessions_repository.list_counters(db_connection)) == 1


def test_creation_and_deletion_are_atomic(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str], db_connection: Connection, conversation_id: str
) -> None:
    turn(client, operator_headers, conversation_id)
    diagnostics_before = count(db_connection, "diagnostics")

    # Invalid diagnosis (unknown family): nothing is created and the search stays.
    failed = client.post(f"/diagnostics?source_conversation_id={conversation_id}", json={**NEW_DIAGNOSTIC, "family_id": 999}, headers=expert_headers)
    # Unknown search: the diagnosis is not created either.
    unknown = client.post(f"/diagnostics?source_conversation_id={uuid.uuid4()}", json=NEW_DIAGNOSTIC, headers=expert_headers)

    assert (failed.status_code, unknown.status_code) == (404, 404)
    assert count(db_connection, "diagnostics") == diagnostics_before
    assert sessions_repository.get_session(db_connection, conversation_id) is not None
