"""Log of the searches and report of the 3.0 chat, through the API (expert views).

Reuses the registry, problems and helpers of tests/test_chat.py. Runs on MySQL and SQLite
inside a rolled-back transaction.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

# Fixtures are found by pytest in the module namespace, so importing them makes them available.
from tests.test_chat import BELT, ROBOT, ask, causes, problems, registry  # noqa: F401


def search(client: TestClient, headers: dict[str, str], line_id: int, words: str, **context: Any) -> str:
    """Runs a logged search and returns its conversation id."""
    conversation = str(uuid.uuid4())
    ask(client, headers, line_id, words, conversation_id=conversation, **context)
    return conversation


def resolve(client: TestClient, headers: dict[str, str], conversation: str, problem_id: int, cause: int, solution: int) -> None:
    body = {"outcome": "resolved", "resolved_problem_id": problem_id, "resolved_cause_position": cause, "resolved_solution_position": solution}
    assert client.post(f"/chat/sessions/{conversation}/outcome", headers=headers, json=body).status_code == 200


@pytest.fixture
def log(client: TestClient, operator_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int]) -> dict[str, str]:  # noqa: F811
    """Three searches: robot on L01 resolved by cause 3 / solution 2, belt on L02 still open,
    and one on L01 that found nothing."""
    robot = search(client, operator_headers, registry["L01"], ROBOT, component_id=registry["L01-R20"])
    resolve(client, operator_headers, robot, problems["robot"], 3, 2)
    belt = search(client, operator_headers, registry["L02"], BELT)
    nothing = search(client, operator_headers, registry["L01"], "zzz qqq www")
    return {"robot": robot, "belt": belt, "nothing": nothing}


# --- Log of the searches -------------------------------------------------------------------------


def test_expert_lists_the_searches_with_codes_and_turns(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], log: dict[str, str]  # noqa: F811
) -> None:
    sessions = client.get("/chat/sessions", headers=expert_headers).json()

    assert [session["conversation_id"] for session in sessions] == [log["nothing"], log["belt"], log["robot"]]  # newest first
    robot = sessions[2]
    assert (robot["line_code"], robot["component_code"], robot["outcome"]) == ("L01", "R20", "resolved")
    assert (robot["resolved_cause_position"], robot["resolved_solution_position"]) == (3, 2)
    assert robot["turns"][0]["operator_text"] == ROBOT


def test_search_filters(client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], log: dict[str, str]) -> None:  # noqa: F811
    def ids(**params: Any) -> list[str]:
        return [s["conversation_id"] for s in client.get("/chat/sessions", headers=expert_headers, params=params).json()]

    assert ids(line_id=registry["L02"]) == [log["belt"]]
    assert ids(component_id=registry["L01-R20"]) == [log["robot"]]
    assert ids(unanswered_only=True) == [log["nothing"]]
    assert ids(date_from="2100-01-01") == []


def test_one_search_and_404(client: TestClient, expert_headers: dict[str, str], log: dict[str, str]) -> None:
    assert client.get(f"/chat/sessions/{log['belt']}", headers=expert_headers).json()["line_code"] == "L02"
    assert client.get(f"/chat/sessions/{uuid.uuid4()}", headers=expert_headers).status_code == 404


def test_export_has_one_line_per_turn(
    client: TestClient, expert_headers: dict[str, str], problems: dict[str, int], log: dict[str, str]  # noqa: F811
) -> None:
    response = client.get("/chat/sessions/export", headers=expert_headers)

    content = response.content.decode("utf-8-sig")
    lines = content.strip().split("\r\n")
    assert response.headers["content-disposition"] == 'attachment; filename="dedalo_ricerche.csv"'
    assert lines[0].startswith('"conversation_id";"started_at";"username";"line_code"')
    assert len(lines) == 4
    assert f'"{problems["robot"]}:' in content  # hypotheses as "problem id:probability%"


def test_deleting_a_search_keeps_its_counts(
    client: TestClient,
    expert_headers: dict[str, str],
    operator_headers: dict[str, str],
    registry: dict[str, int],  # noqa: F811
    problems: dict[str, int],  # noqa: F811
    log: dict[str, str],
    db_connection: Connection,
) -> None:
    before = client.get("/chat/reports/usage", headers=expert_headers).json()

    assert client.delete(f"/chat/sessions/{log['robot']}", headers=expert_headers).status_code == 200

    assert client.get(f"/chat/sessions/{log['robot']}", headers=expert_headers).status_code == 404
    counter = db_connection.execute(
        text("SELECT resolved_problem_id, resolved_cause_position, resolved_solution_position, session_count FROM chat_usage_counters")
    ).all()
    assert counter == [(problems["robot"], 3, 2, 1)]
    assert client.get("/chat/reports/usage", headers=expert_headers).json() == before
    # The cause that solved it still comes first.
    robot = ask(client, operator_headers, registry["L01"], ROBOT)["hypotheses"][0]
    assert robot["causes"][0]["position"] == 3
    assert client.delete(f"/chat/sessions/{log['robot']}", headers=expert_headers).status_code == 404


# --- Report --------------------------------------------------------------------------------------


def test_usage_report(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], problems: dict[str, int], log: dict[str, str]  # noqa: F811
) -> None:
    report = client.get("/chat/reports/usage", headers=expert_headers).json()

    assert report["consultations"] == 3
    shares = {share["outcome"]: (share["sessions"], share["percentage"]) for share in report["outcomes"]}
    assert shares == {"resolved": (1, 33.3), "not_resolved": (0, 0.0), "escalated": (0, 0.0), "open": (2, 66.7)}
    assert (report["no_match"], report["no_match_percentage"]) == (1, 33.3)
    assert [(line["line_code"], line["sessions"], line["resolved"], line["no_match"]) for line in report["by_line"]] == [
        ("L01", 2, 1, 1),
        ("L02", 1, 0, 0),
    ]
    used = report["most_used"][0]
    assert (used["problem_id"], used["times_resolved"]) == (problems["robot"], 1)
    assert (used["causes"][0]["position"], used["causes"][0]["description"]) == (3, "Riferimenti persi")
    assert used["causes"][0]["solutions"] == [{"position": 2, "description": "Riferimenti persi: seconda soluzione", "times_resolved": 1}]
    never = {problem["id"] for problem in report["never_used"]}
    assert problems["robot"] not in never and problems["belt"] in never
    assert problems["draft"] not in never  # only validated problems

    only_l02 = client.get("/chat/reports/usage", headers=expert_headers, params={"line_id": registry["L02"]}).json()
    assert (only_l02["consultations"], only_l02["most_used"]) == (1, [])


def test_unanswered_report(client: TestClient, expert_headers: dict[str, str], log: dict[str, str]) -> None:
    sessions = client.get("/chat/reports/unanswered", headers=expert_headers).json()

    assert [session["conversation_id"] for session in sessions] == [log["nothing"]]


# --- Create a problem from a search --------------------------------------------------------------


def test_problem_written_from_a_search_deletes_the_search(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], log: dict[str, str], db_connection: Connection  # noqa: F811
) -> None:
    body = {"description": "La cella non risponde ai comandi", "causes": causes("Cavo di rete staccato"), "line_ids": [registry["L01"]]}

    response = client.post("/problems", headers=expert_headers, params={"source_conversation_id": log["nothing"]}, json=body)

    assert response.status_code == 201
    assert client.get(f"/chat/sessions/{log['nothing']}", headers=expert_headers).status_code == 404
    assert db_connection.execute(text("SELECT SUM(session_count) FROM chat_usage_counters")).scalar_one() == 1


def test_problem_from_an_unknown_search_writes_nothing(
    client: TestClient, expert_headers: dict[str, str], registry: dict[str, int], db_connection: Connection  # noqa: F811
) -> None:
    before = db_connection.execute(text("SELECT COUNT(*) FROM problems")).scalar_one()
    body = {"description": "Problema", "causes": causes("Causa")}

    response = client.post("/problems", headers=expert_headers, params={"source_conversation_id": str(uuid.uuid4())}, json=body)

    assert response.status_code == 404
    assert db_connection.execute(text("SELECT COUNT(*) FROM problems")).scalar_one() == before


# --- Permissions ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/chat/sessions"),
        ("GET", "/chat/sessions/export"),
        ("GET", f"/chat/sessions/{uuid.uuid4()}"),
        ("DELETE", f"/chat/sessions/{uuid.uuid4()}"),
        ("GET", "/chat/reports/unanswered"),
        ("GET", "/chat/reports/usage"),
    ],
)
def test_log_and_report_are_expert_only(client: TestClient, operator_headers: dict[str, str], method: str, path: str) -> None:
    assert client.request(method, path, headers=operator_headers).status_code == 403
    assert client.request(method, path).status_code == 401
