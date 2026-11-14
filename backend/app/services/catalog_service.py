from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import catalog_repository
from app.schemas.catalog import FamilyIn, FamilyOut, PhaseIn, PhaseOut


def list_families(connection: Connection) -> list[FamilyOut]:
    """Lists all product families.

    Args:
        connection: Open database connection.

    Returns:
        The product families ordered by name.
    """
    return [FamilyOut.model_validate(row) for row in catalog_repository.list_families(connection)]


def list_phases(connection: Connection, family_id: int) -> list[PhaseOut]:
    """Lists the cycle phases of a product family.

    Args:
        connection: Open database connection.
        family_id: Family whose phases are requested.

    Returns:
        The phases in cycle order.

    Raises:
        HTTPException: 404 if the family does not exist.
    """
    _ensure_family_exists(connection, family_id)
    return [PhaseOut.model_validate(row) for row in catalog_repository.list_phases(connection, family_id)]


def create_family(connection: Connection, data: FamilyIn) -> FamilyOut:
    """Creates a product family.

    Raises:
        HTTPException: 409 if the name is already used (ignoring case).
    """
    _ensure_family_name_free(connection, data.family_name, family_id=None)
    new_id = catalog_repository.insert_family(connection, data.family_name, data.description or None)
    return FamilyOut.model_validate(catalog_repository.get_family(connection, new_id))


def update_family(connection: Connection, family_id: int, data: FamilyIn) -> FamilyOut:
    """Renames a family or changes its description.

    Raises:
        HTTPException: 404 if it does not exist, 409 if the name is used by another family.
    """
    _ensure_family_exists(connection, family_id)
    _ensure_family_name_free(connection, data.family_name, family_id=family_id)
    catalog_repository.update_family(connection, family_id, data.family_name, data.description or None)
    return FamilyOut.model_validate(catalog_repository.get_family(connection, family_id))


def delete_family(connection: Connection, family_id: int) -> None:
    """Deletes a family that nothing refers to.

    Raises:
        HTTPException: 404 if it does not exist, 409 if phases, diagnostics or logged
            sessions still refer to it (the foreign keys would refuse it anyway).
    """
    _ensure_family_exists(connection, family_id)
    if catalog_repository.count_family_references(connection, family_id) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The family is in use (phases, diagnostics or logged searches): it cannot be deleted",
        )
    catalog_repository.delete_family(connection, family_id)


def create_phase(connection: Connection, family_id: int, data: PhaseIn) -> PhaseOut:
    """Adds a phase to a family.

    Raises:
        HTTPException: 404 if the family does not exist, 409 if the number is already used in it.
    """
    _ensure_family_exists(connection, family_id)
    _ensure_phase_number_free(connection, family_id, data.phase_number, phase_id=None)
    new_id = catalog_repository.insert_phase(connection, family_id, data.phase_number, data.phase_name)
    return PhaseOut.model_validate(catalog_repository.get_phase(connection, new_id))


def update_phase(connection: Connection, family_id: int, phase_id: int, data: PhaseIn) -> PhaseOut:
    """Renumbers or renames a phase.

    Raises:
        HTTPException: 404 if family or phase do not exist (or the phase is of another
            family), 409 if the number is used by another phase of the family.
    """
    _require_phase(connection, family_id, phase_id)
    _ensure_phase_number_free(connection, family_id, data.phase_number, phase_id=phase_id)
    catalog_repository.update_phase(connection, phase_id, data.phase_number, data.phase_name)
    return PhaseOut.model_validate(catalog_repository.get_phase(connection, phase_id))


def delete_phase(connection: Connection, family_id: int, phase_id: int) -> None:
    """Deletes a phase that nothing refers to.

    Raises:
        HTTPException: 404 if it does not exist, 409 if diagnostics or logged sessions refer to it.
    """
    _require_phase(connection, family_id, phase_id)
    if catalog_repository.count_phase_references(connection, phase_id) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The phase is in use (diagnostics or logged searches): it cannot be deleted",
        )
    catalog_repository.delete_phase(connection, phase_id)


def _ensure_family_name_free(connection: Connection, family_name: str, family_id: int | None) -> None:
    existing = catalog_repository.get_family_by_name(connection, family_name)
    if existing is not None and existing["id"] != family_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A family with this name already exists")


def _ensure_phase_number_free(connection: Connection, family_id: int, phase_number: int, phase_id: int | None) -> None:
    existing = catalog_repository.get_phase_by_number(connection, family_id, phase_number)
    if existing is not None and existing["id"] != phase_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The family already has a phase with this number")


def _require_phase(connection: Connection, family_id: int, phase_id: int) -> None:
    _ensure_family_exists(connection, family_id)
    phase = catalog_repository.get_phase(connection, phase_id)
    if phase is None or phase["family_id"] != family_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cycle phase not found")


def validate_family_phase(connection: Connection, family_id: int | None, cycle_phase_id: int | None) -> None:
    """Checks an optional family/phase context.

    Both may be None (every family). A phase needs its family, and must belong to it.

    Args:
        connection: Open database connection.
        family_id: Selected product family, or None.
        cycle_phase_id: Selected cycle phase, or None.

    Raises:
        HTTPException: 404 if the family or the phase does not exist,
            400 if a phase is given without family or belongs to a different family.
    """
    if family_id is None:
        if cycle_phase_id is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="A cycle phase requires its product family"
            )
        return

    _ensure_family_exists(connection, family_id)
    if cycle_phase_id is None:
        return
    phase = catalog_repository.get_phase(connection, cycle_phase_id)
    if phase is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cycle phase not found")
    if phase["family_id"] != family_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cycle phase does not belong to the selected product family",
        )


def _ensure_family_exists(connection: Connection, family_id: int) -> None:
    """Raises 404 if the product family does not exist.

    Args:
        connection: Open database connection.
        family_id: Family to check.

    Raises:
        HTTPException: 404 if the family does not exist.
    """
    if catalog_repository.get_family(connection, family_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product family not found")
