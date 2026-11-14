"""Data access for diagnostics_history: one copy of a diagnostic per change."""

from typing import Any

from sqlalchemy import Connection, text

_COPIED_COLUMNS = (
    "symptom_description, affected_component, probable_cause, recommended_solution, "
    "family_id, cycle_phase_id, component_id, validation_status"
)


def record(connection: Connection, diagnostic_id: int, operation: str, changed_by: int | None) -> None:
    """Copies the current state of a diagnostic into the history.

    Called after a create/update/validate/import, and before a delete (so the copy is
    the last state the diagnostic had).

    Args:
        connection: Open database connection, in the transaction of the change.
        diagnostic_id: Diagnostic to copy.
        operation: create, update, validate, import or delete.
        changed_by: Expert making the change.
    """
    connection.execute(
        text(
            f"INSERT INTO diagnostics_history (diagnostic_id, operation, changed_by, {_COPIED_COLUMNS}) "
            f"SELECT id, :operation, :changed_by, {_COPIED_COLUMNS} FROM diagnostics WHERE id = :diagnostic_id"
        ),
        {"diagnostic_id": diagnostic_id, "operation": operation, "changed_by": changed_by},
    )


def list_history(connection: Connection, diagnostic_id: int) -> list[dict[str, Any]]:
    """Lists the history of a diagnostic, oldest first, with the name of who changed it.

    Args:
        connection: Open database connection.
        diagnostic_id: Diagnostic whose history is requested (it may no longer exist).

    Returns:
        History rows as dicts.
    """
    rows = connection.execute(
        text(
            f"SELECT h.id, h.diagnostic_id, h.operation, h.changed_by, u.username AS changed_by_username, h.changed_at, "
            f"       {', '.join('h.' + column.strip() for column in _COPIED_COLUMNS.split(','))} "
            "FROM diagnostics_history h LEFT JOIN users u ON u.id = h.changed_by "
            "WHERE h.diagnostic_id = :diagnostic_id ORDER BY h.id"
        ),
        {"diagnostic_id": diagnostic_id},
    ).mappings().all()
    return [dict(row) for row in rows]
