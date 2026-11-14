"""Users, login warning and catalog management (point 1.6 of update.md), on MySQL and SQLite.

Seed: expert_demo (id 1, expert123), operator_demo (id 2, operator123); families 1-3 with
phases; diagnostics refer to families 1-3. Every test runs in a rolled-back transaction.
"""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services.login_attempts import LoginAttemptTracker

# --- Deactivation -------------------------------------------------------------------------


def login(client: TestClient, username: str, password: str) -> Any:
    return client.post("/auth/login", data={"username": username, "password": password})


def test_deactivated_user_loses_access_at_the_next_request(
    client: TestClient, expert_headers: dict[str, str], operator_headers: dict[str, str]
) -> None:
    assert client.get("/auth/me", headers=operator_headers).status_code == 200

    response = client.put("/users/2/active", json={"is_active": False}, headers=expert_headers)

    assert (response.status_code, response.json()["is_active"]) == (200, False)
    # Same token, still valid by date: refused because the account is inactive in the database.
    assert client.get("/auth/me", headers=operator_headers).status_code == 401


def test_deactivated_user_gets_the_same_login_error_as_a_wrong_password(
    client: TestClient, expert_headers: dict[str, str]
) -> None:
    client.put("/users/2/active", json={"is_active": False}, headers=expert_headers)

    inactive = login(client, "operator_demo", "operator123")
    wrong = login(client, "expert_demo", "sbagliata")

    assert (inactive.status_code, inactive.json()) == (wrong.status_code, wrong.json())


def test_reactivated_user_can_log_in_again(client: TestClient, expert_headers: dict[str, str]) -> None:
    client.put("/users/2/active", json={"is_active": False}, headers=expert_headers)
    client.put("/users/2/active", json={"is_active": True}, headers=expert_headers)

    assert login(client, "operator_demo", "operator123").status_code == 200


def test_no_self_deactivation_and_no_deactivation_of_the_last_expert(
    client: TestClient, expert_headers: dict[str, str]
) -> None:
    assert client.put("/users/1/active", json={"is_active": False}, headers=expert_headers).status_code == 409
    second = client.post("/users", json={"username": "esperto2", "password": "password-sicura", "role": "expert"}, headers=expert_headers).json()
    # With two experts, the other one can be deactivated.
    assert client.put(f"/users/{second['id']}/active", json={"is_active": False}, headers=expert_headers).status_code == 200


def test_only_experts_manage_users(client: TestClient, operator_headers: dict[str, str]) -> None:
    assert client.put("/users/1/active", json={"is_active": False}, headers=operator_headers).status_code == 403
    assert client.put("/users/1/password", json={"password": "nuova-password"}, headers=operator_headers).status_code == 403


def test_unknown_user_is_404(client: TestClient, expert_headers: dict[str, str]) -> None:
    assert client.put("/users/999/active", json={"is_active": False}, headers=expert_headers).status_code == 404
    assert client.put("/users/999/password", json={"password": "nuova-password"}, headers=expert_headers).status_code == 404


# --- Passwords ----------------------------------------------------------------------------


def test_expert_resets_a_password(client: TestClient, expert_headers: dict[str, str]) -> None:
    assert client.put("/users/2/password", json={"password": "turno-di-notte"}, headers=expert_headers).status_code == 200

    assert login(client, "operator_demo", "operator123").status_code == 400
    assert login(client, "operator_demo", "turno-di-notte").status_code == 200


def test_user_changes_own_password_only_with_the_current_one(client: TestClient, operator_headers: dict[str, str]) -> None:
    wrong = client.post("/auth/password", json={"current_password": "sbagliata", "new_password": "nuova-password"}, headers=operator_headers)
    right = client.post("/auth/password", json={"current_password": "operator123", "new_password": "nuova-password"}, headers=operator_headers)

    assert (wrong.status_code, right.status_code) == (400, 200)
    assert login(client, "operator_demo", "nuova-password").status_code == 200


def test_password_over_72_bytes_is_400_not_500(client: TestClient, expert_headers: dict[str, str], operator_headers: dict[str, str]) -> None:
    # 40 "è" = 80 bytes in UTF-8, within the 128-character schema limit.
    too_long = "è" * 40
    assert client.put("/users/2/password", json={"password": too_long}, headers=expert_headers).status_code == 400
    response = client.post("/auth/password", json={"current_password": "operator123", "new_password": too_long}, headers=operator_headers)
    assert response.status_code == 400


