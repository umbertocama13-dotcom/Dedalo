"""Data access for the registry tables: plant, production_lines, stations, components,
product_models, model_variants and line_variants.

Only SQL here, shared by MySQL and SQLite; the rules (unique codes, fields that cannot
change, inactive parents) are checked by app/services/registry_service.py. Codes and model
names are compared ignoring case through the column collation on both backends.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, text

_LINE_COLUMNS = "id, code, name, is_active, created_at, updated_at"
_STATION_COLUMNS = "id, line_id, code, name, position, is_active, created_at, updated_at"
_COMPONENT_COLUMNS = (
    "id, line_id, station_id, code, name, component_type, manufacturer_model, is_active, created_at, updated_at"
)
_MODEL_COLUMNS = "id, name, is_active, created_at, updated_at"
_VARIANT_COLUMNS = "id, model_id, code, is_active, created_at, updated_at"


def _all(connection: Connection, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return [_normalize(row) for row in connection.execute(text(sql), params or {}).mappings().all()]


def _one(connection: Connection, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    row = connection.execute(text(sql), params).mappings().first()
    return _normalize(row) if row else None


def _normalize(row: Any) -> dict[str, Any]:
    """Turns a result row into a dict with is_active as a real boolean (MySQL returns 0/1)."""
    values = dict(row)
    if "is_active" in values:
        values["is_active"] = bool(values["is_active"])
    return values


# --- Plant -------------------------------------------------------------------------------


def get_plant(connection: Connection) -> dict[str, Any] | None:
    """Returns the plant (code, name), or None before the installation."""
    return _one(connection, "SELECT code, name FROM plant ORDER BY id LIMIT 1", {})


def save_plant(connection: Connection, code: str, name: str) -> None:
    """Creates the only plant row, or replaces its code and name.

    Args:
        connection: Open database connection.
        code: Plant code.
        name: Plant name.
    """
    updated = connection.execute(
        text("UPDATE plant SET code = :code, name = :name, updated_at = CURRENT_TIMESTAMP"), {"code": code, "name": name}
    )
    if updated.rowcount == 0:
        connection.execute(text("INSERT INTO plant (code, name) VALUES (:code, :name)"), {"code": code, "name": name})


# --- Production lines -----------------------------------------------------------------------


def list_lines(connection: Connection) -> list[dict[str, Any]]:
    """Lists every line, active or not, by code."""
    return _all(connection, f"SELECT {_LINE_COLUMNS} FROM production_lines ORDER BY code, id")


def get_line(connection: Connection, line_id: int) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_LINE_COLUMNS} FROM production_lines WHERE id = :id", {"id": line_id})


def get_line_by_code(connection: Connection, code: str) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_LINE_COLUMNS} FROM production_lines WHERE code = :code", {"code": code})


def insert_line(connection: Connection, code: str, name: str) -> int:
    """Inserts an active line and returns its id."""
    result = connection.execute(text("INSERT INTO production_lines (code, name) VALUES (:code, :name)"), {"code": code, "name": name})
    return int(result.lastrowid)


def update_line(connection: Connection, line_id: int, code: str, name: str, is_active: bool) -> None:
    connection.execute(
        text(
            # updated_at set explicitly: SQLite has no ON UPDATE CURRENT_TIMESTAMP.
            "UPDATE production_lines SET code = :code, name = :name, is_active = :is_active, "
            "updated_at = CURRENT_TIMESTAMP WHERE id = :id"
        ),
        {"id": line_id, "code": code, "name": name, "is_active": is_active},
    )


# --- Stations ------------------------------------------------------------------------------


def list_stations(connection: Connection) -> list[dict[str, Any]]:
    """Lists every station, by line and position in the flow."""
    return _all(connection, f"SELECT {_STATION_COLUMNS} FROM stations ORDER BY line_id, position, code, id")


def get_station(connection: Connection, station_id: int) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_STATION_COLUMNS} FROM stations WHERE id = :id", {"id": station_id})


def get_station_by_code(connection: Connection, line_id: int, code: str) -> dict[str, Any] | None:
    """Fetches a station by code within its line (the same code may exist on other lines)."""
    return _one(
        connection,
        f"SELECT {_STATION_COLUMNS} FROM stations WHERE line_id = :line_id AND code = :code",
        {"line_id": line_id, "code": code},
    )


def insert_station(connection: Connection, line_id: int, code: str, name: str, position: int) -> int:
    """Inserts an active station and returns its id."""
    result = connection.execute(
        text("INSERT INTO stations (line_id, code, name, position) VALUES (:line_id, :code, :name, :position)"),
        {"line_id": line_id, "code": code, "name": name, "position": position},
    )
    return int(result.lastrowid)


def set_station_active(connection: Connection, station_id: int, is_active: bool) -> None:
    connection.execute(
        text("UPDATE stations SET is_active = :is_active, updated_at = CURRENT_TIMESTAMP WHERE id = :id"),
        {"id": station_id, "is_active": is_active},
    )


# --- Components ----------------------------------------------------------------------------


def list_components(connection: Connection) -> list[dict[str, Any]]:
    """Lists every component, by line, station and code."""
    return _all(connection, f"SELECT {_COMPONENT_COLUMNS} FROM components ORDER BY line_id, station_id, code, id")


def get_component(connection: Connection, component_id: int) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_COMPONENT_COLUMNS} FROM components WHERE id = :id", {"id": component_id})


def get_component_by_code(connection: Connection, line_id: int, code: str) -> dict[str, Any] | None:
    """Fetches a component by code within its line (the same code may exist on other lines)."""
    return _one(
        connection,
        f"SELECT {_COMPONENT_COLUMNS} FROM components WHERE line_id = :line_id AND code = :code",
        {"line_id": line_id, "code": code},
    )


def insert_component(
    connection: Connection,
    line_id: int,
    station_id: int,
    code: str,
    name: str,
    component_type: str | None,
    manufacturer_model: str | None,
) -> int:
    """Inserts an active component and returns its id."""
    result = connection.execute(
        text(
            "INSERT INTO components (line_id, station_id, code, name, component_type, manufacturer_model) "
            "VALUES (:line_id, :station_id, :code, :name, :component_type, :manufacturer_model)"
        ),
        {
            "line_id": line_id,
            "station_id": station_id,
            "code": code,
            "name": name,
            "component_type": component_type,
            "manufacturer_model": manufacturer_model,
        },
    )
    return int(result.lastrowid)


def update_component(
    connection: Connection,
    component_id: int,
    name: str,
    component_type: str | None,
    manufacturer_model: str | None,
    is_active: bool,
) -> None:
    connection.execute(
        text(
            "UPDATE components SET name = :name, component_type = :component_type, "
            "manufacturer_model = :manufacturer_model, is_active = :is_active, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = :id"
        ),
        {
            "id": component_id,
            "name": name,
            "component_type": component_type,
            "manufacturer_model": manufacturer_model,
            "is_active": is_active,
        },
    )


# --- Models --------------------------------------------------------------------------------


def list_models(connection: Connection) -> list[dict[str, Any]]:
    return _all(connection, f"SELECT {_MODEL_COLUMNS} FROM product_models ORDER BY name, id")


def get_model(connection: Connection, model_id: int) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_MODEL_COLUMNS} FROM product_models WHERE id = :id", {"id": model_id})


def get_model_by_name(connection: Connection, name: str) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_MODEL_COLUMNS} FROM product_models WHERE name = :name", {"name": name})


def insert_model(connection: Connection, name: str) -> int:
    """Inserts an active model and returns its id."""
    return int(connection.execute(text("INSERT INTO product_models (name) VALUES (:name)"), {"name": name}).lastrowid)


def update_model(connection: Connection, model_id: int, name: str, is_active: bool) -> None:
    connection.execute(
        text("UPDATE product_models SET name = :name, is_active = :is_active, updated_at = CURRENT_TIMESTAMP WHERE id = :id"),
        {"id": model_id, "name": name, "is_active": is_active},
    )


# --- Variants ------------------------------------------------------------------------------


def list_variants(connection: Connection) -> list[dict[str, Any]]:
    """Lists every variant with the ids of the lines it is processed on (key line_ids)."""
    variants = _all(connection, f"SELECT {_VARIANT_COLUMNS} FROM model_variants ORDER BY code, id")
    lines_by_variant: dict[int, list[int]] = {}
    for variant_id, line_id in connection.execute(
        text("SELECT variant_id, line_id FROM line_variants ORDER BY variant_id, line_id")
    ):
        lines_by_variant.setdefault(variant_id, []).append(line_id)
    return [{**variant, "line_ids": lines_by_variant.get(variant["id"], [])} for variant in variants]


def get_variant(connection: Connection, variant_id: int) -> dict[str, Any] | None:
    """Fetches one variant with its line_ids."""
    variant = _one(connection, f"SELECT {_VARIANT_COLUMNS} FROM model_variants WHERE id = :id", {"id": variant_id})
    if variant is None:
        return None
    line_ids = connection.execute(
        text("SELECT line_id FROM line_variants WHERE variant_id = :id ORDER BY line_id"), {"id": variant_id}
    ).scalars()
    return {**variant, "line_ids": list(line_ids)}


def get_variant_by_code(connection: Connection, code: str) -> dict[str, Any] | None:
    return _one(connection, f"SELECT {_VARIANT_COLUMNS} FROM model_variants WHERE code = :code", {"code": code})


def insert_variant(connection: Connection, model_id: int, code: str) -> int:
    """Inserts an active variant and returns its id."""
    result = connection.execute(
        text("INSERT INTO model_variants (model_id, code) VALUES (:model_id, :code)"), {"model_id": model_id, "code": code}
    )
    return int(result.lastrowid)


def update_variant(connection: Connection, variant_id: int, model_id: int, is_active: bool) -> None:
    connection.execute(
        text(
            "UPDATE model_variants SET model_id = :model_id, is_active = :is_active, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = :id"
        ),
        {"id": variant_id, "model_id": model_id, "is_active": is_active},
    )


def set_variant_lines(connection: Connection, variant_id: int, line_ids: Sequence[int]) -> None:
    """Replaces the lines a variant is processed on.

    Args:
        connection: Open database connection.
        variant_id: The variant.
        line_ids: The new lines; an empty sequence removes every link.
    """
    connection.execute(text("DELETE FROM line_variants WHERE variant_id = :id"), {"id": variant_id})
    for line_id in line_ids:
        connection.execute(
            text("INSERT INTO line_variants (line_id, variant_id) VALUES (:line_id, :variant_id)"),
            {"line_id": line_id, "variant_id": variant_id},
        )
