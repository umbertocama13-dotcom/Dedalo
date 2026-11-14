"""Product families and cycle phases: reading for everyone, writing for experts.

Deleting something in use answers 409: the foreign keys would refuse it anyway.
"""

from fastapi import APIRouter, status

from app.dependencies import CurrentUser, DbConnection, ExpertUser
from app.schemas.catalog import FamilyIn, FamilyOut, PhaseIn, PhaseOut
from app.schemas.common import MessageResponse
from app.services import catalog_service

router = APIRouter(prefix="/families", tags=["catalog"])


@router.get("", response_model=list[FamilyOut])
def list_families(_: CurrentUser, connection: DbConnection) -> list[FamilyOut]:
    """Lists the product families."""
    return catalog_service.list_families(connection)


@router.get("/{family_id}/phases", response_model=list[PhaseOut])
def list_phases(family_id: int, _: CurrentUser, connection: DbConnection) -> list[PhaseOut]:
    """Lists the cycle phases of a product family."""
    return catalog_service.list_phases(connection, family_id)


@router.post("", response_model=FamilyOut, status_code=status.HTTP_201_CREATED)
def create_family(body: FamilyIn, _: ExpertUser, connection: DbConnection) -> FamilyOut:
    """Creates a product family (expert only)."""
    return catalog_service.create_family(connection, body)


@router.put("/{family_id}", response_model=FamilyOut)
def update_family(family_id: int, body: FamilyIn, _: ExpertUser, connection: DbConnection) -> FamilyOut:
    """Renames a family or changes its description (expert only)."""
    return catalog_service.update_family(connection, family_id, body)


@router.delete("/{family_id}", response_model=MessageResponse)
def delete_family(family_id: int, _: ExpertUser, connection: DbConnection) -> MessageResponse:
    """Deletes a family not in use (expert only; 409 if in use)."""
    catalog_service.delete_family(connection, family_id)
    return MessageResponse(message="Family deleted")


@router.post("/{family_id}/phases", response_model=PhaseOut, status_code=status.HTTP_201_CREATED)
def create_phase(family_id: int, body: PhaseIn, _: ExpertUser, connection: DbConnection) -> PhaseOut:
    """Adds a phase to a family (expert only)."""
    return catalog_service.create_phase(connection, family_id, body)


@router.put("/{family_id}/phases/{phase_id}", response_model=PhaseOut)
def update_phase(family_id: int, phase_id: int, body: PhaseIn, _: ExpertUser, connection: DbConnection) -> PhaseOut:
    """Renumbers or renames a phase (expert only)."""
    return catalog_service.update_phase(connection, family_id, phase_id, body)


@router.delete("/{family_id}/phases/{phase_id}", response_model=MessageResponse)
def delete_phase(family_id: int, phase_id: int, _: ExpertUser, connection: DbConnection) -> MessageResponse:
    """Deletes a phase not in use (expert only; 409 if in use)."""
    catalog_service.delete_phase(connection, family_id, phase_id)
    return MessageResponse(message="Phase deleted")
