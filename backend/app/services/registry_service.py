"""Registry rules: plant, production lines, stations, components, models and variants.

* Line codes are unique; station and component codes are unique within their line (ST01
  and R10 can exist on several lines). Variant codes and model names are unique in the
  plant. Codes are compared ignoring case and stay taken also by inactive elements.
* Nothing is ever deleted, only deactivated: problems and searches keep pointing at it.
* What can change after creation:
    - line: code, name, active (the code only from the app: the CSV never changes it);
    - station: only active (the expert confirms the data before creating it);
    - component: name, type, maker/model, active (code and station never);
    - model: name, active;
    - variant: model, lines, active (the code never).
* A new element cannot be put under an inactive one (400). Links that already exist to an
  element deactivated later stay valid.

Status codes: 404 for an element in the path or a referenced id that does not exist, 400 for
an inactive parent, 409 for a code or name already taken.
"""

from collections.abc import Sequence

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import registry_repository as repo
from app.schemas.registry import (
    ComponentIn,
    ComponentOut,
    ComponentUpdate,
    LineIn,
    LineOut,
    LineUpdate,
    ModelIn,
    ModelOut,
    ModelUpdate,
    PlantIn,
    PlantOut,
    RegistryOut,
    StationIn,
    StationOut,
    StationUpdate,
    VariantIn,
    VariantOut,
    VariantUpdate,
)


def get_registry(connection: Connection) -> RegistryOut:
    """Returns the whole registry, inactive elements included.

    Args:
        connection: Open database connection.

    Returns:
        Plant (None before the installation) and every list.
    """
    plant = repo.get_plant(connection)
    return RegistryOut(
        plant=PlantOut.model_validate(plant) if plant else None,
        lines=[LineOut.model_validate(row) for row in repo.list_lines(connection)],
        stations=[StationOut.model_validate(row) for row in repo.list_stations(connection)],
        components=[ComponentOut.model_validate(row) for row in repo.list_components(connection)],
        models=[ModelOut.model_validate(row) for row in repo.list_models(connection)],
        variants=[VariantOut.model_validate(row) for row in repo.list_variants(connection)],
    )


def save_plant(connection: Connection, data: PlantIn) -> PlantOut:
    """Sets or corrects the plant header.

    Args:
        connection: Open database connection.
        data: Code and name.

    Returns:
        The plant.
    """
    repo.save_plant(connection, data.code, data.name)
    return PlantOut(code=data.code, name=data.name)


# --- Production lines -----------------------------------------------------------------------


def create_line(connection: Connection, data: LineIn) -> LineOut:
    """Creates a production line.

    Raises:
        HTTPException: 409 if the code is taken.
    """
    _ensure_line_code_free(connection, data.code, line_id=None)
    return _line(connection, repo.insert_line(connection, data.code, data.name))


def update_line(connection: Connection, line_id: int, data: LineUpdate) -> LineOut:
    """Replaces code, name and active flag of a line.

    Raises:
        HTTPException: 404 if the line does not exist, 409 if the new code is taken.
    """
    _line(connection, line_id)
    _ensure_line_code_free(connection, data.code, line_id=line_id)
    repo.update_line(connection, line_id, data.code, data.name, data.is_active)
    return _line(connection, line_id)


def _line(connection: Connection, line_id: int) -> LineOut:
    row = repo.get_line(connection, line_id)
    if row is None:
        raise _not_found("Production line")
    return LineOut.model_validate(row)


def _ensure_line_code_free(connection: Connection, code: str, line_id: int | None) -> None:
    existing = repo.get_line_by_code(connection, code)
    if existing is not None and existing["id"] != line_id:
        raise _conflict(f"Line code {code} is already used")


# --- Stations ------------------------------------------------------------------------------


def create_station(connection: Connection, data: StationIn) -> StationOut:
    """Creates a station of an active line.

    Raises:
        HTTPException: 404 if the line does not exist, 400 if it is inactive, 409 if the
            code is taken on that line.
    """
    line = _line(connection, data.line_id)
    if not line.is_active:
        raise _bad_request("The production line is deactivated")
    if repo.get_station_by_code(connection, data.line_id, data.code) is not None:
        raise _conflict(f"Station code {data.code} is already used on line {line.code}")
    return _station(connection, repo.insert_station(connection, data.line_id, data.code, data.name, data.position))


def update_station(connection: Connection, station_id: int, data: StationUpdate) -> StationOut:
    """Activates or deactivates a station, the only change allowed.

    Raises:
        HTTPException: 404 if the station does not exist.
    """
    _station(connection, station_id)
    repo.set_station_active(connection, station_id, data.is_active)
    return _station(connection, station_id)


def _station(connection: Connection, station_id: int) -> StationOut:
    row = repo.get_station(connection, station_id)
    if row is None:
        raise _not_found("Station")
    return StationOut.model_validate(row)


