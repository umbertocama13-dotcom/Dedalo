"""Plant registry (point 1.2 of update.md), on MySQL and SQLite.

Seed facts (database/seed.sql): plant 1 STAB-01 > line 2 L1 > stations 3 ST10, 4 ST20;
machines 5 ROB-10 and 6 AVV-10 under ST10, 7 ROB-20 and 8 NAS-20 under ST20; components
1 PINZA-10 (machine 5), 2 TRAINAFILO-20 (machine 7), 3 SENS-PAL-20 (machine 8),
4 SENS-IND (generic). No seeded diagnostic is linked to a component.

Every test runs inside a rolled-back transaction (db_connection / client fixtures).
"""

import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Connection, create_engine, text

from app.config import Settings
from app.db_migrations import upgrade_database
from app.main import create_app
from app.repositories import assets_repository, diagnostics_repository
from app.schemas.assets import AssetIn, AssetUpdate, ComponentIn, ComponentUpdate, InstallationIn
from app.schemas.users import SetupIn
from app.services import asset_service, component_service, installation_service, setup_service
from tests.fake_embedder import FakeEmbedder

LINE, ST10, ST20 = 2, 3, 4
ROB10, AVV10, ROB20 = 5, 6, 7
PINZA10, SENS_IND = 1, 4


def assert_http_error(call: Any, expected_status: int) -> HTTPException:
    with pytest.raises(HTTPException) as error:
        call()
    assert error.value.status_code == expected_status
    return error.value


def link(connection: Connection, diagnostic_id: int, component_id: int | None) -> None:
    connection.execute(
        text("UPDATE diagnostics SET component_id = :component_id WHERE id = :id"),
        {"component_id": component_id, "id": diagnostic_id},
    )


def candidate_ids(connection: Connection, **context: Any) -> set[int]:
    return {row["diagnostic_id"] for row in diagnostics_repository.list_candidates(connection, **context)}


@pytest.fixture
def no_installation(db_connection: Connection) -> Connection:
    """The test database without any plant registry, as an install created before 1.2."""
    db_connection.execute(text("DELETE FROM legacy_components"))
    db_connection.execute(text("UPDATE assets SET parent_id = NULL"))
    db_connection.execute(text("DELETE FROM assets"))
    return db_connection


# --- Installation (plant and line) ------------------------------------------------------

INSTALLATION = InstallationIn(plant_code="STAB-02", plant_name="Stabilimento 2", line_code="L9", line_name="Linea 9")


def test_seeded_installation_is_configured(db_connection: Connection) -> None:
    installation = installation_service.get_installation(db_connection)

    assert installation.configured is True
    assert (installation.plant.code, installation.line.code, installation.line.parent_id) == ("STAB-01", "L1", 1)


def test_installation_is_set_once(no_installation: Connection) -> None:
    assert installation_service.get_installation(no_installation).configured is False

    installation = installation_service.set_installation(no_installation, INSTALLATION)

    assert (installation.plant.asset_type, installation.line.asset_type) == ("plant", "line")
    assert installation.line.parent_id == installation.plant.id
    assert_http_error(lambda: installation_service.set_installation(no_installation, INSTALLATION), 409)


def test_installation_needs_two_free_codes(no_installation: Connection) -> None:
    same = INSTALLATION.model_copy(update={"line_code": "stab-02"})
    assert_http_error(lambda: installation_service.set_installation(no_installation, same), 400)


def test_line_cannot_be_changed_or_deactivated_from_the_api(db_connection: Connection) -> None:
    change = AssetUpdate(parent_id=1, code="L1", name="Altra linea", is_active=False)

    assert_http_error(lambda: asset_service.update_asset(db_connection, LINE, change), 409)
    assert_http_error(lambda: asset_service.update_asset(db_connection, 1, change), 409)
    assert assets_repository.get_asset(db_connection, LINE)["name"] == "Linea 1"


def test_setup_creates_plant_and_line_when_given(no_installation: Connection) -> None:
    no_installation.execute(text("DELETE FROM diagnostics"))
    no_installation.execute(text("DELETE FROM users"))
    data = SetupIn(
        username="mario.rossi",
        password="password-sicura",
        load_sample_diagnostics=False,
        **INSTALLATION.model_dump(),
    )

    result = setup_service.create_first_expert(no_installation, data, sample_csv=None)

    assert result.installation.configured is True
    assert result.installation.line.code == "L9"


