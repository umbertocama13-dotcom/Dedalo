"""First-start setup and user management, on MySQL and SQLite.

The seeded test database already has two users, so "empty installation" tests delete
users and diagnostics inside the test transaction, which is rolled back afterwards.
"""

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.config import Settings
from app.repositories import diagnostics_repository
from app.schemas.users import SetupIn, UserIn
from app.services import setup_service, user_service
from app.services.csv_service import parse_diagnostics_csv

NEW_EXPERT = {"username": "mario.rossi", "password": "password-sicura", "load_sample_diagnostics": True}


@pytest.fixture
def empty_installation(db_connection: Connection) -> Connection:
    """The test database as a fresh desktop install: catalog only, no users, diagnostics or assets."""
    db_connection.execute(text("DELETE FROM diagnostics"))
    db_connection.execute(text("DELETE FROM users"))
    # A fresh install has no plant registry either: plant and line come from the setup.
    db_connection.execute(text("DELETE FROM legacy_components"))
    db_connection.execute(text("UPDATE assets SET parent_id = NULL"))
    db_connection.execute(text("DELETE FROM assets"))
    return db_connection


def sample_csv(settings: Settings) -> Path:
    return Path(settings.sample_diagnostics_csv)


def assert_http_error(call: Any, expected_status: int) -> None:
    with pytest.raises(HTTPException) as error:
        call()
    assert error.value.status_code == expected_status


# --- Sample data ------------------------------------------------------------------------


def test_sample_csv_matches_the_seed(db_connection: Connection, settings: Settings) -> None:
    parsed = parse_diagnostics_csv(sample_csv(settings).read_bytes())
    seeded = diagnostics_repository.list_diagnostics(db_connection)

    assert parsed.errors == []
    assert [
        (row.symptom_description, row.affected_component, row.probable_cause, row.recommended_solution, row.family_name, row.phase_number)
        for row in parsed.rows
    ] == [
        (row["symptom_description"], row["affected_component"], row["probable_cause"], row["recommended_solution"], row["family_name"], row["phase_number"])
        for row in seeded
    ]
    assert all(row.id is None for row in parsed.rows)


# --- Setup service ----------------------------------------------------------------------


def test_seeded_database_needs_no_setup_and_refuses_it(db_connection: Connection, settings: Settings) -> None:
    assert setup_service.needs_setup(db_connection) is False
    assert_http_error(lambda: setup_service.create_first_expert(db_connection, SetupIn(**NEW_EXPERT), sample_csv(settings)), 409)


def test_first_expert_with_sample_diagnostics(empty_installation: Connection, settings: Settings) -> None:
    assert setup_service.needs_setup(empty_installation) is True

    result = setup_service.create_first_expert(empty_installation, SetupIn(**NEW_EXPERT), sample_csv(settings))

    assert (result.user.username, result.user.role, result.sample_diagnostics_loaded) == ("mario.rossi", "expert", 36)
    assert setup_service.needs_setup(empty_installation) is False
    authors = {row["created_by"] for row in diagnostics_repository.list_diagnostics(empty_installation)}
    assert authors == {result.user.id}
    # The endpoint works only once.
    assert_http_error(
        lambda: setup_service.create_first_expert(empty_installation, SetupIn(**{**NEW_EXPERT, "username": "altro"}), sample_csv(settings)),
        409,
    )


def test_first_expert_without_sample_diagnostics(empty_installation: Connection) -> None:
    result = setup_service.create_first_expert(
        empty_installation, SetupIn(**{**NEW_EXPERT, "load_sample_diagnostics": False}), sample_csv=None
    )

    assert result.sample_diagnostics_loaded == 0
    assert diagnostics_repository.list_diagnostics(empty_installation) == []


def test_missing_sample_file_is_rejected_before_creating_the_user(empty_installation: Connection, tmp_path: Path) -> None:
    assert_http_error(
        lambda: setup_service.create_first_expert(empty_installation, SetupIn(**NEW_EXPERT), tmp_path / "missing.csv"), 400
    )
    assert setup_service.needs_setup(empty_installation) is True


# --- User service -----------------------------------------------------------------------


def test_lists_users_without_hashes(db_connection: Connection) -> None:
    users = user_service.list_users(db_connection)

    assert [(user.username, user.role, user.is_active) for user in users] == [
        ("expert_demo", "expert", True),
        ("operator_demo", "operator", True),
    ]


def test_created_user_can_log_in(db_connection: Connection, settings: Settings) -> None:
    from app.services.auth_service import authenticate_user
    from app.services.login_attempts import LoginAttemptTracker

    created = user_service.create_user(db_connection, UserIn(username="luca", password="turno-di-notte", role="operator"))

    assert created.role == "operator"
    assert authenticate_user(db_connection, "luca", "turno-di-notte", settings, LoginAttemptTracker(5))[0]


@pytest.mark.parametrize("username", ["operator_demo", "OPERATOR_DEMO"], ids=["same-case", "different-case"])
def test_duplicate_username_is_409(db_connection: Connection, username: str) -> None:
    assert_http_error(
        lambda: user_service.create_user(db_connection, UserIn(username=username, password="password-sicura", role="operator")),
        409,
    )


def test_password_over_bcrypt_limit_is_400(db_connection: Connection) -> None:
    # 30 characters but 90 bytes in UTF-8.
    assert_http_error(
        lambda: user_service.create_user(db_connection, UserIn(username="luca", password="€" * 30, role="operator")), 400
    )


# --- Routes -----------------------------------------------------------------------------


def test_setup_status_is_public(client: TestClient) -> None:
    # The test settings point SAMPLE_DIAGNOSTICS_CSV to database/sample_diagnostics.csv.
    assert client.get("/setup/status").json() == {"needs_setup": False, "sample_diagnostics_available": True}


