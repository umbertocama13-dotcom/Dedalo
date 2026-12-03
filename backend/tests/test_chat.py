"""The 3.0 chat through the API: context checks, flag filtering, ranked causes, log and outcome.

Runs on MySQL and SQLite inside a rolled-back transaction, with the fake embedder (sentences
sharing more words are closer). Registry written by the ``registry`` fixture:

    L01: ST01 > R10, ST02 > R20      L02: ST01 > R10      L03 (inactive)
    Motore 4500: M-4500 (L01), M-4501 (L01, L02), M-4599 (L01, inactive)
    Motore 9000: M-9000 (L02)

Problems are created through the problems API by the ``problems`` fixture.
"""

import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.services.ai.base import AIProvider, AIProviderError

ROBOT = "il robot non posiziona il pezzo correttamente nella stazione"
SCREW = "l'avvitatore segnala coppia fuori range e la vite resta lasca"
BELT = "il nastro trasportatore si ferma a intermittenza durante il ciclo"
PRESS = "la pressa non chiude lo stampo e segnala errore di sicurezza"


def _insert(connection: Connection, sql: str, **values: Any) -> int:
    return int(connection.execute(text(sql), values).lastrowid)


@pytest.fixture
def registry(db_connection: Connection) -> dict[str, int]:
    ids: dict[str, int] = {}
    for code, active in (("L01", True), ("L02", True), ("L03", False)):
        ids[code] = _insert(db_connection, "INSERT INTO production_lines (code, name, is_active) VALUES (:c, :c, :a)", c=code, a=active)
    for line, station in (("L01", "ST01"), ("L01", "ST02"), ("L02", "ST01")):
        ids[f"{line}-{station}"] = _insert(
            db_connection, "INSERT INTO stations (line_id, code, name, position) VALUES (:l, :c, :c, 10)", l=ids[line], c=station
        )
    for line, station, component in (("L01", "ST01", "R10"), ("L01", "ST02", "R20"), ("L02", "ST01", "R10")):
        ids[f"{line}-{component}"] = _insert(
            db_connection,
            "INSERT INTO components (line_id, station_id, code, name) VALUES (:l, :s, :c, 'Robot')",
            l=ids[line],
            s=ids[f"{line}-{station}"],
            c=component,
        )
    for model in ("Motore 4500", "Motore 9000"):
        ids[model] = _insert(db_connection, "INSERT INTO product_models (name) VALUES (:n)", n=model)
    for model, variant, lines, active in (
        ("Motore 4500", "M-4500", ["L01"], True),
        ("Motore 4500", "M-4501", ["L01", "L02"], True),
        ("Motore 4500", "M-4599", ["L01"], False),
        ("Motore 9000", "M-9000", ["L02"], True),
    ):
        ids[variant] = _insert(
            db_connection, "INSERT INTO model_variants (model_id, code, is_active) VALUES (:m, :c, :a)", m=ids[model], c=variant, a=active
        )
        for line in lines:
            db_connection.execute(text("INSERT INTO line_variants (line_id, variant_id) VALUES (:l, :v)"), {"l": ids[line], "v": ids[variant]})
    return ids


def causes(*texts: str) -> list[dict[str, Any]]:
    return [{"description": cause, "solutions": [{"description": f"{cause}: prima soluzione"}, {"description": f"{cause}: seconda soluzione"}]} for cause in texts]


@pytest.fixture
def problems(client: TestClient, expert_headers: dict[str, str], registry: dict[str, int]) -> dict[str, int]:
    """Robot: L01, component R20 only. Screw: everywhere, model Motore 4500. Belt: L02.
    Press: variant M-4501. Draft: same words as the robot, never proposed."""
    bodies = {
        "robot": {
            "description": ROBOT,
            "causes": causes("Pezzo preso male", "Centraggio sbagliato", "Riferimenti persi"),
            "line_ids": [registry["L01"]],
            "component_ids": [registry["L01-R20"]],
        },
        "screw": {"description": SCREW, "causes": causes("Filetto fuori tolleranza"), "model_ids": [registry["Motore 4500"]]},
        "belt": {"description": BELT, "causes": causes("Fotocellula sporca"), "line_ids": [registry["L02"]]},
        "press": {"description": PRESS, "causes": causes("Sensore porta guasto"), "variant_ids": [registry["M-4501"]]},
    }
    ids = {}
    for name, body in bodies.items():
        response = client.post("/problems", headers=expert_headers, json={**body, "validation_status": "validated"})
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]
    draft = client.post("/problems", headers=expert_headers, json={"description": ROBOT, "causes": causes("Bozza")})
    ids["draft"] = draft.json()["id"]
    return ids


def ask(client: TestClient, headers: dict[str, str], line_id: int, text_: str, expected: int = 200, **context: Any) -> dict[str, Any]:
    body = {"line_id": line_id, "messages": [{"role": "operator", "content": text_}], **context}
    response = client.post("/chat", headers=headers, json=body)
    assert response.status_code == expected, response.text
    return response.json()


