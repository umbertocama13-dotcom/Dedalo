"""Import and export of the problems CSV file (format: app/services/problems_csv.py).

* A row without id creates a problem; a row with the id of a stored problem replaces it
  whole (texts, causes, solutions, flags). Problems missing from the file are left untouched.
* Created and changed problems become **drafts**: a bulk load is reviewed before the chat
  proposes it. A row equal to the stored problem changes nothing, not even its status.
* Flag columns come from the registry, inactive elements included (an export must be
  importable again); an inactive element cannot be flagged anew.
* Descriptions very similar to another problem are reported as warnings (embeddings, as the
  matching): the expert decides whether it is the same problem.

One error blocks the whole file. Error messages are in Italian because the expert reads them.
"""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import problems_repository
from app.repositories import registry_repository as registry
from app.schemas.imports import CsvImportReport, ImportIssue
from app.schemas.problems import CauseIn, ProblemIn, SolutionIn
from app.services import problem_service
from app.services.duplicate_check import find_near_duplicates
from app.services.embeddings.embedding_cache import EmbeddingCache
from app.services.problems_csv import (
    LABEL_SEPARATOR,
    FlagColumn,
    ProblemRow,
    build_flag_index,
    build_problems_csv,
    parse_problems_csv,
)
from app.services.registry_import_service import MAX_FILE_BYTES

_FLAG_KINDS = ("line", "component", "model", "variant")


def import_problems_csv(
    connection: Connection,
    data: bytes,
    imported_by: int,
    dry_run: bool,
    embedding_cache: EmbeddingCache | None = None,
    duplicate_threshold: float = 0.92,
) -> CsvImportReport:
    """Checks a problems CSV file and, unless it is a dry run, writes it.

    Args:
        connection: Open database connection with the request transaction.
        data: Raw file content.
        imported_by: Expert importing the file (author of new problems, history).
        dry_run: If True, only report what would change.
        embedding_cache: When given, near-duplicate descriptions are reported as warnings.
        duplicate_threshold: Cosine similarity from which two descriptions are flagged.

    Returns:
        The report; ``applied`` is True only when the file was written.

    Raises:
        HTTPException: 400 if the file is too large, or with the report as detail if it has
            errors and dry_run is False.
    """
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"File troppo grande: il massimo è {MAX_FILE_BYTES // 1_000_000} MB."
        )
    columns = flag_columns(connection, include_inactive=True)
    parsed = parse_problems_csv(data, build_flag_index(columns))
    errors = [ImportIssue(line=e.line, column=e.column, message=e.message) for e in parsed.errors]
    existing = {problem["id"]: problem for problem in problems_repository.list_problems(connection)}
    by_element = {(column.kind, column.id): column for column in columns}

    to_create: list[ProblemIn] = []
    to_update: list[tuple[int, ProblemIn]] = []
    unchanged = 0
    for row in parsed.rows:
        current = existing.get(row.id) if row.id is not None else None
        row_errors = _check_row(row, current, by_element)
        errors.extend(row_errors)
        if row_errors:
            continue
        problem = _problem_in(row)
        if current is None:
            to_create.append(problem)
        elif _same_content(problem, current):
            unchanged += 1
        else:
            to_update.append((current["id"], problem))

    warnings = _near_duplicates(parsed.rows, existing, embedding_cache, duplicate_threshold)
    errors.sort(key=lambda issue: issue.line)
    report = CsvImportReport(
        applied=False, to_create=len(to_create), to_update=len(to_update), unchanged=unchanged, errors=errors, warnings=warnings
    )
    if dry_run:
        return report
    if errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=report.model_dump())
    # Every write runs in the request transaction: if one fails, get_connection rolls back all of them.
    for problem in to_create:
        problem_service.create_problem(connection, problem, created_by=imported_by, operation="import")
    for problem_id, problem in to_update:
        problem_service.update_problem(connection, problem_id, problem, updated_by=imported_by, operation="import")
    return report.model_copy(update={"applied": True})


def export_problems_csv(connection: Connection) -> bytes:
    """Writes every problem, with a column for each active element and each flagged one.

    Returns:
        The CSV file content, importable again as it is.
    """
    problems = problems_repository.list_problems(connection)
    flagged = {(kind, element_id) for problem in problems for kind in _FLAG_KINDS for element_id in problem[f"{kind}_ids"]}
    columns = [column for column in flag_columns(connection, include_inactive=True) if column.is_active or (column.kind, column.id) in flagged]
    return build_problems_csv(problems, columns)


def template_problems_csv(connection: Connection) -> bytes:
    """Writes the empty template: the columns of every active element and one example row."""
    return build_problems_csv([], flag_columns(connection, include_inactive=False), template=True)


