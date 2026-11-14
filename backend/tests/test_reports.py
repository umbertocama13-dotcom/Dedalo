"""Report of the consultation log (point 1.4 of update.md), on MySQL and SQLite.

Seed: 36 validated diagnostics, 26-28 answer the welding-cell symptom of family 3;
station 4 ST20 with machine 8. Every test runs in a rolled-back transaction.
"""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

WELDING_CELL = "La cella di saldatura non completa il ciclo ed entra in allarme"
COFFEE = "il caffè della macchinetta è freddo"


def consult(client: TestClient, headers: dict[str, str], text_: str, outcome: dict[str, Any] | None = None) -> str:
    conversation_id = str(uuid.uuid4())
    body = {"family_id": 3, "station_asset_id": 4, "machine_asset_id": 8, "conversation_id": conversation_id,
            "messages": [{"role": "operator", "content": text_}]}
    assert client.post("/diagnosis", json=body, headers=headers).status_code == 200
    if outcome is not None:
        client.post(f"/diagnosis/sessions/{conversation_id}/outcome", json=outcome, headers=headers)
    return conversation_id


def usage(client: TestClient, headers: dict[str, str], **params: Any) -> dict[str, Any]:
    response = client.get("/reports/usage", params=params, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_unanswered_lists_only_searches_without_a_sure_answer(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str]
) -> None:
    consult(client, operator_headers, WELDING_CELL)
    missing = consult(client, operator_headers, COFFEE)

    listed = client.get("/reports/unanswered", headers=expert_headers).json()

    assert [session["conversation_id"] for session in listed] == [missing]
    assert listed[0]["turns"][0]["operator_text"] == COFFEE


def test_usage_indicators_count_live_and_deleted_sessions_alike(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str]
) -> None:
    resolved = consult(client, operator_headers, WELDING_CELL, {"outcome": "resolved", "resolved_diagnostic_id": 26})
    consult(client, operator_headers, WELDING_CELL, {"outcome": "resolved", "resolved_diagnostic_id": 26})
    consult(client, operator_headers, COFFEE, {"outcome": "escalated"})
    consult(client, operator_headers, COFFEE)
    before = usage(client, expert_headers)

    # Deleting a session moves it into the counters: the indicators must not change.
    client.delete(f"/diagnosis/sessions/{resolved}", headers=expert_headers)
    after = usage(client, expert_headers)

    assert before == after
    assert after["consultations"] == 4
    assert {item["outcome"]: (item["sessions"], item["percentage"]) for item in after["outcomes"]} == {
        "resolved": (2, 50.0),
        "not_resolved": (0, 0.0),
        "escalated": (1, 25.0),
        "open": (1, 25.0),
    }
    assert (after["no_match"], after["no_match_percentage"]) == (2, 50.0)
    assert [(item["diagnostic_id"], item["times_resolved"]) for item in after["most_used"]] == [(26, 2)]
    never_used_ids = {item["id"] for item in after["never_used"]}
    assert 26 not in never_used_ids and 27 in never_used_ids


def test_usage_filters_by_period_family_and_station(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str]
) -> None:
    consult(client, operator_headers, WELDING_CELL)
    today = date.today()

    assert usage(client, expert_headers, date_from=today.isoformat(), date_to=today.isoformat())["consultations"] == 1
    assert usage(client, expert_headers, date_to=(today - timedelta(days=1)).isoformat())["consultations"] == 0
    assert usage(client, expert_headers, family_id=1)["consultations"] == 0
    assert usage(client, expert_headers, station_asset_id=4)["consultations"] == 1
    assert usage(client, expert_headers, station_asset_id=3)["consultations"] == 0


def test_period_filter_of_the_session_list(
    client: TestClient, operator_headers: dict[str, str], expert_headers: dict[str, str], db_connection: Connection
) -> None:
    old = consult(client, operator_headers, COFFEE)
    consult(client, operator_headers, COFFEE)
    db_connection.execute(
        text("UPDATE diagnosis_sessions SET started_at = :day WHERE conversation_id = :id"),
        {"day": "2026-01-10 08:00:00", "id": old},
    )

    january = client.get("/reports/unanswered", params={"date_from": "2026-01-10", "date_to": "2026-01-10"}, headers=expert_headers).json()

    assert [session["conversation_id"] for session in january] == [old]


def test_empty_log_gives_zero_indicators(client: TestClient, expert_headers: dict[str, str]) -> None:
    data = usage(client, expert_headers)

    assert (data["consultations"], data["no_match_percentage"], data["most_used"]) == (0, 0.0, [])
    assert len(data["never_used"]) == 36


def test_reports_are_for_experts_only(client: TestClient, operator_headers: dict[str, str]) -> None:
    assert client.get("/reports/usage", headers=operator_headers).status_code == 403
    assert client.get("/reports/unanswered", headers=operator_headers).status_code == 403
