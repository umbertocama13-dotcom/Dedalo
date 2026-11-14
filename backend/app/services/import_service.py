"""CSV import of diagnostics: preview or all-or-nothing apply.

Rows with an id update that diagnostic, rows without id create a new one, and
diagnostics missing from the file are left untouched: a CSV never deletes anything.
Imported rows are drafts unless the file says "validated" (validation_status column):
a bulk load must be reviewed before the chat proposes it. Every written row leaves an
"import" entry in the history.
Error messages are in Italian because the expert reads them directly.
"""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import catalog_repository, components_repository, diagnostics_repository, history_repository
from app.schemas.knowledge_base import ImportReport, ImportRowError, ImportRowWarning
from app.services.csv_service import CsvRow, parse_diagnostics_csv
from app.services.duplicate_check import find_near_duplicates
from app.services.embeddings.embedding_cache import EmbeddingCache

MAX_FILE_BYTES = 2_000_000

_EDITABLE_FIELDS = (
    "symptom_description",
    "affected_component",
    "probable_cause",
    "recommended_solution",
    "family_id",
    "cycle_phase_id",
    "component_id",
    "validation_status",
)


def import_diagnostics_csv(
    connection: Connection,
    data: bytes,
    created_by: int,
    dry_run: bool,
    embedding_cache: EmbeddingCache | None = None,
    duplicate_threshold: float = 0.92,
) -> ImportReport:
    """Validates a CSV file and, unless it is a dry run, writes it.

    Args:
        connection: Open database connection with the request transaction.
        data: Raw CSV file content.
        created_by: Id of the expert importing the file, stored on new rows.
        dry_run: If True, only report what would change.
        embedding_cache: When given, near-duplicate symptoms are reported as warnings
            (the setup's sample data passes None: nothing to check there).
        duplicate_threshold: Cosine similarity from which two symptoms are flagged.

    Returns:
        The report. ``applied`` is True only when the rows were written.

    Raises:
        HTTPException: 400 if the file is larger than MAX_FILE_BYTES, or with the report
            as detail if the file has errors and dry_run is False.
    """
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File troppo grande: il massimo è {MAX_FILE_BYTES // 1_000_000} MB.",
        )
    parsed = parse_diagnostics_csv(data)
    errors = [ImportRowError(line=error.line, column=error.column, message=error.message) for error in parsed.errors]

    families = {row["family_name"].casefold(): row for row in catalog_repository.list_families(connection)}
    phases = {(row["family_id"], row["phase_number"]): row for row in catalog_repository.list_all_phases(connection)}
    existing = {row["id"]: row for row in diagnostics_repository.list_diagnostics(connection)}
    # Codes compare ignoring case, as the database does; inactive components cannot be linked.
    components = {row["code"].casefold(): row for row in components_repository.list_components(connection)}

    to_create: list[dict[str, Any]] = []
    to_update: list[tuple[int, dict[str, Any]]] = []
    unchanged = 0
    for row in parsed.rows:
        fields, row_errors = _resolve(row, families, phases, existing, components, parsed.has_component_column)
        errors.extend(row_errors)
        if fields is None:
            continue
        if row.id is None:
            to_create.append(fields)
        elif any(existing[row.id][name] != value for name, value in fields.items()):
            to_update.append((row.id, fields))
        else:
            unchanged += 1

    errors.sort(key=lambda error: error.line)
    warnings: list[ImportRowWarning] = []
    if embedding_cache is not None:
        file_ids = {row.id for row in parsed.rows if row.id is not None}
        # A row updating diagnostic N is not compared with the old text of N itself.
        others = [(diagnostic_id, row["symptom_description"]) for diagnostic_id, row in existing.items() if diagnostic_id not in file_ids]
        file_rows = [(row.line, row.symptom_description) for row in parsed.rows]
        warnings = [
            ImportRowWarning(line=item.line, symptom=item.symptom, similar_to=item.similar_to, source=item.source, similarity=item.similarity)
            for item in find_near_duplicates(embedding_cache, file_rows, others, duplicate_threshold)
        ]
    report = ImportReport(
        applied=False,
        to_create=len(to_create),
        to_update=len(to_update),
        unchanged=unchanged,
        errors=errors,
        warnings=warnings,
    )
    if dry_run:
        return report
    if errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=report.model_dump())

    # Every write runs in the request transaction: if one fails, get_connection rolls back all of them.
    for fields in to_create:
        new_id = diagnostics_repository.insert_diagnostic(connection, **fields, created_by=created_by)
        history_repository.record(connection, new_id, "import", created_by)
    for diagnostic_id, fields in to_update:
        diagnostics_repository.update_diagnostic(connection, diagnostic_id, **fields, updated_by=created_by)
        history_repository.record(connection, diagnostic_id, "import", created_by)
    return report.model_copy(update={"applied": True})


