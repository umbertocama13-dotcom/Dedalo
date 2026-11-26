"""Traceability and validation of diagnostics (point 1.5 of update.md), on MySQL and SQLite.

Seed: 36 validated diagnostics; 26, 27, 28 answer the welding-cell symptom of family 3.
Every test runs in a rolled-back transaction.
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.repositories import diagnostics_repository
from app.services import import_service, knowledge_base_service
from app.services.csv_service import CSV_COLUMNS

EXPERT_ID = 1
WELDING_CELL = "La cella di saldatura non completa il ciclo ed entra in allarme"
NEW = {
    "symptom_description": "La macchinetta del caffè eroga acqua fredda",
    "affected_component": "Resistenza",
    "probable_cause": "Resistenza interrotta.",
    "recommended_solution": "Sostituire la resistenza.",
}


def history(client: TestClient, headers: dict[str, str], diagnostic_id: int) -> list[dict[str, Any]]:
    response = client.get(f"/diagnostics/{diagnostic_id}/history", headers=headers)
    assert response.status_code == 200
    return response.json()


def proposed_ids(client: TestClient, headers: dict[str, str], text_: str = WELDING_CELL) -> set[int]:
    body = {"family_id": 3, "messages": [{"role": "operator", "content": text_}]}
    return {h["diagnostic_id"] for h in client.post("/diagnosis", json=body, headers=headers).json()["hypotheses"]}


# --- Existing rows ------------------------------------------------------------------------


def test_existing_diagnostics_are_validated(db_connection: Connection) -> None:
    statuses = {row["validation_status"] for row in diagnostics_repository.list_diagnostics(db_connection)}
    assert statuses == {"validated"}


# --- Draft never proposed -----------------------------------------------------------------


def test_a_draft_is_never_proposed_until_validated(
    client: TestClient, expert_headers: dict[str, str], operator_headers: dict[str, str]
) -> None:
    assert 26 in proposed_ids(client, operator_headers)
    row_26 = client.get("/diagnostics/26", headers=expert_headers).json()
    editable = {key: row_26[key] for key in ("symptom_description", "affected_component", "probable_cause", "recommended_solution", "family_id", "cycle_phase_id", "component_id")}

    # "Lascia in revisione" in the dialog of an edit: the diagnosis goes back to draft.
    client.put("/diagnostics/26", json={**editable, "validation_status": "draft"}, headers=expert_headers)
    assert 26 not in proposed_ids(client, operator_headers)

    validated = client.post("/diagnostics/26/validate", headers=expert_headers)
    assert (validated.status_code, validated.json()["validation_status"]) == (200, "validated")
    assert 26 in proposed_ids(client, operator_headers)


def test_new_diagnosis_follows_the_dialog_choice(client: TestClient, expert_headers: dict[str, str]) -> None:
    draft = client.post("/diagnostics", json={**NEW, "validation_status": "draft"}, headers=expert_headers).json()
    # Without the field (older clients) the diagnosis is validated, as before.
    default = client.post("/diagnostics", json=NEW, headers=expert_headers).json()

    assert (draft["validation_status"], default["validation_status"]) == ("draft", "validated")
    listed = client.get("/diagnostics?validation_status=draft", headers=expert_headers).json()
    assert [row["id"] for row in listed] == [draft["id"]]


def test_only_experts_validate_and_read_the_history(client: TestClient, operator_headers: dict[str, str]) -> None:
    assert client.post("/diagnostics/26/validate", headers=operator_headers).status_code == 403
    assert client.get("/diagnostics/26/history", headers=operator_headers).status_code == 403


# --- History ------------------------------------------------------------------------------


def test_create_update_validate_delete_each_leave_a_history_row(client: TestClient, expert_headers: dict[str, str]) -> None:
    created = client.post("/diagnostics", json={**NEW, "validation_status": "draft"}, headers=expert_headers).json()
    diagnostic_id = created["id"]
    client.put(f"/diagnostics/{diagnostic_id}", json={**NEW, "affected_component": "Termostato", "validation_status": "draft"}, headers=expert_headers)
    client.post(f"/diagnostics/{diagnostic_id}/validate", headers=expert_headers)
    client.post(f"/diagnostics/{diagnostic_id}/validate", headers=expert_headers)  # already validated: no new row
    client.delete(f"/diagnostics/{diagnostic_id}", headers=expert_headers)

    entries = history(client, expert_headers, diagnostic_id)
    assert [(e["operation"], e["affected_component"], e["validation_status"]) for e in entries] == [
        ("create", "Resistenza", "draft"),
        ("update", "Termostato", "draft"),
        ("validate", "Termostato", "validated"),
        ("delete", "Termostato", "validated"),
    ]
    assert {e["changed_by_username"] for e in entries} == {"expert_demo"}
    # The diagnosis is gone, its history is not.
    assert client.get(f"/diagnostics/{diagnostic_id}", headers=expert_headers).status_code == 404


def test_update_stores_who_changed_the_row(client: TestClient, expert_headers: dict[str, str]) -> None:
    created = client.post("/diagnostics", json=NEW, headers=expert_headers).json()
    assert created["updated_by"] is None

    updated = client.put(f"/diagnostics/{created['id']}", json=NEW, headers=expert_headers).json()

    assert updated["updated_by"] == EXPERT_ID


def test_history_of_a_diagnosis_that_never_existed_is_404(client: TestClient, expert_headers: dict[str, str]) -> None:
    assert client.get("/diagnostics/99999/history", headers=expert_headers).status_code == 404


# --- CSV import ---------------------------------------------------------------------------


def csv_file(header: list[str], *lines: str) -> bytes:
    return "\r\n".join((";".join(header), *lines)).encode("utf-8")


def test_import_without_status_column_loads_drafts_with_history(db_connection: Connection) -> None:
    legacy_header = [column for column in CSV_COLUMNS if column not in ("component_code", "validation_status")]
    new_line = ";;;;Il compressore si avvia di continuo;Compressore;Perdita sulla linea.;Cercare la perdita."
    row_26 = diagnostics_repository.get_diagnostic(db_connection, 26)
    line_26 = ";".join("" if row_26.get(column) is None else str(row_26[column]) for column in legacy_header)

    report = import_service.import_diagnostics_csv(db_connection, csv_file(legacy_header, new_line, line_26), created_by=EXPERT_ID, dry_run=False)

    # Row 26 changes only in its status (validated -> draft): it counts as an update.
    assert (report.to_create, report.to_update) == (1, 1)
    newest = max(row["id"] for row in diagnostics_repository.list_diagnostics(db_connection))
    assert diagnostics_repository.get_diagnostic(db_connection, newest)["validation_status"] == "draft"
    assert diagnostics_repository.get_diagnostic(db_connection, 26)["validation_status"] == "draft"
    operations = db_connection.execute(
        text("SELECT diagnostic_id, operation FROM diagnostics_history ORDER BY id")
    ).all()
    assert [tuple(row) for row in operations] == [(newest, "import"), (26, "import")]


def test_export_includes_the_status_and_reimporting_it_changes_nothing(db_connection: Connection) -> None:
    exported = knowledge_base_service.export_csv(db_connection)

    assert exported.decode("utf-8-sig").splitlines()[0].endswith('"validation_status"')
    report = import_service.import_diagnostics_csv(db_connection, exported, created_by=EXPERT_ID, dry_run=True)
    assert (report.errors, report.to_update, report.to_create) == ([], 0, 0)
