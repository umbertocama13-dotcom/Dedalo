"""Role-based access control: a role change takes effect at the next request, with the same token.

The role is read from the database at every request, never trusted from the token. The rule
"operators consult, experts write" is checked endpoint by endpoint in test_problems.py,
test_registry.py, test_csv_imports.py and test_chat_log.py.
"""

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

PROBLEM = {
    "description": "L'avvitatore non raggiunge la coppia",
    "causes": [{"description": "Inserto usurato", "solutions": [{"description": "Sostituire l'inserto"}]}],
}


def test_promoted_operator_can_write_with_the_same_token(
    client: TestClient, operator_headers: dict[str, str], db_connection: Connection
) -> None:
    assert client.post("/problems", json=PROBLEM, headers=operator_headers).status_code == 403

    db_connection.execute(text("UPDATE users SET role = 'expert' WHERE id = 2"))

    assert client.post("/problems", json=PROBLEM, headers=operator_headers).status_code == 201


def test_demoted_expert_loses_write_access_with_the_same_token(
    client: TestClient, expert_headers: dict[str, str], db_connection: Connection
) -> None:
    db_connection.execute(text("UPDATE users SET role = 'operator' WHERE id = 1"))

    assert client.post("/problems", json=PROBLEM, headers=expert_headers).status_code == 403