# --- Failed login warning -----------------------------------------------------------------


@pytest.fixture
def fresh_attempts(app: FastAPI) -> LoginAttemptTracker:
    """A new counter for each test: the app object is shared by the whole session."""
    app.state.login_attempts = LoginAttemptTracker(warn_threshold=5)
    return app.state.login_attempts


@pytest.mark.parametrize("username", ["operator_demo", "nessuno"], ids=["existing", "unknown"])
def test_warning_header_from_the_fifth_failure_for_any_username(
    client: TestClient, fresh_attempts: LoginAttemptTracker, username: str
) -> None:
    responses = [login(client, username, "sbagliata") for _ in range(5)]

    assert [r.status_code for r in responses] == [400] * 5
    assert [r.headers.get("X-Failed-Login-Attempts") for r in responses] == [None, None, None, None, "5"]


def test_successful_login_shows_the_warning_once(client: TestClient, fresh_attempts: LoginAttemptTracker) -> None:
    for _ in range(6):
        login(client, "OPERATOR_DEMO", "sbagliata")  # case does not matter

    first = login(client, "operator_demo", "operator123").json()
    second = login(client, "operator_demo", "operator123").json()

    assert (first["failed_attempts_warning"], second["failed_attempts_warning"]) == (6, None)


def test_below_the_threshold_nothing_is_shown(client: TestClient, fresh_attempts: LoginAttemptTracker) -> None:
    for _ in range(4):
        login(client, "operator_demo", "sbagliata")

    assert login(client, "operator_demo", "operator123").json()["failed_attempts_warning"] is None


def test_tracker_forgets_the_oldest_username_beyond_its_limit() -> None:
    tracker = LoginAttemptTracker(warn_threshold=1, max_usernames=2)
    for name in ("a", "b", "c"):
        tracker.record_failure(name)

    assert tracker.record_success("a") is None
    assert tracker.record_success("c") == 1


# --- Families and phases ------------------------------------------------------------------


def test_expert_creates_renames_and_deletes_an_unused_family(client: TestClient, expert_headers: dict[str, str]) -> None:
    created = client.post("/families", json={"family_name": "Pressa piegatrice"}, headers=expert_headers)
    family_id = created.json()["id"]
    renamed = client.put(f"/families/{family_id}", json={"family_name": "Pressa piegatrice CNC", "description": "x"}, headers=expert_headers)
    phase = client.post(f"/families/{family_id}/phases", json={"phase_number": 1, "phase_name": "Carico lamiera"}, headers=expert_headers)

    assert (created.status_code, renamed.json()["family_name"], phase.status_code) == (201, "Pressa piegatrice CNC", 201)
    # A family with a phase is in use; after deleting the phase it can go.
    assert client.delete(f"/families/{family_id}", headers=expert_headers).status_code == 409
    assert client.delete(f"/families/{family_id}/phases/{phase.json()['id']}", headers=expert_headers).status_code == 200
    assert client.delete(f"/families/{family_id}", headers=expert_headers).status_code == 200


def test_family_or_phase_in_use_cannot_be_deleted(client: TestClient, expert_headers: dict[str, str]) -> None:
    family = client.delete("/families/3", headers=expert_headers)
    phase = client.delete("/families/3/phases/9", headers=expert_headers)  # diagnostic 30 uses phase 9

    assert (family.status_code, phase.status_code) == (409, 409)
    assert "in use" in family.json()["detail"]


def test_duplicates_are_409(client: TestClient, expert_headers: dict[str, str]) -> None:
    assert client.post("/families", json={"family_name": "CONFEZIONATRICE FLOW-PACK"}, headers=expert_headers).status_code == 409
    assert client.post("/families/1/phases", json={"phase_number": 1, "phase_name": "Doppione"}, headers=expert_headers).status_code == 409


def test_phase_of_another_family_is_404(client: TestClient, expert_headers: dict[str, str]) -> None:
    # Phase 9 belongs to family 3, not to family 1.
    response = client.put("/families/1/phases/9", json={"phase_number": 7, "phase_name": "x"}, headers=expert_headers)
    assert response.status_code == 404


def test_operators_cannot_change_the_catalog(client: TestClient, operator_headers: dict[str, str]) -> None:
    assert client.post("/families", json={"family_name": "Nuova"}, headers=operator_headers).status_code == 403
    assert client.delete("/families/1/phases/1", headers=operator_headers).status_code == 403
