"""Data access for the components table.

A component may belong to one machine (asset_id) or be generic (asset_id NULL, a type of
component found on several machines). The rules are checked by
app/services/component_service.py; the SQL is shared by MySQL and SQLite.
"""

from typing import Any

from sqlalchemy import Connection, text

_SELECT_COMPONENTS = (
    "SELECT c.id, c.asset_id, a.code AS asset_code, a.name AS asset_name, c.code, c.name, c.is_active, "
    "       c.created_at, c.updated_at "
    "FROM legacy_components c "
    "LEFT JOIN assets a ON a.id = c.asset_id "
)


def list_components(connection: Connection) -> list[dict[str, Any]]:
    """Lists every component, active or not, with the code and name of its machine.

    Args:
        connection: Open database connection.

    Returns:
        Component rows as dicts, ordered by name.
    """
    rows = connection.execute(text(f"{_SELECT_COMPONENTS}ORDER BY c.name, c.id")).mappings().all()
    return [_normalize(row) for row in rows]


def get_component(connection: Connection, component_id: int) -> dict[str, Any] | None:
    """Fetches a single component.

    Args:
        connection: Open database connection.
        component_id: Primary key of the component.

    Returns:
        The component row as a dict, or None if it does not exist.
    """
    row = connection.execute(
        text(f"{_SELECT_COMPONENTS}WHERE c.id = :component_id"), {"component_id": component_id}
    ).mappings().first()
    return _normalize(row) if row else None


def get_component_by_code(connection: Connection, code: str) -> dict[str, Any] | None:
    """Fetches a component by code, ignoring case (column collation on both backends).

    Args:
        connection: Open database connection.
        code: Code to look for.

    Returns:
        The component row as a dict, or None if no component has that code.
    """
    row = connection.execute(text(f"{_SELECT_COMPONENTS}WHERE c.code = :code"), {"code": code}).mappings().first()
    return _normalize(row) if row else None


def insert_component(connection: Connection, asset_id: int | None, code: str, name: str) -> int:
    """Inserts an active component.

    Args:
        connection: Open database connection.
        asset_id: Machine the component belongs to, or None for a generic component.
        code: Unique code.
        name: Name shown to users.

    Returns:
        The id of the new component.
    """
    result = connection.execute(
        text("INSERT INTO legacy_components (asset_id, code, name) VALUES (:asset_id, :code, :name)"),
        {"asset_id": asset_id, "code": code, "name": name},
    )
    return int(result.lastrowid)


def update_component(
    connection: Connection, component_id: int, asset_id: int | None, code: str, name: str, is_active: bool
) -> bool:
    """Replaces the editable fields of a component.

    Args:
        connection: Open database connection.
        component_id: Primary key of the component.
        asset_id: New machine, or None for a generic component.
        code: New code.
        name: New name.
        is_active: False deactivates the component.

    Returns:
        True if the component exists.
    """
    result = connection.execute(
        text(
            "UPDATE legacy_components SET asset_id = :asset_id, code = :code, name = :name, is_active = :is_active, "
            # Set explicitly: SQLite has no ON UPDATE CURRENT_TIMESTAMP.
            "updated_at = CURRENT_TIMESTAMP WHERE id = :component_id"
        ),
        {"component_id": component_id, "asset_id": asset_id, "code": code, "name": name, "is_active": is_active},
    )
    return result.rowcount > 0


def _normalize(row: Any) -> dict[str, Any]:
    """Turns a result row into a dict with is_active as a real boolean (MySQL returns 0/1)."""
    values = dict(row)
    values["is_active"] = bool(values["is_active"])
    return values