def test_setup_without_plant_and_line_leaves_the_installation_unconfigured(no_installation: Connection) -> None:
    no_installation.execute(text("DELETE FROM diagnostics"))
    no_installation.execute(text("DELETE FROM users"))
    data = SetupIn(username="mario.rossi", password="password-sicura", load_sample_diagnostics=False)

    result = setup_service.create_first_expert(no_installation, data, sample_csv=None)

    assert result.installation.configured is False


def test_setup_refuses_a_partial_plant_and_line() -> None:
    with pytest.raises(ValueError, match="together"):
        SetupIn(username="mario.rossi", password="password-sicura", line_code="L1", line_name="Linea 1")


# --- Correction from .env (PLANT_*/LINE_*) ----------------------------------------------


def settings_with(settings: Settings, **values: str) -> Settings:
    return settings.model_copy(update={"plant_code": "", "plant_name": "", "line_code": "", "line_name": "", **values})


def test_empty_variables_change_nothing(db_connection: Connection, settings: Settings) -> None:
    assert installation_service.sync_from_settings(db_connection, settings_with(settings)) == []


def test_variables_update_plant_and_line_keeping_their_ids(
    db_connection: Connection, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    corrected = settings_with(settings, line_code="L1-BIS", line_name="Linea 1 bis", plant_name="Stabilimento Nord")

    with caplog.at_level(logging.INFO, logger="app.services.installation_service"):
        changes = installation_service.sync_from_settings(db_connection, corrected)

    assert len(changes) == 2
    assert "L1-BIS" in caplog.text
    line = assets_repository.get_asset(db_connection, LINE)
    plant = assets_repository.get_asset(db_connection, 1)
    assert (line["code"], line["name"], line["parent_id"]) == ("L1-BIS", "Linea 1 bis", 1)
    assert (plant["code"], plant["name"]) == ("STAB-01", "Stabilimento Nord")
    # Second start with the same values: nothing left to change.
    assert installation_service.sync_from_settings(db_connection, corrected) == []


def test_variable_with_a_code_of_another_asset_is_not_applied(db_connection: Connection, settings: Settings) -> None:
    assert installation_service.sync_from_settings(db_connection, settings_with(settings, line_code="ST10")) == []
    assert assets_repository.get_asset(db_connection, LINE)["code"] == "L1"


def test_variables_never_create_the_line(no_installation: Connection, settings: Settings) -> None:
    assert installation_service.sync_from_settings(no_installation, settings_with(settings, line_code="L1")) == []
    assert installation_service.get_installation(no_installation).configured is False


def test_startup_applies_the_corrections(tmp_path: Path, settings: Settings) -> None:
    # The wiring in create_app's lifespan, on a throwaway SQLite file (the logic itself is
    # tested on both backends above).
    database = tmp_path / "startup.db"
    sqlite_settings = settings.model_copy(update={"db_backend": "sqlite", "sqlite_path": str(database)})
    engine = create_engine(f"sqlite:///{database}")
    upgrade_database(engine)
    with engine.begin() as connection:
        installation_service.set_installation(connection, INSTALLATION)
    engine.dispose()

    app = create_app(settings_with(sqlite_settings, line_name="Linea corretta"), embedder=FakeEmbedder())
    with TestClient(app):
        pass

    engine = create_engine(f"sqlite:///{database}")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT name FROM assets WHERE asset_type = 'line'")).scalar_one() == "Linea corretta"
    engine.dispose()


# --- Stations and machines --------------------------------------------------------------


def test_station_goes_under_the_line_and_machine_under_a_station(db_connection: Connection) -> None:
    station = asset_service.create_asset(db_connection, AssetIn(parent_id=LINE, asset_type="station", code="ST30", name="Stazione 30"))
    machine = asset_service.create_asset(
        db_connection, AssetIn(parent_id=station.id, asset_type="machine", code="PRS-30", name="Pressa ST30")
    )

    assert (station.asset_type, station.parent_id, station.is_active) == ("station", LINE, True)
    assert (machine.asset_type, machine.parent_id) == ("machine", station.id)


@pytest.mark.parametrize(
    ("asset_type", "parent_id", "expected"),
    [
        ("machine", LINE, 400),  # a machine needs a station
        ("station", ROB10, 400),  # a station needs the line
        ("station", 1, 400),  # not directly under the plant
        ("machine", 999, 404),
    ],
)
def test_wrong_parent_is_refused(db_connection: Connection, asset_type: str, parent_id: int, expected: int) -> None:
    data = AssetIn(parent_id=parent_id, asset_type=asset_type, code="NEW-1", name="Nuovo")
    assert_http_error(lambda: asset_service.create_asset(db_connection, data), expected)


def test_asset_cannot_be_its_own_parent_or_under_a_descendant(db_connection: Connection) -> None:
    # The type rule makes any cycle impossible: a station's parent must be the line.
    assert_http_error(lambda: asset_service.update_asset(db_connection, ST10, AssetUpdate(parent_id=ST10, code="ST10", name="x")), 400)
    assert_http_error(lambda: asset_service.update_asset(db_connection, ST10, AssetUpdate(parent_id=ROB10, code="ST10", name="x")), 400)


def test_codes_are_unique_ignoring_case_and_never_reused(db_connection: Connection) -> None:
    duplicate = AssetIn(parent_id=LINE, asset_type="station", code="st10", name="Copia")
    assert_http_error(lambda: asset_service.create_asset(db_connection, duplicate), 409)

    asset_service.update_asset(db_connection, ST20, AssetUpdate(parent_id=LINE, code="ST20", name="Stazione 20", is_active=False))
    reuse = AssetIn(parent_id=LINE, asset_type="station", code="ST20", name="Nuova stazione 20")
    assert_http_error(lambda: asset_service.create_asset(db_connection, reuse), 409)


def test_no_new_machine_under_a_deactivated_station(db_connection: Connection) -> None:
    asset_service.update_asset(db_connection, ST20, AssetUpdate(parent_id=LINE, code="ST20", name="Stazione 20", is_active=False))
    data = AssetIn(parent_id=ST20, asset_type="machine", code="NEW-2", name="Nuova")
    assert_http_error(lambda: asset_service.create_asset(db_connection, data), 400)


def test_machine_can_move_to_another_station(db_connection: Connection) -> None:
    moved = asset_service.update_asset(db_connection, AVV10, AssetUpdate(parent_id=ST20, code="AVV-10", name="Avvitatore"))
    assert moved.parent_id == ST20


# --- Components -------------------------------------------------------------------------


def test_component_belongs_to_a_machine_or_is_generic(db_connection: Connection) -> None:
    of_machine = component_service.create_component(db_connection, ComponentIn(asset_id=ROB20, code="TORCIA-20", name="Torcia"))
    generic = component_service.create_component(db_connection, ComponentIn(code="VALV-GEN", name="Elettrovalvola"))

    assert (of_machine.asset_id, of_machine.asset_code) == (ROB20, "ROB-20")
    assert (generic.asset_id, generic.asset_code) == (None, None)


def test_component_of_something_that_is_not_a_machine_is_refused(db_connection: Connection) -> None:
    assert_http_error(lambda: component_service.create_component(db_connection, ComponentIn(asset_id=ST10, code="X1", name="x")), 400)
    assert_http_error(lambda: component_service.create_component(db_connection, ComponentIn(asset_id=999, code="X1", name="x")), 404)


def test_component_codes_are_never_reused(db_connection: Connection) -> None:
    component_service.update_component(
        db_connection, SENS_IND, ComponentUpdate(code="SENS-IND", name="Sensore", is_active=False)
    )
    assert_http_error(lambda: component_service.create_component(db_connection, ComponentIn(code="sens-ind", name="x")), 409)


# --- Machine filter of the chat ---------------------------------------------------------

# Seeded diagnostics of family 3 used below: 26, 27, 28 (same welding-cell symptom).


def test_filter_keeps_linked_to_the_machine_and_unlinked_rows(db_connection: Connection) -> None:
    link(db_connection, 26, PINZA10)  # machine ROB-10
    link(db_connection, 27, 2)  # TRAINAFILO-20, machine ROB-20
    link(db_connection, 28, SENS_IND)  # generic component

    on_rob10 = candidate_ids(db_connection, family_id=3, cycle_phase_id=None, machine_asset_id=ROB10)
    on_avv10 = candidate_ids(db_connection, family_id=3, cycle_phase_id=None, machine_asset_id=AVV10)
    no_filter = candidate_ids(db_connection, family_id=3, cycle_phase_id=None)

    assert {26, 28} <= on_rob10 and 27 not in on_rob10
    # Same station as ROB-10, different machine: the row linked to ROB-10 is excluded too.
    assert 28 in on_avv10 and {26, 27}.isdisjoint(on_avv10)
    assert {26, 27, 28} <= no_filter


def test_filter_removes_nothing_until_diagnostics_are_linked(db_connection: Connection) -> None:
    assert candidate_ids(db_connection, family_id=3, cycle_phase_id=None, machine_asset_id=ROB10) == candidate_ids(
        db_connection, family_id=3, cycle_phase_id=None
    )


def test_without_family_only_generic_diagnostics_apply(db_connection: Connection) -> None:
    generic = {
        row["id"] for row in diagnostics_repository.list_diagnostics(db_connection) if row["family_id"] is None
    }
    assert candidate_ids(db_connection, family_id=None, cycle_phase_id=None) == generic


def diagnosis_body(**extra: Any) -> dict[str, Any]:
    return {"messages": [{"role": "operator", "content": "La cella di saldatura non completa il ciclo"}], **extra}


def test_diagnosis_accepts_all_families_station_and_machine(client: TestClient, operator_headers: dict[str, str]) -> None:
    response = client.post(
        "/diagnosis", json=diagnosis_body(station_asset_id=ST10, machine_asset_id=ROB10), headers=operator_headers
    )

    assert response.status_code == 200
    # Without a family only generic rows are searched: the welding-cell rows (family 3) never appear.
    assert {h["diagnostic_id"] for h in response.json()["hypotheses"]}.isdisjoint({26, 27, 28})


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({"family_id": 3, "station_asset_id": ST10, "machine_asset_id": ROB20}, 400),  # machine of another station
        ({"family_id": 3, "machine_asset_id": ST10}, 400),  # a station passed as machine
        ({"family_id": 3, "station_asset_id": ROB10}, 400),  # a machine passed as station
        ({"family_id": 3, "machine_asset_id": 999}, 404),
        ({"cycle_phase_id": 1}, 400),  # phase without family ("all")
    ],
)
def test_diagnosis_rejects_an_incoherent_context(
    client: TestClient, operator_headers: dict[str, str], extra: dict[str, int], expected: int
) -> None:
    response = client.post("/diagnosis", json=diagnosis_body(**extra), headers=operator_headers)
    assert response.status_code == expected


