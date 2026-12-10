"""Knowledge base endpoints: problems with causes, solutions and flags.

Every test runs through the API on MySQL and SQLite, inside a rolled-back transaction. The
registry is written directly in the database by the ``registry`` fixture:

    L01: ST01 > R10, ST02 > R20         L02: ST01 > R10         L03 (inactive)
    model "Motore 4500": variants M-4500, M-4501;  inactive component L01 R99
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from tests.conftest import EXPERT_ID


def _insert(connection: Connection, sql: str, **values: Any) -> int:
    return int(connection.execute(text(sql), values).lastrowid)


@pytest.fixture
def registry(db_connection: Connection) -> dict[str, int]:
    """Writes the registry of the module docstring and returns the ids by name."""
    ids: dict[str, int] = {}
    for code, active in (("L01", True), ("L02", True), ("L03", False)):
        ids[code] = _insert(
            db_connection, "INSERT INTO production_lines (code, name, is_active) VALUES (:c, :c, :a)", c=code, a=active
        )
    for line, station, position in (("L01", "ST01", 10), ("L01", "ST02", 20), ("L02", "ST01", 10)):
        ids[f"{line}-{station}"] = _insert(
            db_connection,
            "INSERT INTO stations (line_id, code, name, position) VALUES (:l, :c, :c, :p)",
            l=ids[line],
            c=station,
            p=position,
        )
    for line, station, component, active in (
        ("L01", "ST01", "R10", True),
        ("L01", "ST02", "R20", True),
        ("L02", "ST01", "R10", True),
        ("L01", "ST02", "R99", False),
    ):
        ids[f"{line}-{component}"] = _insert(
            db_connection,
            "INSERT INTO components (line_id, station_id, code, name, is_active) VALUES (:l, :s, :c, 'Robot', :a)",
            l=ids[line],
            s=ids[f"{line}-{station}"],
            c=component,
            a=active,
        )
    ids["Motore 4500"] = _insert(db_connection, "INSERT INTO product_models (name) VALUES ('Motore 4500')")
    for variant in ("M-4500", "M-4501"):
        ids[variant] = _insert(
            db_connection, "INSERT INTO model_variants (model_id, code) VALUES (:m, :c)", m=ids["Motore 4500"], c=variant
        )
    return ids


def example(registry: dict[str, int], **changes: Any) -> dict[str, Any]:
    """The robot example of the requirements, flagged on L01 (R20 only) and L02, model Motore 4500."""
    body = {
        "description": "Il robot non posiziona il pezzo correttamente",
        "causes": [
            {
                "description": "Il pezzo non è stato preso correttamente",
                "solutions": [
                    {"description": "Il pezzo era stato depositato male nella stazione precedente, regolare la stazione precedente"},
                    {"description": "Le chele del robot sono allentate: serrare e sistemare le chele del manipolatore"},
                    {"description": "Non arriva abbastanza aria alle chele: controllare che non ci siano tubi rotti o ostruiti"},
                ],
            },
            {"description": "Il centraggio è sbagliato", "solutions": [{"description": "Verificare che i centraggi siano del modello corretto"}]},
            {
                "description": "Il robot è andato a sbattere e ha perso i riferimenti",
                "solutions": [
                    {"description": "Rifare la posizione del robot per questo singolo modello"},
                    {"description": "Eseguire la presa riferimenti del robot per i riallineamenti"},
                ],
            },
        ],
        "line_ids": [registry["L01"], registry["L02"]],
        "component_ids": [registry["L01-R20"]],
        "model_ids": [registry["Motore 4500"]],
        "variant_ids": [],
    }
    return {**body, **changes}


def one_cause(description: str = "Causa", solution: str = "Soluzione") -> list[dict[str, Any]]:
    return [{"description": description, "solutions": [{"description": solution}]}]


def count_problems(connection: Connection) -> int:
    return connection.execute(text("SELECT COUNT(*) FROM problems")).scalar_one()


# --- Create and read ---------------------------------------------------------------------------


def test_problem_is_stored_whole_with_numbered_causes_and_solutions(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]
) -> None:
    response = client.post("/problems", headers=expert_headers, json=example(registry))

    assert response.status_code == 201
    problem = response.json()
    assert problem["validation_status"] == "draft"  # never proposed in the chat until validated
    assert problem["created_by"] == EXPERT_ID
    assert [cause["position"] for cause in problem["causes"]] == [1, 2, 3]
    assert [solution["position"] for solution in problem["causes"][0]["solutions"]] == [1, 2, 3]
    assert problem["causes"][2]["solutions"][1]["description"].startswith("Eseguire la presa riferimenti")
    assert sorted(problem["line_ids"]) == sorted([registry["L01"], registry["L02"]])
    assert problem["component_ids"] == [registry["L01-R20"]]
    assert problem["model_ids"] == [registry["Motore 4500"]]
    assert client.get(f"/problems/{problem['id']}", headers=expert_headers).json() == problem


def test_problem_without_flags_is_valid_everywhere(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]
) -> None:
    body = example(registry, line_ids=[], component_ids=[], model_ids=[])

    problem = client.post("/problems", headers=expert_headers, json=body).json()

    assert (problem["line_ids"], problem["component_ids"], problem["model_ids"], problem["variant_ids"]) == ([], [], [], [])


def test_repeated_flags_are_stored_once(client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]) -> None:
    body = example(registry, line_ids=[registry["L01"], registry["L01"]], component_ids=[], variant_ids=[registry["M-4500"]] * 2)

    problem = client.post("/problems", headers=expert_headers, json=body).json()

    assert problem["line_ids"] == [registry["L01"]]
    assert problem["variant_ids"] == [registry["M-4500"]]


def test_list_filters_by_text_in_problem_causes_and_solutions(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]
) -> None:
    robot = client.post("/problems", headers=expert_headers, json=example(registry)).json()
    other = client.post(
        "/problems",
        headers=expert_headers,
        json=example(registry, description="Il nastro si ferma", causes=one_cause("Fotocellula sporca al 100%", "Pulire"), validation_status="validated"),
    ).json()

    def ids(**params: str) -> list[int]:
        return [item["id"] for item in client.get("/problems", headers=expert_headers, params=params).json()]

    assert ids() == [robot["id"], other["id"]]
    assert ids(search="centraggio") == [robot["id"]]  # in a cause
    assert ids(search="TUBI ROTTI") == [robot["id"]]  # in a solution, any case
    # "%" and "_" are searched literally: as LIKE wildcards they would match every problem.
    assert ids(search="%") == [other["id"]]
    assert ids(search="_") == []
    assert ids(validation_status="draft") == [robot["id"]]


# --- Flags that are refused ------------------------------------------------------------------


def test_component_without_its_line_is_refused_and_nothing_is_written(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], db_connection: Connection
) -> None:
    before = count_problems(db_connection)

    response = client.post("/problems", headers=expert_headers, json=example(registry, line_ids=[registry["L02"]]))

    assert response.status_code == 400
    assert "R20" in response.json()["detail"]
    assert count_problems(db_connection) == before


@pytest.mark.parametrize("field", ["line_ids", "component_ids", "model_ids", "variant_ids"])
def test_unknown_flagged_element_is_refused(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], field: str
) -> None:
    body = example(registry, line_ids=[registry["L01"]], component_ids=[], model_ids=[])

    assert client.post("/problems", headers=expert_headers, json={**body, field: [99999]}).status_code == 404


def test_inactive_element_cannot_be_flagged_anew_but_an_existing_flag_stays(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], db_connection: Connection
) -> None:
    refused = client.post("/problems", headers=expert_headers, json=example(registry, line_ids=[registry["L03"]], component_ids=[]))
    assert refused.status_code == 400
    refused = client.post("/problems", headers=expert_headers, json=example(registry, component_ids=[registry["L01-R99"]]))
    assert refused.status_code == 400

    problem = client.post("/problems", headers=expert_headers, json=example(registry)).json()
    db_connection.execute(text("UPDATE production_lines SET is_active = 0 WHERE id = :id"), {"id": registry["L02"]})

    # Line L02 was flagged before it was deactivated: the problem can still be saved.
    assert client.put(f"/problems/{problem['id']}", headers=expert_headers, json=example(registry)).status_code == 200


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"causes": []}, id="no-cause"),
        pytest.param({"causes": [{"description": "Causa", "solutions": []}]}, id="cause-without-solution"),
        pytest.param({"causes": [{"description": "  ", "solutions": [{"description": "Soluzione"}]}]}, id="empty-cause"),
        pytest.param({"causes": one_cause(solution=" ")}, id="empty-solution"),
        pytest.param({"description": "   "}, id="empty-problem"),
        pytest.param({"description": "x" * 501}, id="problem-too-long"),
        pytest.param({"validation_status": "approved"}, id="unknown-status"),
    ],
)
def test_incomplete_problem_is_refused(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], changes: dict[str, Any]
) -> None:
    assert client.post("/problems", headers=expert_headers, json=example(registry, **changes)).status_code == 400


# --- Update, validate, delete, history ---------------------------------------------------------


def test_update_replaces_the_whole_problem(client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]) -> None:
    problem = client.post("/problems", headers=expert_headers, json=example(registry)).json()

    changed = client.put(
        f"/problems/{problem['id']}",
        headers=expert_headers,
        json=example(
            registry,
            causes=one_cause("Il centraggio è sbagliato", "Verificare i centraggi"),
            line_ids=[registry["L02"]],
            component_ids=[registry["L02-R10"]],
            model_ids=[],
            variant_ids=[registry["M-4501"]],
            validation_status="validated",
        ),
    ).json()

    assert [cause["description"] for cause in changed["causes"]] == ["Il centraggio è sbagliato"]
    assert changed["causes"][0]["position"] == 1
    assert (changed["line_ids"], changed["component_ids"]) == ([registry["L02"]], [registry["L02-R10"]])
    assert (changed["model_ids"], changed["variant_ids"]) == ([], [registry["M-4501"]])
    assert (changed["validation_status"], changed["updated_by"]) == ("validated", EXPERT_ID)
    assert client.put("/problems/99999", headers=expert_headers, json=example(registry)).status_code == 404


def test_validation_is_recorded_once(client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]) -> None:
    problem = client.post("/problems", headers=expert_headers, json=example(registry)).json()

    first = client.post(f"/problems/{problem['id']}/validate", headers=expert_headers)
    second = client.post(f"/problems/{problem['id']}/validate", headers=expert_headers)

    assert first.json()["validation_status"] == second.json()["validation_status"] == "validated"
    history = client.get(f"/problems/{problem['id']}/history", headers=expert_headers).json()
    assert [entry["operation"] for entry in history] == ["create", "validate"]
    assert client.post("/problems/99999/validate", headers=expert_headers).status_code == 404


def test_history_keeps_every_version_also_after_the_delete(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]
) -> None:
    problem = client.post("/problems", headers=expert_headers, json=example(registry)).json()
    client.put(
        f"/problems/{problem['id']}", headers=expert_headers, json=example(registry, description="Il robot sbaglia la presa")
    )

    assert client.delete(f"/problems/{problem['id']}", headers=expert_headers).status_code == 200
    assert client.get(f"/problems/{problem['id']}", headers=expert_headers).status_code == 404

    history = client.get(f"/problems/{problem['id']}/history", headers=expert_headers).json()
    assert [entry["operation"] for entry in history] == ["create", "update", "delete"]
    assert history[0]["snapshot"]["description"] == "Il robot non posiziona il pezzo correttamente"
    assert history[2]["snapshot"]["description"] == "Il robot sbaglia la presa"
    assert history[2]["snapshot"]["causes"][0]["solutions"][2]["description"].startswith("Non arriva abbastanza aria")
    assert history[2]["snapshot"]["component_ids"] == [registry["L01-R20"]]
    assert history[0]["changed_by_username"] is not None


def test_delete_removes_causes_solutions_and_flags(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], db_connection: Connection
) -> None:
    problem = client.post("/problems", headers=expert_headers, json=example(registry)).json()

    client.delete(f"/problems/{problem['id']}", headers=expert_headers)

    for table in ("problem_causes", "problem_lines", "problem_components", "problem_models"):
        assert db_connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one() == 0
    assert client.delete(f"/problems/{problem['id']}", headers=expert_headers).status_code == 404
    assert client.get("/problems/99999/history", headers=expert_headers).status_code == 404


# --- Permissions -------------------------------------------------------------------------------


def test_operators_read_but_never_write(
    client: TestClient,
    expert_headers: dict[str, str],
    operator_headers: dict[str, str],
    registry: dict[str, int],
    db_connection: Connection,
) -> None:
    problem = client.post("/problems", headers=expert_headers, json=example(registry)).json()
    path = f"/problems/{problem['id']}"
    before = count_problems(db_connection)

    assert client.get("/problems", headers=operator_headers).status_code == 200
    assert client.get(path, headers=operator_headers).status_code == 200
    assert client.post("/problems", headers=operator_headers, json=example(registry)).status_code == 403
    assert client.put(path, headers=operator_headers, json=example(registry)).status_code == 403
    assert client.post(f"{path}/validate", headers=operator_headers).status_code == 403
    assert client.delete(path, headers=operator_headers).status_code == 403
    assert client.get(f"{path}/history", headers=operator_headers).status_code == 403
    assert count_problems(db_connection) == before
    assert client.get("/problems").status_code == 401
    assert client.post("/problems", json=example(registry)).status_code == 401