# --- Components ----------------------------------------------------------------------------


def create_component(connection: Connection, data: ComponentIn) -> ComponentOut:
    """Creates a component of an active station; its line is the line of the station.

    Raises:
        HTTPException: 404 if the station does not exist, 400 if the station or its line
            are inactive, 409 if the code is taken on that line.
    """
    station = _station(connection, data.station_id)
    line = _line(connection, station.line_id)
    if not station.is_active or not line.is_active:
        raise _bad_request("The station or its production line is deactivated")
    if repo.get_component_by_code(connection, line.id, data.code) is not None:
        raise _conflict(f"Component code {data.code} is already used on line {line.code}")
    new_id = repo.insert_component(
        connection, line.id, station.id, data.code, data.name, data.component_type, data.manufacturer_model
    )
    return _component(connection, new_id)


def update_component(connection: Connection, component_id: int, data: ComponentUpdate) -> ComponentOut:
    """Replaces name, type, maker/model and active flag of a component.

    Raises:
        HTTPException: 404 if the component does not exist.
    """
    _component(connection, component_id)
    repo.update_component(connection, component_id, data.name, data.component_type, data.manufacturer_model, data.is_active)
    return _component(connection, component_id)


def _component(connection: Connection, component_id: int) -> ComponentOut:
    row = repo.get_component(connection, component_id)
    if row is None:
        raise _not_found("Component")
    return ComponentOut.model_validate(row)


# --- Models --------------------------------------------------------------------------------


def create_model(connection: Connection, data: ModelIn) -> ModelOut:
    """Creates a product model.

    Raises:
        HTTPException: 409 if the name is taken.
    """
    _ensure_model_name_free(connection, data.name, model_id=None)
    return _model(connection, repo.insert_model(connection, data.name))


def update_model(connection: Connection, model_id: int, data: ModelUpdate) -> ModelOut:
    """Replaces name and active flag of a model.

    Raises:
        HTTPException: 404 if the model does not exist, 409 if the new name is taken.
    """
    _model(connection, model_id)
    _ensure_model_name_free(connection, data.name, model_id=model_id)
    repo.update_model(connection, model_id, data.name, data.is_active)
    return _model(connection, model_id)


def _model(connection: Connection, model_id: int) -> ModelOut:
    row = repo.get_model(connection, model_id)
    if row is None:
        raise _not_found("Model")
    return ModelOut.model_validate(row)


def _ensure_model_name_free(connection: Connection, name: str, model_id: int | None) -> None:
    existing = repo.get_model_by_name(connection, name)
    if existing is not None and existing["id"] != model_id:
        raise _conflict(f"Model name {name} is already used")


# --- Variants ------------------------------------------------------------------------------


def create_variant(connection: Connection, data: VariantIn) -> VariantOut:
    """Creates a variant of an active model, processed on the given active lines.

    Raises:
        HTTPException: 404 if the model or a line do not exist, 400 if one of them is
            inactive, 409 if the code is taken.
    """
    if not _model(connection, data.model_id).is_active:
        raise _bad_request("The model is deactivated")
    _check_new_lines(connection, data.line_ids, current=())
    if repo.get_variant_by_code(connection, data.code) is not None:
        raise _conflict(f"Variant code {data.code} is already used")
    variant_id = repo.insert_variant(connection, data.model_id, data.code)
    repo.set_variant_lines(connection, variant_id, data.line_ids)
    return _variant(connection, variant_id)


def update_variant(connection: Connection, variant_id: int, data: VariantUpdate) -> VariantOut:
    """Replaces model, lines and active flag of a variant.

    Raises:
        HTTPException: 404 if the variant, the model or a line do not exist, 400 for a
            newly chosen model or line that is inactive.
    """
    current = _variant(connection, variant_id)
    model = _model(connection, data.model_id)
    if model.id != current.model_id and not model.is_active:
        raise _bad_request("The model is deactivated")
    _check_new_lines(connection, data.line_ids, current=current.line_ids)
    repo.update_variant(connection, variant_id, data.model_id, data.is_active)
    repo.set_variant_lines(connection, variant_id, data.line_ids)
    return _variant(connection, variant_id)


def _variant(connection: Connection, variant_id: int) -> VariantOut:
    row = repo.get_variant(connection, variant_id)
    if row is None:
        raise _not_found("Variant")
    return VariantOut.model_validate(row)


def _check_new_lines(connection: Connection, line_ids: Sequence[int], current: Sequence[int]) -> None:
    """Checks that every line exists, and that the lines being added are active.

    Raises:
        HTTPException: 404 for an unknown line, 400 for an inactive line not linked yet.
    """
    for line_id in line_ids:
        line = _line(connection, line_id)
        if line_id not in current and not line.is_active:
            raise _bad_request(f"The production line {line.code} is deactivated")


# --- Errors --------------------------------------------------------------------------------


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