def _resolve(
    row: CsvRow,
    families: dict[str, dict[str, Any]],
    phases: dict[tuple[int, int], dict[str, Any]],
    existing: dict[int, dict[str, Any]],
    components: dict[str, dict[str, Any]],
    has_component_column: bool,
) -> tuple[dict[str, Any] | None, list[ImportRowError]]:
    """Turns a parsed row into database fields, checking names and ids.

    Args:
        row: Row already validated by the CSV parser.
        families: Families by casefolded name (names are unique case-insensitively in MySQL).
        phases: Phases by (family id, phase number).
        existing: Current diagnostics by id.
        components: Registered components by casefolded code.
        has_component_column: False for a file without component_code (written before
            it existed): an updated row then keeps its current component link.

    Returns:
        The fields to write (None if the row has errors) and the errors of the row.
    """
    errors = []
    family_id = cycle_phase_id = None

    if row.family_name is not None:
        family = families.get(row.family_name.casefold())
        if family is None:
            valid_names = ", ".join(sorted(f"«{item['family_name']}»" for item in families.values())) or "nessuna"
            errors.append(
                ImportRowError(
                    line=row.line,
                    column="family_name",
                    message=f"famiglia «{row.family_name}» inesistente. Famiglie valide: {valid_names}.",
                )
            )
        else:
            family_id = family["id"]
            if row.phase_number is not None:
                phase = phases.get((family_id, row.phase_number))
                if phase is None:
                    errors.append(
                        ImportRowError(
                            line=row.line,
                            column="phase_number",
                            message=f"la famiglia «{family['family_name']}» non ha una fase numero {row.phase_number}.",
                        )
                    )
                else:
                    cycle_phase_id = phase["id"]

    component_id = None
    if row.component_code is not None:
        component = components.get(row.component_code.casefold())
        if component is None:
            errors.append(
                ImportRowError(
                    line=row.line,
                    column="component_code",
                    message=f"componente «{row.component_code}» inesistente: controlla il codice nella pagina Impianti "
                    "oppure lascia la cella vuota.",
                )
            )
        elif not component["is_active"]:
            errors.append(
                ImportRowError(
                    line=row.line,
                    column="component_code",
                    message=f"il componente «{row.component_code}» è disattivato: non si possono collegarvi diagnosi.",
                )
            )
        else:
            component_id = component["id"]

    if row.id is not None and row.id not in existing:
        errors.append(
            ImportRowError(
                line=row.line,
                column="id",
                message=f"l'id {row.id} non esiste: lascia la cella vuota per creare una nuova riga.",
            )
        )

    if errors:
        return None, errors
    if not has_component_column and row.id is not None:
        # The file says nothing about components: keep the link instead of clearing it.
        component_id = existing[row.id]["component_id"]
    values = {
        "symptom_description": row.symptom_description,
        "affected_component": row.affected_component,
        "probable_cause": row.probable_cause,
        "recommended_solution": row.recommended_solution,
        "family_id": family_id,
        "cycle_phase_id": cycle_phase_id,
        "component_id": component_id,
        "validation_status": row.validation_status or "draft",
    }
    return {name: values[name] for name in _EDITABLE_FIELDS}, []
