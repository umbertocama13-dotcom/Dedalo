"""Plant registry: stations and machines created by the experts.

Hierarchy rules, checked here because a CHECK constraint cannot read another row:

* plant > line > station > machine: a station's parent is the line, a machine's parent
  is a station. Since every parent is one level above its child, a cycle (an asset under
  itself or under one of its descendants) cannot be built: it is rejected by the same
  type check, with 400.
* plant and line are set once at installation (installation_service): they cannot be
  created, changed or deactivated here (409).
* assets are never deleted, only deactivated; a code stays taken even when inactive (409).

Status codes: 404 for an asset in the path or a parent that does not exist, 400 for a
parent of the wrong type or inactive, 409 for a duplicate code or a plant/line change.
"""

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import assets_repository
from app.schemas.assets import AssetIn, AssetOut, AssetUpdate

# Type of the parent each editable type must have.
PARENT_TYPE = {"station": "line", "machine": "station"}
INSTALLATION_TYPES = frozenset({"plant", "line"})


def list_assets(connection: Connection) -> list[AssetOut]:
    """Lists every asset of the hierarchy, active or not.

    Args:
        connection: Open database connection.

    Returns:
        The assets.
    """
    return [AssetOut.model_validate(row) for row in assets_repository.list_assets(connection)]


def get_asset(connection: Connection, asset_id: int) -> AssetOut:
    """Fetches one asset.

    Args:
        connection: Open database connection.
        asset_id: Id of the asset.

    Returns:
        The asset.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    row = assets_repository.get_asset(connection, asset_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return AssetOut.model_validate(row)


def create_asset(connection: Connection, data: AssetIn) -> AssetOut:
    """Creates a station (under the line) or a machine (under a station).

    Args:
        connection: Open database connection.
        data: Validated fields.

    Returns:
        The new asset.

    Raises:
        HTTPException: 404 if the parent does not exist, 400 if it has the wrong type or
            is inactive, 409 if the code is already taken.
    """
    _validate_parent(connection, data.asset_type, data.parent_id, asset_id=None)
    _ensure_code_free(connection, data.code, asset_id=None)
    new_id = assets_repository.insert_asset(connection, data.parent_id, data.asset_type, data.code, data.name)
    return get_asset(connection, new_id)


def update_asset(connection: Connection, asset_id: int, data: AssetUpdate) -> AssetOut:
    """Replaces parent, code, name and active flag of a station or machine.

    Args:
        connection: Open database connection.
        asset_id: Id of the asset.
        data: New validated fields.

    Returns:
        The updated asset.

    Raises:
        HTTPException: 404 if the asset or the parent do not exist, 400 for a parent of
            the wrong type, inactive, or the asset itself, 409 for plant/line or a taken code.
    """
    current = get_asset(connection, asset_id)
    if current.asset_type in INSTALLATION_TYPES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Plant and line are set at installation and cannot be changed",
        )
    _validate_parent(connection, current.asset_type, data.parent_id, asset_id=asset_id)
    _ensure_code_free(connection, data.code, asset_id=asset_id)
    assets_repository.update_asset(connection, asset_id, data.parent_id, data.code, data.name, data.is_active)
    return get_asset(connection, asset_id)


def get_machine(connection: Connection, asset_id: int) -> AssetOut:
    """Fetches an asset that must be a machine.

    Args:
        connection: Open database connection.
        asset_id: Id of the asset.

    Returns:
        The machine.

    Raises:
        HTTPException: 404 if it does not exist, 400 if it is not a machine.
    """
    asset = get_asset(connection, asset_id)
    if asset.asset_type != "machine":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The asset is not a machine")
    return asset


def validate_station_machine(connection: Connection, station_id: int | None, machine_id: int | None) -> None:
    """Checks the optional station and machine chosen by the operator in the chat.

    Args:
        connection: Open database connection.
        station_id: Selected station, or None.
        machine_id: Selected machine, or None.

    Raises:
        HTTPException: 404 if one of them does not exist, 400 if they have the wrong type
            or the machine does not belong to the station.
    """
    if station_id is not None:
        station = get_asset(connection, station_id)
        if station.asset_type != "station":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The asset is not a station")
    if machine_id is not None:
        machine = get_machine(connection, machine_id)
        if station_id is not None and machine.parent_id != station_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="The machine does not belong to the selected station"
            )


def _validate_parent(connection: Connection, asset_type: str, parent_id: int, asset_id: int | None) -> None:
    """Checks that the parent exists, is active and has the type the hierarchy requires.

    Args:
        connection: Open database connection.
        asset_type: Type of the asset being written (station or machine).
        parent_id: Proposed parent.
        asset_id: Id of the asset being updated, None when creating.

    Raises:
        HTTPException: 404 if the parent does not exist, 400 if it is the asset itself,
            has the wrong type or is inactive.
    """
    if asset_id is not None and parent_id == asset_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An asset cannot be its own parent")
    parent = assets_repository.get_asset(connection, parent_id)
    if parent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent asset not found")
    expected = PARENT_TYPE[asset_type]
    if parent["asset_type"] != expected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"The parent of a {asset_type} must be a {expected}"
        )
    if not parent["is_active"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The parent asset is deactivated")


def _ensure_code_free(connection: Connection, code: str, asset_id: int | None) -> None:
    """Raises 409 if another asset, active or not, already has the code (case-insensitive).

    Args:
        connection: Open database connection.
        code: Proposed code.
        asset_id: Id of the asset being updated, None when creating.

    Raises:
        HTTPException: 409 if the code is taken.
    """
    existing = assets_repository.get_asset_by_code(connection, code)
    if existing is not None and existing["id"] != asset_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Asset code {code} is already used")
