"""Knowledge base management: diagnostics CRUD and CSV export.

Status codes: 404 for a diagnostic in the path, or a referenced family/phase, that
does not exist; 400 for an incoherent scope (phase without family or of another family).
"""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import catalog_repository, diagnostics_repository, history_repository
from app.schemas.knowledge_base import DiagnosticIn, DiagnosticOut, HistoryEntryOut
from app.services import consultation_log_service, csv_service
from app.services.catalog_service import validate_family_phase
from app.services.component_service import validate_diagnostic_component


def list_diagnostics(
    connection: Connection,
    family_id: int | None = None,
    cycle_phase_id: int | None = None,
    search: str | None = None,
    validation_status: str | None = None,
) -> list[DiagnosticOut]:
    """Lists diagnostics, optionally filtered.

    Args:
        connection: Open database connection.
        family_id: Only rows scoped to this family.
        cycle_phase_id: Only rows scoped to this phase.
        search: Substring searched in symptom, component, cause and solution.
        validation_status: Only "draft" (to validate) or only "validated" rows.

    Returns:
        The diagnostics ordered by id.
    """
    rows = diagnostics_repository.list_diagnostics(connection, family_id, cycle_phase_id, search, validation_status)
    return [DiagnosticOut.model_validate(row) for row in rows]


def get_diagnostic(connection: Connection, diagnostic_id: int) -> DiagnosticOut:
    """Fetches one diagnostic.

    Args:
        connection: Open database connection.
        diagnostic_id: Id of the diagnostic.

    Returns:
        The diagnostic.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    row = diagnostics_repository.get_diagnostic(connection, diagnostic_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnostic not found")
    return DiagnosticOut.model_validate(row)


def create_diagnostic(
    connection: Connection, data: DiagnosticIn, created_by: int, source_conversation_id: str | None = None
) -> DiagnosticOut:
    """Creates a diagnostic, optionally from a logged search that is then deleted.

    With ``source_conversation_id`` the logged session is folded into the usage counters
    and deleted in the same transaction as the creation: if one fails, neither happens.

    Args:
        connection: Open database connection.
        data: Validated diagnostic fields.
        created_by: Id of the expert creating it.
        source_conversation_id: Logged conversation the diagnostic was written from.

    Returns:
        The stored diagnostic, including generated id, names and timestamps.

    Raises:
        HTTPException: 404 if family, phase, component or source conversation do not exist,
            400 if the phase is not part of the family or the component is deactivated.
    """
    if source_conversation_id is not None:
        # Checked first, so a wrong id fails before anything is written.
        consultation_log_service.get_session(connection, source_conversation_id)
    validate_family_phase(connection, data.family_id, data.cycle_phase_id)
    validate_diagnostic_component(connection, data.component_id)
    new_id = diagnostics_repository.insert_diagnostic(connection, **data.model_dump(), created_by=created_by)
    history_repository.record(connection, new_id, "create", created_by)
    if source_conversation_id is not None:
        consultation_log_service.discard_session(connection, source_conversation_id)
    return get_diagnostic(connection, new_id)


def update_diagnostic(
    connection: Connection, diagnostic_id: int, data: DiagnosticIn, updated_by: int | None = None
) -> DiagnosticOut:
    """Replaces the fields of a diagnostic, its validation status included.

    Args:
        connection: Open database connection.
        diagnostic_id: Id of the diagnostic.
        data: New validated fields.
        updated_by: Expert making the change (stored on the row and in the history).

    Returns:
        The updated diagnostic.

    Raises:
        HTTPException: 404 if the diagnostic, family or phase do not exist,
            400 if the phase is not part of the family.
    """
    get_diagnostic(connection, diagnostic_id)
    validate_family_phase(connection, data.family_id, data.cycle_phase_id)
    validate_diagnostic_component(connection, data.component_id)
    diagnostics_repository.update_diagnostic(connection, diagnostic_id, **data.model_dump(), updated_by=updated_by)
    history_repository.record(connection, diagnostic_id, "update", updated_by)
    return get_diagnostic(connection, diagnostic_id)


def validate_diagnostic(connection: Connection, diagnostic_id: int, validated_by: int) -> DiagnosticOut:
    """Marks a diagnostic as validated, so the chat proposes it. Any expert can do it.

    Validating an already validated diagnostic changes nothing and writes no history.

    Args:
        connection: Open database connection.
        diagnostic_id: Id of the diagnostic.
        validated_by: Expert validating it.

    Returns:
        The validated diagnostic.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    current = get_diagnostic(connection, diagnostic_id)
    if current.validation_status == "validated":
        return current
    diagnostics_repository.set_validation_status(connection, diagnostic_id, "validated", validated_by)
    history_repository.record(connection, diagnostic_id, "validate", validated_by)
    return get_diagnostic(connection, diagnostic_id)