def found(answer: dict[str, Any]) -> list[int]:
    return [hypothesis["problem_id"] for hypothesis in answer["hypotheses"]]


# --- What is proposed ------------------------------------------------------------------------------


def test_problem_comes_with_its_causes_and_solutions(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    answer = ask(client, operator_headers, registry["L01"], ROBOT)

    assert answer["status"] == "hypotheses"
    assert found(answer)[0] == problems["robot"]
    robot = answer["hypotheses"][0]
    assert [cause["position"] for cause in robot["causes"]] == [1, 2, 3]
    assert [cause["resolved_count"] for cause in robot["causes"]] == [0, 0, 0]
    assert [s["description"] for s in robot["causes"][0]["solutions"]] == ["Pezzo preso male: prima soluzione", "Pezzo preso male: seconda soluzione"]
    assert problems["draft"] not in found(answer)  # same words, but a draft is never proposed
    assert sum(h["probability"] for h in answer["hypotheses"]) + answer["unknown_probability"] == 100


def test_problem_of_another_line_is_not_proposed(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    assert problems["robot"] not in found(ask(client, operator_headers, registry["L02"], ROBOT))
    assert problems["belt"] in found(ask(client, operator_headers, registry["L02"], BELT))
    assert problems["belt"] not in found(ask(client, operator_headers, registry["L01"], BELT))


def test_component_flags_restrict_the_problem(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    line = registry["L01"]

    assert problems["robot"] in found(ask(client, operator_headers, line, ROBOT, component_id=registry["L01-R20"]))
    assert problems["robot"] not in found(ask(client, operator_headers, line, ROBOT, component_id=registry["L01-R10"]))
    assert problems["robot"] in found(ask(client, operator_headers, line, ROBOT))  # no component chosen: any


def test_model_flags_restrict_the_problem(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    screw = problems["screw"]

    assert screw in found(ask(client, operator_headers, registry["L01"], SCREW))  # no model chosen: any
    assert screw in found(ask(client, operator_headers, registry["L01"], SCREW, model_id=registry["Motore 4500"], variant_id=registry["M-4500"]))
    assert screw not in found(ask(client, operator_headers, registry["L02"], SCREW, model_id=registry["Motore 9000"]))


def test_variant_flags_restrict_the_problem(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    line, model = registry["L01"], registry["Motore 4500"]

    assert problems["press"] in found(ask(client, operator_headers, line, PRESS, model_id=model, variant_id=registry["M-4501"]))
    assert problems["press"] not in found(ask(client, operator_headers, line, PRESS, model_id=model, variant_id=registry["M-4500"]))
    assert problems["press"] in found(ask(client, operator_headers, line, PRESS, model_id=model))  # variant unknown


def test_excluded_problems_are_not_proposed_again(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    answer = ask(client, operator_headers, registry["L01"], ROBOT, excluded_problem_ids=[problems["robot"]])

    assert problems["robot"] not in found(answer)


def test_nothing_similar_gives_no_match(client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]) -> None:
    answer = ask(client, operator_headers, registry["L01"], "zzz qqq www")

    assert (answer["status"], answer["hypotheses"]) == ("no_match", [])


# --- Context checks --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "context", "expected"),
    [
        pytest.param("missing", {}, 404, id="unknown-line"),
        pytest.param("L03", {}, 400, id="inactive-line"),
        pytest.param("L02", {"component_id": "L01-R20"}, 400, id="component-of-another-line"),
        pytest.param("L01", {"model_id": "Motore 9000"}, 400, id="model-not-on-the-line"),
        pytest.param("L01", {"model_id": "Motore 9000", "variant_id": "M-4500"}, 400, id="variant-of-another-model"),
        pytest.param("L02", {"model_id": "Motore 4500", "variant_id": "M-4500"}, 400, id="variant-not-on-the-line"),
        pytest.param("L01", {"model_id": "Motore 4500", "variant_id": "M-4599"}, 400, id="inactive-variant"),
        pytest.param("L01", {"variant_id": "M-4500"}, 400, id="variant-without-model"),
        pytest.param("L01", {"component_id": "missing"}, 404, id="unknown-component"),
    ],
)
def test_context_that_does_not_fit_the_registry_is_refused(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], line: str, context: dict[str, str], expected: int
) -> None:
    ids = {**registry, "missing": 99999}

    ask(client, operator_headers, ids[line], ROBOT, expected=expected, **{key: ids[value] for key, value in context.items()})


# --- Log, outcome and order of the causes --------------------------------------------------------


def test_turns_are_logged_only_with_a_conversation_id(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int], db_connection: Connection
) -> None:
    conversation = str(uuid.uuid4())
    ask(client, operator_headers, registry["L01"], ROBOT)
    ask(client, operator_headers, registry["L01"], ROBOT, conversation_id=conversation, component_id=registry["L01-R20"])
    ask(client, operator_headers, registry["L01"], "si ferma dopo il cambio", conversation_id=conversation, component_id=registry["L01-R20"])

    sessions = db_connection.execute(text("SELECT conversation_id, line_id, component_id, last_status FROM chat_sessions")).all()
    # The second request carries only the new sentence, which matches nothing: the session
    # keeps the answer of its last turn.
    assert sessions == [(conversation, registry["L01"], registry["L01-R20"], "no_match")]
    turns = db_connection.execute(text("SELECT turn_index, operator_text FROM chat_turns ORDER BY turn_index")).all()
    assert turns == [(0, ROBOT), (1, "si ferma dopo il cambio")]


def test_resolved_cause_comes_first_from_the_next_search(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]
) -> None:
    conversation = str(uuid.uuid4())
    ask(client, operator_headers, registry["L01"], ROBOT, conversation_id=conversation)

    outcome = client.post(
        f"/chat/sessions/{conversation}/outcome",
        headers=operator_headers,
        json={"outcome": "resolved", "resolved_problem_id": problems["robot"], "resolved_cause_position": 3, "resolved_solution_position": 2},
    )

    assert outcome.status_code == 200, outcome.text
    assert (outcome.json()["resolved_cause_position"], outcome.json()["resolved_solution_position"]) == (3, 2)
    robot = ask(client, operator_headers, registry["L01"], ROBOT)["hypotheses"][0]
    assert [(cause["position"], cause["resolved_count"]) for cause in robot["causes"]] == [(3, 1), (1, 0), (2, 0)]


def test_counters_of_deleted_sessions_still_order_the_causes(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int], db_connection: Connection
) -> None:
    db_connection.execute(
        text(
            "INSERT INTO chat_usage_counters (stat_date, line_id, outcome, last_status, resolved_problem_id, "
            "resolved_cause_position, session_count) VALUES ('2026-11-30', :line, 'resolved', 'hypotheses', :problem, 2, 4)"
        ),
        {"line": registry["L01"], "problem": problems["robot"]},
    )

    robot = ask(client, operator_headers, registry["L01"], ROBOT)["hypotheses"][0]

    assert [(cause["position"], cause["resolved_count"]) for cause in robot["causes"]] == [(2, 4), (1, 0), (3, 0)]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param({"outcome": "resolved", "resolved_problem_id": 99999}, 404, id="unknown-problem"),
        pytest.param({"outcome": "resolved", "resolved_problem_id": "robot", "resolved_cause_position": 9}, 400, id="unknown-cause"),
        pytest.param(
            {"outcome": "resolved", "resolved_problem_id": "robot", "resolved_cause_position": 1, "resolved_solution_position": 9},
            400,
            id="unknown-solution",
        ),
        pytest.param({"outcome": "resolved", "resolved_cause_position": 1}, 400, id="cause-without-problem"),
        pytest.param({"outcome": "not_resolved", "resolved_problem_id": "robot"}, 400, id="problem-without-resolved"),
    ],
)
def test_outcome_must_fit_the_problem(
    client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int], body: dict[str, Any], expected: int
) -> None:
    conversation = str(uuid.uuid4())
    ask(client, operator_headers, registry["L01"], ROBOT, conversation_id=conversation)
    if body.get("resolved_problem_id") == "robot":
        body = {**body, "resolved_problem_id": problems["robot"]}

    assert client.post(f"/chat/sessions/{conversation}/outcome", headers=operator_headers, json=body).status_code == expected


