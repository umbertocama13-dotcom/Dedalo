"""Data access for the assets table (plant > line > station > machine).

The hierarchy rules (which type may sit under which, a single line) are checked by
app/services/asset_service.py: here there is only SQL, shared by MySQL and SQLite.
"""

from typing import Any

from sqlalchemy import Connection, text

_SELECT_ASSETS = "SELECT id, parent_id, asset_type, code, name, is_active, created_at, updated_at FROM assets "


def list_assets(connection: Connection) -> list[dict[str, Any]]:
    """Lists every asset, active or not.

    Args:
        connection: Open database connection.

    Returns:
        Asset rows as dicts, ordered by name within each type.
    """
    rows = connection.execute(text(f"{_SELECT_ASSETS}ORDER BY asset_type, name, id")).mappings().all()
    return [_normalize(row) for row in rows]


def get_asset(connection: Connection, asset_id: int) -> dict[str, Any] | None:
    """Fetches a single asset.

    Args:
        connection: Open database connection.
        asset_id: Primary key of the asset.

    Returns:
        The asset row as a dict, or None if it does not exist.
    """
    row = connection.execute(text(f"{_SELECT_ASSETS}WHERE id = :asset_id"), {"asset_id": asset_id}).mappings().first()
    return _normalize(row) if row else None


def get_asset_by_code(connection: Connection, code: str) -> dict[str, Any] | None:
    """Fetches an asset by code, ignoring case (column collation on both backends).

    Args:
        connection: Open database connection.
        code: Code to look for.

    Returns:
        The asset row as a dict, or None if no asset has that code.
    """
    row = connection.execute(text(f"{_SELECT_ASSETS}WHERE code = :code"), {"code": code}).mappings().first()
    return _normalize(row) if row else None


def list_assets_of_type(connection: Connection, asset_type: str) -> list[dict[str, Any]]:
    """Lists the assets of one type.

    Args:
        connection: Open database connection.
        asset_type: plant, line, station or machine.

    Returns:
        Asset rows as dicts, ordered by id.
    """
    rows = connection.execute(
        text(f"{_SELECT_ASSETS}WHERE asset_type = :asset_type ORDER BY id"), {"asset_type": asset_type}
    ).mappings().all()
    return [_normalize(row) for row in rows]


def insert_asset(connection: Connection, parent_id: int | None, asset_type: str, code: str, name: str) -> int:
    """Inserts an active asset.

    Args:
        connection: Open database connection.
        parent_id: Parent asset, or None for a plant.
        asset_type: plant, line, station or machine.
        code: Unique code.
        name: Name shown to users.

    Returns:
        The id of the new asset.
    """
    result = connection.execute(
        text(
            "INSERT INTO assets (parent_id, asset_type, code, name) VALUES (:parent_id, :asset_type, :code, :name)"
        ),
        {"parent_id": parent_id, "asset_type": asset_type, "code": code, "name": name},
    )
    return int(result.lastrowid)


def update_asset(
    connection: Connection, asset_id: int, parent_id: int | None, code: str, name: str, is_active: bool
) -> bool:
    """Replaces the editable fields of an asset (its type never changes).

    Args:
        connection: Open database connection.
        asset_id: Primary key of the asset.
        parent_id: New parent.
        code: New code.
        name: New name.
        is_active: False deactivates the asset.

    Returns:
        True if the asset exists.
    """
    result = connection.execute(
        text(
            "UPDATE assets SET parent_id = :parent_id, code = :code, name = :name, is_active = :is_active, "
            # Set explicitly: SQLite has no ON UPDATE CURRENT_TIMESTAMP.
            "updated_at = CURRENT_TIMESTAMP WHERE id = :asset_id"
        ),
        {"asset_id": asset_id, "parent_id": parent_id, "code": code, "name": name, "is_active": is_active},
    )
    return result.rowcount > 0


def _normalize(row: Any) -> dict[str, Any]:
    """Turns a result row into a dict with is_active as a real boolean.

    MySQL returns BOOLEAN columns as 0/1 integers.
    """
    values = dict(row)
    values["is_active"] = bool(values["is_active"])
    return values