def flag_columns(connection: Connection, include_inactive: bool) -> list[FlagColumn]:
    """Builds the flag columns of the registry, in the order of the file.

    Lines by code, components by line, station position and code ("L01 – ST01 – R10"),
    models by name, variants by model and code ("Motore 4500 – M-4500").

    Args:
        connection: Open database connection.
        include_inactive: False keeps only active elements (and, for components and variants,
            those whose line, station or model are active too).

    Returns:
        The columns.
    """
    lines = {line["id"]: line for line in registry.list_lines(connection)}
    stations = {station["id"]: station for station in registry.list_stations(connection)}
    models = {model["id"]: model for model in registry.list_models(connection)}

    def keep(*elements: dict[str, Any]) -> bool:
        return include_inactive or all(element["is_active"] for element in elements)

    columns = [
        FlagColumn(kind="line", id=line["id"], label=line["code"], is_active=line["is_active"])
        for line in sorted(lines.values(), key=lambda item: item["code"].casefold())
        if keep(line)
    ]
    components = sorted(
        registry.list_components(connection),
        key=lambda c: (lines[c["line_id"]]["code"].casefold(), stations[c["station_id"]]["position"], stations[c["station_id"]]["code"].casefold(), c["code"].casefold()),
    )
    columns += [
        FlagColumn(
            kind="component",
            id=c["id"],
            label=LABEL_SEPARATOR.join((lines[c["line_id"]]["code"], stations[c["station_id"]]["code"], c["code"])),
            line_id=c["line_id"],
            is_active=c["is_active"],
        )
        for c in components
        if keep(c, lines[c["line_id"]], stations[c["station_id"]])
    ]
    columns += [
        FlagColumn(kind="model", id=model["id"], label=model["name"], is_active=model["is_active"])
        for model in models.values()
        if keep(model)
    ]
    variants = sorted(registry.list_variants(connection), key=lambda v: (models[v["model_id"]]["name"].casefold(), v["code"].casefold()))
    columns += [
        FlagColumn(
            kind="variant",
            id=v["id"],
            label=LABEL_SEPARATOR.join((models[v["model_id"]]["name"], v["code"])),
            is_active=v["is_active"],
        )
        for v in variants
        if keep(v, models[v["model_id"]])
    ]
    return columns


def _check_row(row: ProblemRow, current: dict[str, Any] | None, by_element: dict[tuple[str, int], FlagColumn]) -> list[ImportIssue]:
    """Checks what needs the stored data: the id exists, no inactive element is flagged anew."""
    if row.id is not None and current is None:
        return [ImportIssue(line=row.line, column="id problema", message=f"il problema {row.id} non esiste: lascia vuoto l'id per crearne uno nuovo.")]
    errors = []
    for kind in _FLAG_KINDS:
        already = set(current[f"{kind}_ids"]) if current else set()
        for element_id in getattr(row, f"{kind}_ids"):
            column = by_element[(kind, element_id)]
            if not column.is_active and element_id not in already:
                errors.append(ImportIssue(line=row.line, column=column.label, message="elemento disattivato: non si può mettere un nuovo flag."))
    return errors


def _problem_in(row: ProblemRow) -> ProblemIn:
    return ProblemIn(
        description=row.description,
        causes=[CauseIn(description=cause, solutions=[SolutionIn(description=text) for text in solutions]) for cause, solutions in row.causes],
        line_ids=row.line_ids,
        component_ids=row.component_ids,
        model_ids=row.model_ids,
        variant_ids=row.variant_ids,
        validation_status="draft",
    )


def _same_content(problem: ProblemIn, current: dict[str, Any]) -> bool:
    """Tells whether the file says exactly what is stored (texts, causes in order, flags in any order)."""
    causes = [(cause.description, [s.description for s in cause.solutions]) for cause in problem.causes]
    stored_causes = [(cause["description"], [s["description"] for s in cause["solutions"]]) for cause in current["causes"]]
    return (
        problem.description == current["description"]
        and causes == stored_causes
        and all(set(getattr(problem, f"{kind}_ids")) == set(current[f"{kind}_ids"]) for kind in _FLAG_KINDS)
    )


def _near_duplicates(
    rows: list[ProblemRow], existing: dict[int, dict[str, Any]], cache: EmbeddingCache | None, threshold: float
) -> list[ImportIssue]:
    """Reports descriptions very similar to another problem of the file or of the knowledge base."""
    if cache is None or not rows:
        return []
    file_ids = {row.id for row in rows if row.id is not None}
    # A row replacing problem N is not compared with the old text of N itself.
    others = [(problem_id, problem["description"]) for problem_id, problem in existing.items() if problem_id not in file_ids]
    found = find_near_duplicates(cache, [(row.line, row.description) for row in rows], others, threshold, existing_label="problem")
    return [
        ImportIssue(
            line=item.line,
            column="descrizione problema",
            message=(
                f"molto simile a «{item.similar_to}» ({_source(item.source)}, somiglianza {item.similarity:.2f}): "
                "se è lo stesso problema, aggiungi lì le cause invece di crearne un altro."
            ),
        )
        for item in found
    ]


def _source(source: str) -> str:
    kind, _, value = source.partition(":")
    return f"riga {value} del file" if kind == "file" else f"problema {value}"