def get_history(connection: Connection, diagnostic_id: int) -> list[HistoryEntryOut]:
    """Returns the history of a diagnostic, also after it was deleted.

    Args:
        connection: Open database connection.
        diagnostic_id: Id of the diagnostic.

    Returns:
        The history entries, oldest first.

    Raises:
        HTTPException: 404 if the diagnostic has neither a row nor any history.
    """
    entries = history_repository.list_history(connection, diagnostic_id)
    if not entries:
        get_diagnostic(connection, diagnostic_id)
    return [HistoryEntryOut.model_validate(entry) for entry in entries]


def delete_diagnostic(connection: Connection, diagnostic_id: int, deleted_by: int | None = None) -> None:
    """Deletes a diagnostic, keeping a copy of its last state in the history.

    Args:
        connection: Open database connection.
        diagnostic_id: Id of the diagnostic.
        deleted_by: Expert deleting it.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    # Copied first: after the delete there is nothing left to copy. Rolled back with the
    # request transaction if the delete fails.
    history_repository.record(connection, diagnostic_id, "delete", deleted_by)
    if not diagnostics_repository.delete_diagnostic(connection, diagnostic_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagnostic not found")


def export_csv(connection: Connection) -> bytes:
    """Exports every diagnostic in the CSV format accepted by the import.

    Args:
        connection: Open database connection.

    Returns:
        The CSV file content.
    """
    return csv_service.export_diagnostics_csv(diagnostics_repository.list_diagnostics(connection))


def template_csv(connection: Connection) -> bytes:
    """Builds a CSV template with one example row for each scope.

    The examples use a real family and phase of the database when there is one, so
    the template can be imported as it is to try the procedure.

    Args:
        connection: Open database connection.

    Returns:
        The CSV file content.
    """
    rows: list[dict[str, Any]] = [
        {
            "symptom_description": "Esempio: la macchina non si avvia",
            "affected_component": "Circuito di sicurezza",
            "probable_cause": "Esempio di causa valida per tutte le famiglie.",
            "recommended_solution": "Esempio di soluzione valida per tutte le famiglie.",
        }
    ]
    families = catalog_repository.list_families(connection)
    if families:
        family = families[0]
        rows.append(
            {
                "family_name": family["family_name"],
                "symptom_description": "Esempio: la cella non completa il ciclo",
                "affected_component": "Nastro trasportatore",
                "probable_cause": "Esempio di causa valida per tutta la famiglia.",
                "recommended_solution": "Esempio di soluzione valida per tutta la famiglia.",
            }
        )
        phases = catalog_repository.list_phases(connection, family["id"])
        if phases:
            rows.append(
                {
                    "family_name": family["family_name"],
                    "phase_number": phases[0]["phase_number"],
                    "phase_name": phases[0]["phase_name"],
                    "symptom_description": "Esempio: il pezzo non viene caricato",
                    "affected_component": "Sensore presenza pezzo",
                    "probable_cause": "Esempio di causa valida solo in questa fase.",
                    "recommended_solution": "Esempio di soluzione valida solo in questa fase.",
                }
            )
    return csv_service.export_diagnostics_csv(rows)