def test_server_install_has_no_sample_data(app: FastAPI, client: TestClient) -> None:
    # Like the docker install: no sample CSV, so the setup screen must not offer it.
    original = app.state.settings
    app.state.settings = original.model_copy(update={"sample_diagnostics_csv": ""})
    try:
        assert client.get("/setup/status").json()["sample_diagnostics_available"] is False
    finally:
        app.state.settings = original


def test_setup_then_login_through_the_api(client: TestClient, empty_installation: Connection) -> None:
    assert client.get("/setup/status").json()["needs_setup"] is True

    created = client.post("/setup", json=NEW_EXPERT)
    assert (created.status_code, created.json()["sample_diagnostics_loaded"]) == (201, 36)

    token = client.post("/auth/login", data={"username": "mario.rossi", "password": "password-sicura"}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"] == "expert"
    assert client.post("/setup", json=NEW_EXPERT).status_code == 409


def test_setup_on_an_installed_app_is_409(client: TestClient) -> None:
    assert client.post("/setup", json=NEW_EXPERT).status_code == 409


def test_expert_manages_users(client: TestClient, expert_headers: dict[str, str]) -> None:
    created = client.post("/users", json={"username": "luca", "password": "turno-di-notte", "role": "operator"}, headers=expert_headers)

    assert (created.status_code, created.json()["role"]) == (201, "operator")
    assert "password_hash" not in created.json()
    assert "luca" in [user["username"] for user in client.get("/users", headers=expert_headers).json()]


@pytest.mark.parametrize(
    ("method", "payload"),
    [("GET", None), ("POST", {"username": "luca", "password": "turno-di-notte", "role": "expert"})],
    ids=["list", "create"],
)
def test_only_experts_manage_users(
    client: TestClient, operator_headers: dict[str, str], db_connection: Connection, method: str, payload: dict[str, Any] | None
) -> None:
    before = db_connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one()

    assert client.request(method, "/users", json=payload, headers=operator_headers).status_code == 403
    assert client.request(method, "/users", json=payload).status_code == 401
    assert db_connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == before


@pytest.mark.parametrize(
    "payload",
    [
        {"username": "lu", "password": "turno-di-notte", "role": "operator"},
        {"username": "luca rossi", "password": "turno-di-notte", "role": "operator"},
        {"username": "luca", "password": "corta", "role": "operator"},
        {"username": "luca", "password": "turno-di-notte", "role": "admin"},
    ],
    ids=["username-too-short", "username-with-space", "password-too-short", "unknown-role"],
)
def test_invalid_user_bodies_are_400(client: TestClient, expert_headers: dict[str, str], payload: dict[str, Any]) -> None:
    assert client.post("/users", json=payload, headers=expert_headers).status_code == 400


# --- 3.0 sample data and plant ----------------------------------------------------------


def test_setup_loads_the_sample_registry_and_problems_ready_for_the_chat(empty_installation: Connection, settings: Settings) -> None:
    data = SetupIn(**{**NEW_EXPERT, "plant_code": "STAB1", "plant_name": "Stabilimento di prova"})

    result = setup_service.create_first_expert(
        empty_installation,
        data,
        sample_csv(settings),
        sample_registry=Path(settings.sample_registry_csv),
        sample_problems=Path(settings.sample_problems_csv),
    )

    assert result.sample_problems_loaded == 20
    counts = {
        table: empty_installation.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        for table in ("production_lines", "stations", "components", "product_models", "model_variants")
    }
    assert counts == {"production_lines": 3, "stations": 11, "components": 13, "product_models": 3, "model_variants": 5}
    statuses = empty_installation.execute(text("SELECT DISTINCT validation_status FROM problems")).scalars().all()
    assert statuses == ["validated"]  # usable in the chat at once
    assert empty_installation.execute(text("SELECT code, name FROM plant")).all() == [("STAB1", "Stabilimento di prova")]
    # The example of the requirements: three causes, the robot R10 flagged on L01 and on L02.
    robot = empty_installation.execute(
        text("SELECT id FROM problems WHERE description = 'Il robot non posiziona il pezzo correttamente'")
    ).scalar_one()
    flagged = empty_installation.execute(
        text(
            "SELECT l.code, c.code FROM problem_components pc JOIN components c ON c.id = pc.component_id "
            "JOIN production_lines l ON l.id = c.line_id WHERE pc.problem_id = :id ORDER BY l.code"
        ),
        {"id": robot},
    ).all()
    assert flagged == [("L01", "R10"), ("L02", "R10")]


def test_setup_with_the_plant_only_configures_the_new_registry(empty_installation: Connection) -> None:
    data = SetupIn(**{**NEW_EXPERT, "load_sample_diagnostics": False, "plant_code": "STAB1", "plant_name": "Stabilimento"})

    result = setup_service.create_first_expert(empty_installation, data, sample_csv=None)

    assert empty_installation.execute(text("SELECT code FROM plant")).scalar_one() == "STAB1"
    assert (result.sample_problems_loaded, result.installation.configured) == (0, False)


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"plant_code": "STAB1"}, id="plant-without-name"),
        pytest.param({"line_code": "L1", "line_name": "Linea 1"}, id="line-without-plant"),
        pytest.param({"plant_code": "S", "plant_name": "S", "line_code": "L1"}, id="line-without-name"),
    ],
)
def test_incomplete_plant_or_line_is_refused(client: TestClient, fields: dict[str, str]) -> None:
    assert client.post("/setup", json={**NEW_EXPERT, **fields}).status_code == 400
