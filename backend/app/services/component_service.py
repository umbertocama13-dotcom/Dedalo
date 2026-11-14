"""Registered components: of one machine, or generic (no machine, valid for several).

Status codes: 404 for a component in the path or a machine that does not exist, 400 for
an asset that is not a machine or is deactivated, 409 for a code already used (also by
an inactive component: codes are never reused).
"""

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import components_repository
from app.schemas.assets import ComponentIn, ComponentOut, ComponentUpdate
from app.services.asset_service import get_machine


def list_components(connection: Connection) -> list[ComponentOut]:
    """Lists every component, active or not.

    Args:
        connection: Open database connection.

    Returns:
        The components.
    """
    return [ComponentOut.model_validate(row) for row in components_repository.list_components(connection)]


def get_component(connection: Connection, component_id: int) -> ComponentOut:
    """Fetches one component.

    Args:
        connection: Open database connection.
        component_id: Id of the component.

    Returns:
        The component.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    row = components_repository.get_component(connection, component_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Component not found")
    return ComponentOut.model_validate(row)


def create_component(connection: Connection, data: ComponentIn) -> ComponentOut:
    """Creates a component.

    Args:
        connection: Open database connection.
        data: Validated fields.

    Returns:
        The new component.

    Raises:
        HTTPException: 404/400 for an invalid machine, 409 if the code is taken.
    """
    _validate_machine(connection, data.asset_id)
    _ensure_code_free(connection, data.code, component_id=None)
    new_id = components_repository.insert_component(connection, data.asset_id, data.code, data.name)
    return get_component(connection, new_id)


def update_component(connection: Connection, component_id: int, data: ComponentUpdate) -> ComponentOut:
    """Replaces machine, code, name and active flag of a component.

    Args:
        connection: Open database connection.
        component_id: Id of the component.
        data: New validated fields.

    Returns:
        The updated component.

    Raises:
        HTTPException: 404 if the component does not exist, 404/400 for an invalid
            machine, 409 if the code is taken.
    """
    get_component(connection, component_id)
    _validate_machine(connection, data.asset_id)
    _ensure_code_free(connection, data.code, component_id=component_id)
    components_repository.update_component(
        connection, component_id, data.asset_id, data.code, data.name, data.is_active
    )
    return get_component(connection, component_id)


def validate_diagnostic_component(connection: Connection, component_id: int | None) -> None:
    """Checks the optional component a diagnostic is linked to.

    Args:
        connection: Open database connection.
        component_id: Component chosen by the expert, or None.

    Raises:
        HTTPException: 404 if it does not exist, 400 if it is deactivated.
    """
    if component_id is None:
        return
    if not get_component(connection, component_id).is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The component is deactivated")


def _validate_machine(connection: Connection, asset_id: int | None) -> None:
    """Checks that the optional machine of a component exists, is a machine and is active.

    Args:
        connection: Open database connection.
        asset_id: Machine id, or None for a generic component.

    Raises:
        HTTPException: 404 if it does not exist, 400 if it is not an active machine.
    """
    if asset_id is None:
        return
    if not get_machine(connection, asset_id).is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The machine is deactivated")


def _ensure_code_free(connection: Connection, code: str, component_id: int | None) -> None:
    """Raises 409 if another component, active or not, already has the code (case-insensitive).

    Args:
        connection: Open database connection.
        code: Proposed code.
        component_id: Id of the component being updated, None when creating.

    Raises:
        HTTPException: 409 if the code is taken.
    """
    existing = components_repository.get_component_by_code(connection, code)
    if existing is not None and existing["id"] != component_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Component code {code} is already used")
