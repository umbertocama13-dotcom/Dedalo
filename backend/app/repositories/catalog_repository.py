from typing import Any

from sqlalchemy import Connection, text


def list_families(connection: Connection) -> list[dict[str, Any]]:
    """Lists all product families ordered by name.

    Args:
        connection: Open database connection.

    Returns:
        Family rows as dicts.
    """
    rows = connection.execute(
        text("SELECT id, family_name, description FROM product_families ORDER BY family_name")
    ).mappings().all()
    return [dict(row) for row in rows]


def get_family(connection: Connection, family_id: int) -> dict[str, Any] | None:
    """Fetches a single product family.

    Args:
        connection: Open database connection.
        family_id: Primary key of the family.

    Returns:
        The family row as a dict, or None if it does not exist.
    """
    row = connection.execute(
        text("SELECT id, family_name, description FROM product_families WHERE id = :family_id"),
        {"family_id": family_id},
    ).mappings().first()
    return dict(row) if row else None


def list_phases(connection: Connection, family_id: int) -> list[dict[str, Any]]:
    """Lists the cycle phases of a family in execution order.

    Args:
        connection: Open database connection.
        family_id: Family whose phases are requested.

    Returns:
        Phase rows as dicts, ordered by phase_number.
    """
    rows = connection.execute(
        text(
            "SELECT id, family_id, phase_number, phase_name FROM cycle_phases "
            "WHERE family_id = :family_id ORDER BY phase_number"
        ),
        {"family_id": family_id},
    ).mappings().all()
    return [dict(row) for row in rows]


def list_all_phases(connection: Connection) -> list[dict[str, Any]]:
    """Lists the phases of every family, e.g. to resolve a whole CSV file with one query.

    Args:
        connection: Open database connection.

    Returns:
        Phase rows as dicts, ordered by family and phase number.
    """
    rows = connection.execute(
        text("SELECT id, family_id, phase_number, phase_name FROM cycle_phases ORDER BY family_id, phase_number")
    ).mappings().all()
    return [dict(row) for row in rows]


def get_phase(connection: Connection, phase_id: int) -> dict[str, Any] | None:
    """Fetches a single cycle phase, including the family it belongs to.

    Args:
        connection: Open database connection.
        phase_id: Primary key of the phase.

    Returns:
        The phase row as a dict, or None if it does not exist.
    """
    row = connection.execute(
        text("SELECT id, family_id, phase_number, phase_name FROM cycle_phases WHERE id = :phase_id"),
        {"phase_id": phase_id},
    ).mappings().first()
    return dict(row) if row else None


def get_family_by_name(connection: Connection, family_name: str) -> dict[str, Any] | None:
    """Fetches a family by name, ignoring case (column collation on both backends)."""
    row = connection.execute(
        text("SELECT id, family_name, description FROM product_families WHERE family_name = :name"), {"name": family_name}
    ).mappings().first()
    return dict(row) if row else None


def insert_family(connection: Connection, family_name: str, description: str | None) -> int:
    """Inserts a product family and returns its id."""
    result = connection.execute(
        text("INSERT INTO product_families (family_name, description) VALUES (:name, :description)"),
        {"name": family_name, "description": description},
    )
    return int(result.lastrowid)


def update_family(connection: Connection, family_id: int, family_name: str, description: str | None) -> None:
    """Replaces name and description of a family."""
    connection.execute(
        text("UPDATE product_families SET family_name = :name, description = :description WHERE id = :family_id"),
        {"family_id": family_id, "name": family_name, "description": description},
    )


def delete_family(connection: Connection, family_id: int) -> None:
    """Deletes a family (the caller checked it is not referenced)."""
    connection.execute(text("DELETE FROM product_families WHERE id = :family_id"), {"family_id": family_id})


def count_family_references(connection: Connection, family_id: int) -> int:
    """Counts phases, diagnostics and logged sessions that refer to a family."""
    return int(
        connection.execute(
            text(
                "SELECT (SELECT COUNT(*) FROM cycle_phases WHERE family_id = :id) "
                "     + (SELECT COUNT(*) FROM diagnostics WHERE family_id = :id) "
                "     + (SELECT COUNT(*) FROM diagnosis_sessions WHERE family_id = :id)"
            ),
            {"id": family_id},
        ).scalar_one()
    )


def get_phase_by_number(connection: Connection, family_id: int, phase_number: int) -> dict[str, Any] | None:
    """Fetches the phase of a family with a given number."""
    row = connection.execute(
        text(
            "SELECT id, family_id, phase_number, phase_name FROM cycle_phases "
            "WHERE family_id = :family_id AND phase_number = :phase_number"
        ),
        {"family_id": family_id, "phase_number": phase_number},
    ).mappings().first()
    return dict(row) if row else None


def insert_phase(connection: Connection, family_id: int, phase_number: int, phase_name: str) -> int:
    """Inserts a cycle phase and returns its id."""
    result = connection.execute(
        text("INSERT INTO cycle_phases (family_id, phase_number, phase_name) VALUES (:family_id, :number, :name)"),
        {"family_id": family_id, "number": phase_number, "name": phase_name},
    )
    return int(result.lastrowid)


def update_phase(connection: Connection, phase_id: int, phase_number: int, phase_name: str) -> None:
    """Replaces number and name of a phase (it never moves to another family)."""
    connection.execute(
        text("UPDATE cycle_phases SET phase_number = :number, phase_name = :name WHERE id = :phase_id"),
        {"phase_id": phase_id, "number": phase_number, "name": phase_name},
    )


def delete_phase(connection: Connection, phase_id: int) -> None:
    """Deletes a phase (the caller checked it is not referenced)."""
    connection.execute(text("DELETE FROM cycle_phases WHERE id = :phase_id"), {"phase_id": phase_id})


def count_phase_references(connection: Connection, phase_id: int) -> int:
    """Counts diagnostics and logged sessions that refer to a phase."""
    return int(
        connection.execute(
            text(
                "SELECT (SELECT COUNT(*) FROM diagnostics WHERE cycle_phase_id = :id) "
                "     + (SELECT COUNT(*) FROM diagnosis_sessions WHERE cycle_phase_id = :id)"
            ),
            {"id": phase_id},
        ).scalar_one()
    )
