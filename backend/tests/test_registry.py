"""Registry endpoints: plant, production lines, stations, components, models and variants.

Every test runs through the API on MySQL and SQLite, inside a rolled-back transaction.
The registry tables start empty in the test database (the seed files fill only the 2.x tables).
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def expert(client: TestClient, expert_headers: dict[str, str]) -> "Api":
    return Api(client, expert_headers)


class Api:
    """Small helper: the registry calls of an expert, failing loudly on an unexpected status."""

    def __init__(self, client: TestClient, headers: dict[str, str]) -> None:
        self.client = client
        self.headers = headers

    def call(self, method: str, path: str, expected: int, **body: Any) -> Any:
        response = self.client.request(method, f"/registry{path}", headers=self.headers, json=body or None)
        assert response.status_code == expected, response.text
        return response.json()

    def line(self, code: str = "L01", name: str = "Linea Assemblaggio 1") -> dict[str, Any]:
        return self.call("POST", "/lines", 201, code=code, name=name)

    def station(self, line_id: int, code: str = "ST01", position: int = 10) -> dict[str, Any]:
        return self.call("POST", "/stations", 201, line_id=line_id, code=code, name="Avvitatura motore", position=position)

    def component(self, station_id: int, code: str = "R10", **extra: Any) -> dict[str, Any]:
        return self.call("POST", "/components", 201, station_id=station_id, code=code, name="Robot avvitatore", **extra)

    def model(self, name: str = "Motore 4500") -> dict[str, Any]:
        return self.call("POST", "/models", 201, name=name)

    def variant(self, model_id: int, code: str = "M-4500", line_ids: list[int] | None = None) -> dict[str, Any]:
        return self.call("POST", "/variants", 201, model_id=model_id, code=code, line_ids=line_ids or [])

    def registry(self) -> dict[str, Any]:
        return self.call("GET", "", 200)


# --- Whole registry and plant -----------------------------------------------------------------


def test_registry_starts_empty(expert: Api) -> None:
    assert expert.registry() == {"plant": None, "lines": [], "stations": [], "components": [], "models": [], "variants": []}


def test_plant_is_set_and_then_corrected(expert: Api) -> None:
    expert.call("PUT", "/plant", 200, code="STAB1", name="Stabilimento")
    expert.call("PUT", "/plant", 200, code="STAB1", name="Stabilimento Nord")

    assert expert.registry()["plant"] == {"code": "STAB1", "name": "Stabilimento Nord"}


def test_registry_lists_what_was_created_inactive_elements_included(expert: Api) -> None:
    line = expert.line()
    station = expert.station(line["id"])
    component = expert.component(station["id"])
    model = expert.model()
    variant = expert.variant(model["id"], line_ids=[line["id"]])
    expert.call("PUT", f"/stations/{station['id']}", 200, is_active=False)

    registry = expert.registry()

    assert [item["id"] for item in registry["lines"]] == [line["id"]]
    assert registry["stations"][0]["is_active"] is False
    assert registry["components"][0] == component
    assert registry["models"] == [model]
    assert registry["variants"] == [variant]


# --- Production lines -------------------------------------------------------------------------


def test_line_code_is_unique_ignoring_case(expert: Api) -> None:
    expert.line("L01")

    expert.call("POST", "/lines", 409, code="l01", name="Doppione")


def test_line_code_and_name_can_change_from_the_app(expert: Api) -> None:
    line = expert.line("L01")
    expert.line("L02")

    changed = expert.call("PUT", f"/lines/{line['id']}", 200, code="L10", name="Linea 10", is_active=False)

    assert (changed["code"], changed["name"], changed["is_active"]) == ("L10", "Linea 10", False)
    expert.call("PUT", f"/lines/{line['id']}", 409, code="L02", name="Linea 10")
    expert.call("PUT", "/lines/9999", 404, code="L99", name="Nessuna")


# --- Stations --------------------------------------------------------------------------------


def test_station_code_is_unique_within_its_line_only(expert: Api) -> None:
    first, second = expert.line("L01"), expert.line("L02")
    expert.station(first["id"], "ST01")

    expert.station(second["id"], "ST01")  # same code on another line: allowed
    expert.call("POST", "/stations", 409, line_id=first["id"], code="st01", name="Doppione", position=20)


def test_station_needs_an_existing_active_line(expert: Api) -> None:
    line = expert.line()
    expert.call("PUT", f"/lines/{line['id']}", 200, code="L01", name="Linea", is_active=False)

    expert.call("POST", "/stations", 404, line_id=9999, code="ST01", name="Stazione", position=10)
    expert.call("POST", "/stations", 400, line_id=line["id"], code="ST01", name="Stazione", position=10)
    # Invalid fields are answered with 400, like every other invalid request of the API.
    expert.call("POST", "/stations", 400, line_id=line["id"], code="ST02", name="Stazione", position=-1)


def test_station_can_only_be_deactivated(expert: Api) -> None:
    station = expert.station(expert.line()["id"])

    # Name, code and position in the body are ignored: nothing of a station changes.
    changed = expert.call(
        "PUT", f"/stations/{station['id']}", 200, is_active=False, name="Altro", code="ST99", position=99
    )

    assert changed == {**station, "is_active": False, "updated_at": changed["updated_at"]}
    expert.call("PUT", "/stations/9999", 404, is_active=False)


# --- Components ------------------------------------------------------------------------------


def test_component_takes_the_line_of_its_station(expert: Api) -> None:
    line = expert.line()
    station = expert.station(line["id"])

    component = expert.component(station["id"], component_type="robot", manufacturer_model="Fanuc M-20iD")

    assert (component["line_id"], component["station_id"]) == (line["id"], station["id"])
    assert (component["component_type"], component["manufacturer_model"]) == ("robot", "Fanuc M-20iD")


def test_component_code_is_unique_within_its_line_only(expert: Api) -> None:
    first, second = expert.line("L01"), expert.line("L02")
    station_a = expert.station(first["id"], "ST01")
    station_b = expert.station(first["id"], "ST02", position=20)
    expert.component(station_a["id"], "R10")

    expert.component(expert.station(second["id"])["id"], "R10")  # another line: allowed
    # Same line, even on another station: refused.
    expert.call("POST", "/components", 409, station_id=station_b["id"], code="r10", name="Doppione")


def test_component_needs_an_active_station_on_an_active_line(expert: Api) -> None:
    line = expert.line()
    station = expert.station(line["id"])
    other = expert.station(line["id"], "ST02", position=20)
    expert.call("PUT", f"/stations/{station['id']}", 200, is_active=False)

    expert.call("POST", "/components", 404, station_id=9999, code="R10", name="Robot")
    expert.call("POST", "/components", 400, station_id=station["id"], code="R10", name="Robot")
    expert.call("PUT", f"/lines/{line['id']}", 200, code="L01", name="Linea", is_active=False)
    expert.call("POST", "/components", 400, station_id=other["id"], code="R10", name="Robot")


def test_component_keeps_code_and_station_when_changed(expert: Api) -> None:
    line = expert.line()
    station = expert.station(line["id"])
    other = expert.station(line["id"], "ST02", position=20)
    component = expert.component(station["id"], component_type="robot")

    changed = expert.call(
        "PUT",
        f"/components/{component['id']}",
        200,
        name="Robot di presa",
        component_type="  ",
        manufacturer_model="ABB IRB 6700",
        code="R99",
        station_id=other["id"],
    )

    assert (changed["code"], changed["station_id"]) == ("R10", station["id"])
    assert (changed["name"], changed["component_type"], changed["manufacturer_model"]) == (
        "Robot di presa",
        None,  # an empty text is stored as "no value"
        "ABB IRB 6700",
    )
    expert.call("PUT", "/components/9999", 404, name="Nessuno")


# --- Models and variants ---------------------------------------------------------------------


def test_model_name_is_unique_ignoring_case(expert: Api) -> None:
    model = expert.model("Motore 4500")
    other = expert.model("Motore 4600")

    expert.call("POST", "/models", 409, name="MOTORE 4500")
    expert.call("PUT", f"/models/{other['id']}", 409, name="motore 4500")
    renamed = expert.call("PUT", f"/models/{model['id']}", 200, name="Motore 4500 EVO", is_active=True)
    assert renamed["name"] == "Motore 4500 EVO"


def test_variant_code_is_unique_in_the_whole_plant(expert: Api) -> None:
    first, second = expert.model("Motore 4500"), expert.model("Motore 4600")
    expert.variant(first["id"], "M-4500")

    expert.call("POST", "/variants", 409, model_id=second["id"], code="m-4500", line_ids=[])


def test_variant_lines_are_saved_without_repetitions(expert: Api) -> None:
    first, second = expert.line("L01"), expert.line("L02")

    variant = expert.variant(expert.model()["id"], line_ids=[second["id"], first["id"], second["id"]])

    assert sorted(variant["line_ids"]) == sorted([first["id"], second["id"]])


def test_variant_needs_existing_active_model_and_lines(expert: Api) -> None:
    model = expert.model()
    line = expert.line()
    expert.call("PUT", f"/lines/{line['id']}", 200, code="L01", name="Linea", is_active=False)

    expert.call("POST", "/variants", 404, model_id=9999, code="M-1", line_ids=[])
    expert.call("POST", "/variants", 404, model_id=model["id"], code="M-1", line_ids=[9999])
    expert.call("POST", "/variants", 400, model_id=model["id"], code="M-1", line_ids=[line["id"]])
    expert.call("PUT", f"/models/{model['id']}", 200, name="Motore 4500", is_active=False)
    expert.call("POST", "/variants", 400, model_id=model["id"], code="M-1", line_ids=[])


def test_variant_changes_model_and_lines_but_keeps_its_code(expert: Api) -> None:
    first, second = expert.line("L01"), expert.line("L02")
    old_model, new_model = expert.model("Motore 4500"), expert.model("Motore 4600")
    variant = expert.variant(old_model["id"], line_ids=[first["id"]])
    # A line deactivated after the link was made stays linked.
    expert.call("PUT", f"/lines/{first['id']}", 200, code="L01", name="Linea", is_active=False)

    changed = expert.call(
        "PUT",
        f"/variants/{variant['id']}",
        200,
        model_id=new_model["id"],
        line_ids=[first["id"], second["id"]],
        code="M-9999",
    )

    assert changed["code"] == "M-4500"
    assert changed["model_id"] == new_model["id"]
    assert sorted(changed["line_ids"]) == sorted([first["id"], second["id"]])
    expert.call("PUT", "/variants/9999", 404, model_id=new_model["id"], line_ids=[])


# --- Permissions -----------------------------------------------------------------------------

WRITES = [
    pytest.param("PUT", "/registry/plant", {"code": "S", "name": "S"}, id="plant"),
    pytest.param("POST", "/registry/lines", {"code": "L01", "name": "Linea"}, id="create-line"),
    pytest.param("PUT", "/registry/lines/1", {"code": "L01", "name": "Linea"}, id="update-line"),
    pytest.param("POST", "/registry/stations", {"line_id": 1, "code": "ST01", "name": "S", "position": 1}, id="create-station"),
    pytest.param("PUT", "/registry/stations/1", {"is_active": False}, id="update-station"),
    pytest.param("POST", "/registry/components", {"station_id": 1, "code": "R10", "name": "R"}, id="create-component"),
    pytest.param("PUT", "/registry/components/1", {"name": "R"}, id="update-component"),
    pytest.param("POST", "/registry/models", {"name": "M"}, id="create-model"),
    pytest.param("PUT", "/registry/models/1", {"name": "M"}, id="update-model"),
    pytest.param("POST", "/registry/variants", {"model_id": 1, "code": "V"}, id="create-variant"),
    pytest.param("PUT", "/registry/variants/1", {"model_id": 1}, id="update-variant"),
]


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
def test_only_experts_write_the_registry(
    client: TestClient, operator_headers: dict[str, str], method: str, path: str, body: dict[str, Any]
) -> None:
    assert client.request(method, path, headers=operator_headers, json=body).status_code == 403
    assert client.request(method, path, json=body).status_code == 401


def test_every_user_reads_the_registry(client: TestClient, operator_headers: dict[str, str]) -> None:
    assert client.get("/registry", headers=operator_headers).status_code == 200
    assert client.get("/registry").status_code == 401