def test_outcome_of_an_unknown_conversation_is_404(client: TestClient, operator_headers: dict[str, str]) -> None:
    response = client.post(f"/chat/sessions/{uuid.uuid4()}/outcome", headers=operator_headers, json={"outcome": "escalated"})

    assert response.status_code == 404


# --- Optional AI ---------------------------------------------------------------------------------


class NarrowTo(AIProvider):
    """Answers "narrow" to the given problems, or fails."""

    def __init__(self, ids: list[int] | None) -> None:
        self.ids = ids
        self.messages: list[dict[str, str]] = []

    def complete_json(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        self.messages = messages
        if self.ids is None:
            raise AIProviderError("model unavailable")
        return {"action": "narrow", "diagnostic_ids": self.ids}


def test_ai_can_only_narrow_the_retrieved_problems(
    client: TestClient, app: FastAPI, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = NarrowTo([problems["robot"]])
    monkeypatch.setattr(app.state, "ai_provider", provider)

    answer = ask(client, operator_headers, registry["L01"], ROBOT)

    assert (answer["mode"], found(answer)) == ("llm", [problems["robot"]])
    # The model sees the causes of the problem, to choose among the candidates.
    assert "Riferimenti persi" in provider.messages[1]["content"]


def test_failing_ai_falls_back_to_the_deterministic_answer(
    client: TestClient, app: FastAPI, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app.state, "ai_provider", NarrowTo(None))

    answer = ask(client, operator_headers, registry["L01"], ROBOT)

    assert (answer["mode"], answer["ai_fallback"]) == ("deterministic", True)
    assert found(answer)[0] == problems["robot"]


def test_chat_needs_a_login(client: TestClient, registry: dict[str, int]) -> None:
    response = client.post("/chat", json={"line_id": registry["L01"], "messages": [{"role": "operator", "content": ROBOT}]})

    assert response.status_code == 401
