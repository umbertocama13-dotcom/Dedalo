"""Plant and line of this installation.

Each installation serves one production line. Plant and line are set once (first-start
setup, or the one-time screen of an installation created before they existed) and are
never changed from the interface or the API. The only way to correct them is the
developer-only PLANT_*/LINE_* variables of backend/.env, applied at startup by
``sync_from_settings``: the existing rows are updated in place, keeping their id, so
everything that refers to them (sessions, usage counters) stays valid.
"""

import logging
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.config import Settings
from app.repositories import assets_repository
from app.schemas.assets import AssetOut, InstallationIn, InstallationOut

logger = logging.getLogger(__name__)


def get_installation(connection: Connection) -> InstallationOut:
    """Returns plant and line of the installation.

    Args:
        connection: Open database connection.

    Returns:
        ``configured`` is True once the line exists.
    """
    line_row = _line(connection)
    if line_row is None:
        return InstallationOut(configured=False, plant=None, line=None)
    plant_row = assets_repository.get_asset(connection, line_row["parent_id"]) if line_row["parent_id"] else None
    return InstallationOut(
        configured=True,
        plant=AssetOut.model_validate(plant_row) if plant_row else None,
        line=AssetOut.model_validate(line_row),
    )


def set_installation(connection: Connection, data: InstallationIn) -> InstallationOut:
    """Creates plant and line, once.

    Args:
        connection: Open database connection with the request transaction.
        data: Codes and names of plant and line.

    Returns:
        The configured installation.

    Raises:
        HTTPException: 409 if the line is already set or a code is already used,
            400 if plant and line have the same code.
    """
    if _line(connection) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Plant and line are already set")
    if data.plant_code.casefold() == data.line_code.casefold():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plant and line need different codes")
    for code in (data.plant_code, data.line_code):
        if assets_repository.get_asset_by_code(connection, code) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Asset code {code} is already used")

    plant_id = assets_repository.insert_asset(connection, None, "plant", data.plant_code, data.plant_name)
    assets_repository.insert_asset(connection, plant_id, "line", data.line_code, data.line_name)
    logger.info("Installation set: plant %s, line %s", data.plant_code, data.line_code)
    return get_installation(connection)


def sync_from_settings(connection: Connection, settings: Settings) -> list[str]:
    """Applies the developer corrections of plant and line from the settings.

    Empty variables change nothing; so does a database without a line yet (the values
    are not used to create it: plant and line are always created by the setup). A code
    already used by another asset is not applied and is logged as an error.

    Args:
        connection: Open database connection; the caller commits.
        settings: Settings with PLANT_CODE, PLANT_NAME, LINE_CODE, LINE_NAME.

    Returns:
        A description of every change applied (also written to the log).
    """
    wanted = {
        "line": (settings.line_code.strip(), settings.line_name.strip()),
        "plant": (settings.plant_code.strip(), settings.plant_name.strip()),
    }
    if not any(code or name for code, name in wanted.values()):
        return []
    line_row = _line(connection)
    if line_row is None:
        logger.warning("PLANT_*/LINE_* are set but the installation has no line yet: nothing to correct")
        return []
    rows = {"line": line_row}
    if line_row["parent_id"]:
        rows["plant"] = assets_repository.get_asset(connection, line_row["parent_id"])

    changes: list[str] = []
    for kind, (code, name) in wanted.items():
        row = rows.get(kind)
        if row is None:
            continue
        new_code = code or row["code"]
        new_name = name or row["name"]
        if (new_code, new_name) == (row["code"], row["name"]):
            continue
        owner = assets_repository.get_asset_by_code(connection, new_code)
        if owner is not None and owner["id"] != row["id"]:
            logger.error("%s code %s from the settings is already used by another asset: not applied", kind, new_code)
            continue
        assets_repository.update_asset(connection, row["id"], row["parent_id"], new_code, new_name, row["is_active"])
        change = f"{kind} {row['code']} ({row['name']}) -> {new_code} ({new_name})"
        logger.info("Installation corrected from the settings: %s", change)
        changes.append(change)
    return changes


def _line(connection: Connection) -> dict[str, Any] | None:
    """Returns the line of the installation, or None if it is not set yet."""
    lines = assets_repository.list_assets_of_type(connection, "line")
    return lines[0] if lines else None