# --- Routes and permissions -------------------------------------------------------------


def test_operators_read_the_registry_but_cannot_change_it(client: TestClient, operator_headers: dict[str, str]) -> None:
    assert client.get("/assets", headers=operator_headers).status_code == 200
    assert client.get("/components", headers=operator_headers).status_code == 200
    assert client.get("/installation", headers=operator_headers).json()["configured"] is True
    station = {"parent_id": LINE, "asset_type": "station", "code": "ST40", "name": "Stazione 40"}
    assert client.post("/assets", json=station, headers=operator_headers).status_code == 403
    assert client.post("/components", json={"code": "C1", "name": "c"}, headers=operator_headers).status_code == 403
    assert client.post("/installation", json=INSTALLATION.model_dump(), headers=operator_headers).status_code == 403


def test_expert_creates_and_deactivates_through_the_api(client: TestClient, expert_headers: dict[str, str]) -> None:
    created = client.post(
        "/assets", json={"parent_id": LINE, "asset_type": "station", "code": "ST40", "name": "Stazione 40"}, headers=expert_headers
    )
    assert created.status_code == 201
    station_id = created.json()["id"]

    updated = client.put(
        f"/assets/{station_id}", json={"parent_id": LINE, "code": "ST40", "name": "Stazione 40", "is_active": False}, headers=expert_headers
    )
    assert (updated.status_code, updated.json()["is_active"]) == (200, False)
    assert client.put(f"/assets/{LINE}", json={"parent_id": 1, "code": "L1", "name": "x"}, headers=expert_headers).status_code == 409
    assert client.post("/installation", json=INSTALLATION.model_dump(), headers=expert_headers).status_code == 409
    # There is no way to delete an asset.
    assert client.delete(f"/assets/{station_id}", headers=expert_headers).status_code == 405
