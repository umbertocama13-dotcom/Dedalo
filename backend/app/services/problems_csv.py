"""The problems CSV file: reading and checking it (without database) and writing it.

    id problema;descrizione problema;Causa 1;Soluzione 11;Soluzione 12;Causa 2;Soluzione 21;L01;L02;L01 – ST01 – R10;Motore 4500;Motore 4500 – M-4500

* **Causes and solutions are read by position**: every "Soluzione..." column belongs to the
  nearest "Causa..." column on its left, whatever their names, so the number of causes and
  solutions is free.
* **The other columns are flags**, recognized against the registry (index built by
  build_flag_index): ``L01`` = line, ``L01 – ST01 – R10`` = component, ``Motore 4500`` =
  model (all its variants), ``Motore 4500 – M-4500`` = variant. Case, spaces and the kind of
  dash do not matter. A column that does not match the registry stops the check: the
  registry wins. Cells: 1 = flagged, 0 or empty = not; a missing column = 0.

Checks done here need no database except the index: header, ids, texts, causes without
solutions and solutions without cause, flag values, components flagged without their line.
Whether an id exists and whether an element is active are checked by problem_import_service.
Error messages are in Italian because the expert reads them directly.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from app.schemas.problems import MAX_PROBLEM_LENGTH, MAX_TEXT_LENGTH
from app.services.csv_service import CsvError, export_rows_csv, read_csv_table

ID_COLUMN = "id problema"
DESCRIPTION_COLUMN = "descrizione problema"
# Dash between the parts of a component or variant column. A plain hyphen counts only with
# spaces around it: codes such as "M-4500" contain one.
_PART_SEPARATOR = re.compile(r"\s*[–—]\s*|\s+-\s+")
LABEL_SEPARATOR = " – "
# Template: room for the robot example of the requirements (3 causes, up to 3 solutions).
TEMPLATE_CAUSES = 3
TEMPLATE_SOLUTIONS = 3

FlagKind = Literal["line", "component", "model", "variant"]


@dataclass(frozen=True)
class FlagColumn:
    """A registry element that can be a flag column.

    Attributes:
        kind: line, component, model or variant.
        id: Id of the element.
        label: Column header, e.g. "L01 – ST01 – R10".
        line_id: Line of a component (None for the other kinds).
        is_active: Inactive elements are recognized, but cannot be flagged anew (import service).
    """

    kind: FlagKind
    id: int
    label: str
    line_id: int | None = None
    is_active: bool = True


@dataclass(frozen=True)
class FlagIndex:
    """The flag columns by normalized header, plus what the error messages need."""

    by_key: Mapping[str, Sequence[FlagColumn]]
    # (line key, component key) -> column: names the right station when the file has a wrong one.
    components_by_line: Mapping[tuple[str, str], FlagColumn]
    line_labels: Mapping[int, str]


@dataclass(frozen=True)
class ProblemRow:
    """A valid data row: a whole problem, not yet compared with the stored ones."""

    line: int
    id: int | None
    description: str
    causes: tuple[tuple[str, tuple[str, ...]], ...]
    line_ids: list[int] = field(default_factory=list)
    component_ids: list[int] = field(default_factory=list)
    model_ids: list[int] = field(default_factory=list)
    variant_ids: list[int] = field(default_factory=list)


@dataclass
class ParsedProblems:
    rows: list[ProblemRow] = field(default_factory=list)
    errors: list[CsvError] = field(default_factory=list)


@dataclass(frozen=True)
class _CauseSlot:
    index: int
    label: str
    solution_indexes: tuple[int, ...]


def normalize_label(label: str) -> str:
    """Turns a header into the key used to compare it: parts trimmed, lower case, one dash."""
    parts = [" ".join(part.split()).casefold() for part in _PART_SEPARATOR.split(label.strip())]
    return LABEL_SEPARATOR.join(parts)


def build_flag_index(columns: Iterable[FlagColumn]) -> FlagIndex:
    """Indexes the flag columns by normalized header.

    Args:
        columns: Every line, component, model and variant that may appear in a file.

    Returns:
        The index; a header shared by two elements (e.g. a line code equal to a model name)
        keeps both, and the parser reports it as ambiguous.
    """
    by_key: dict[str, list[FlagColumn]] = {}
    components_by_line: dict[tuple[str, str], FlagColumn] = {}
    line_labels = {}
    for column in columns:
        key = normalize_label(column.label)
        by_key.setdefault(key, []).append(column)
        if column.kind == "line":
            line_labels[column.id] = column.label
        if column.kind == "component":
            line_key, _, component_key = key.split(LABEL_SEPARATOR)
            components_by_line[(line_key, component_key)] = column
    return FlagIndex(by_key=by_key, components_by_line=components_by_line, line_labels=line_labels)


def parse_problems_csv(data: bytes, index: FlagIndex) -> ParsedProblems:
    """Reads and checks a problems CSV file.

    Args:
        data: Raw file content.
        index: The flag columns of the registry.

    Returns:
        The valid rows and every error found, in file order. A header error stops the
        check: no row is returned.
    """
    table = read_csv_table(data)
    if not table.header:
        return ParsedProblems(errors=list(table.errors))
    layout, header_errors = _read_header(table.header, index)
    if header_errors:
        return ParsedProblems(errors=header_errors)
    id_index, description_index, slots, flags = layout

    parsed = ParsedProblems(errors=list(table.errors))
    first_line_of_ids: dict[int, int] = {}
    for line, values in table.rows:

        def cell(position: int, values: list[str] = values) -> str:
            return values[position] if position < len(values) else ""

        row, row_errors = _read_row(line, cell, id_index, description_index, slots, flags, index)
        if row is not None and row.id is not None:
            if row.id in first_line_of_ids:
                row_errors.append(CsvError(line, ID_COLUMN, f"id {row.id} ripetuto: compare già alla riga {first_line_of_ids[row.id]}."))
            else:
                first_line_of_ids[row.id] = line
        if row_errors:
            parsed.errors.extend(row_errors)
        elif row is not None:
            parsed.rows.append(row)
    parsed.errors.sort(key=lambda error: error.line)
    return parsed


def build_problems_csv(problems: Sequence[Mapping[str, Any]], columns: Sequence[FlagColumn], template: bool = False) -> bytes:
    """Writes problems in the format read by parse_problems_csv.

    Args:
        problems: Problems as returned by the problems repository (causes, flags).
        columns: Flag columns, in the order they must appear.
        template: True adds room for the robot example and one example row (and no problem).

    Returns:
        The file content.
    """
    cause_count = max([len(problem["causes"]) for problem in problems] + [TEMPLATE_CAUSES if template else 1])
    solution_counts = [
        max([len(problem["causes"][i]["solutions"]) for problem in problems if i < len(problem["causes"])] + [TEMPLATE_SOLUTIONS if template else 1])
        for i in range(cause_count)
    ]
    cause_columns = [
        (f"Causa {i + 1}", [_solution_label(i + 1, j + 1) for j in range(count)]) for i, count in enumerate(solution_counts)
    ]
    header = [ID_COLUMN, DESCRIPTION_COLUMN]
    for cause_label, solution_labels in cause_columns:
        header += [cause_label, *solution_labels]
    header += [column.label for column in columns]

    rows = []
    for problem in problems:
        row: dict[str, Any] = {ID_COLUMN: problem["id"], DESCRIPTION_COLUMN: problem["description"]}
        for (cause_label, solution_labels), cause in zip(cause_columns, problem["causes"], strict=False):
            row[cause_label] = cause["description"]
            row.update({label: solution["description"] for label, solution in zip(solution_labels, cause["solutions"], strict=False)})
        flagged = {(kind, element_id) for kind in ("line", "component", "model", "variant") for element_id in problem[f"{kind}_ids"]}
        row.update({column.label: int((column.kind, column.id) in flagged) for column in columns})
        rows.append(row)
    if template:
        rows.append(
            {
                DESCRIPTION_COLUMN: "Esempio: il robot non posiziona il pezzo correttamente",
                "Causa 1": "Esempio: il pezzo non è stato preso correttamente",
                _solution_label(1, 1): "Esempio: serrare e sistemare le chele del manipolatore",
                **{column.label: 0 for column in columns},
            }
        )
    return export_rows_csv(header, rows)


def _solution_label(cause: int, solution: int) -> str:
    # "Soluzione 11" as in the requirements; with two-digit numbers "Soluzione 1.11", or
    # cause 1 / solution 11 and cause 11 / solution 1 would get the same header.
    return f"Soluzione {cause}{solution}" if cause < 10 and solution < 10 else f"Soluzione {cause}.{solution}"


def _read_header(
    header: list[str], index: FlagIndex
) -> tuple[tuple[int, int, list[_CauseSlot], list[tuple[int, FlagColumn]]], list[CsvError]]:
    """Finds id, description, cause slots and flag columns in the header.

    Returns:
        (id position, description position, cause slots, (position, column) of the flags)
        and the header errors.
    """
    names = [" ".join(cell.split()).casefold() for cell in header]
    missing = [column for column in (ID_COLUMN, DESCRIPTION_COLUMN) if column not in names]
    if missing:
        message = f"Intestazione non valida: mancano le colonne {', '.join(missing)}. Scarica il modello CSV per vedere l'intestazione corretta."
        return (0, 0, [], []), [CsvError(1, None, message)]

    errors: list[CsvError] = []
    slots: list[tuple[int, str, list[int]]] = []
    flags: list[tuple[int, FlagColumn]] = []
    seen: dict[tuple[str, int], str] = {}
    for position, (label, name) in enumerate(zip(header, names, strict=True)):
        if name in (ID_COLUMN, DESCRIPTION_COLUMN) or not name:
            continue
        if name.startswith("causa"):
            slots.append((position, label, []))
        elif name.startswith("soluzione"):
            if not slots:
                errors.append(CsvError(1, label, "una colonna Soluzione deve stare a destra della sua colonna Causa."))
            else:
                slots[-1][2].append(position)
        else:
            column, error = _resolve_flag_column(label, index)
            if error is not None:
                errors.append(CsvError(1, label, error))
            elif (column.kind, column.id) in seen:
                errors.append(CsvError(1, label, f"la colonna compare due volte (anche come «{seen[(column.kind, column.id)]}»)."))
            else:
                seen[(column.kind, column.id)] = label
                flags.append((position, column))
    layout = (names.index(ID_COLUMN), names.index(DESCRIPTION_COLUMN), [_CauseSlot(p, label, tuple(s)) for p, label, s in slots], flags)
    return layout, errors


def _resolve_flag_column(label: str, index: FlagIndex) -> tuple[FlagColumn | None, str | None]:
    """Matches a header with the registry. Returns the column, or the error message."""
    key = normalize_label(label)
    matches = index.by_key.get(key, ())
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        return None, "intestazione ambigua: corrisponde sia a una linea sia a un modello con lo stesso nome."
    parts = key.split(LABEL_SEPARATOR)
    if len(parts) == 3 and (parts[0], parts[2]) in index.components_by_line:
        right = index.components_by_line[(parts[0], parts[2])].label
        return None, f"nell'anagrafica il componente è «{right}»: correggi la stazione (vince l'anagrafica)."
    return None, (
        "la colonna non corrisponde a nessuna linea, componente (LINEA – STAZIONE – COMPONENTE), modello o "
        "variante (MODELLO – VARIANTE) dell'anagrafica: correggi l'intestazione o aggiorna prima l'anagrafica."
    )


def _read_row(
    line: int,
    cell: Any,
    id_index: int,
    description_index: int,
    slots: list[_CauseSlot],
    flags: list[tuple[int, FlagColumn]],
    index: FlagIndex,
) -> tuple[ProblemRow | None, list[CsvError]]:
    """Reads one data row. Returns the row (None if it has errors) and its errors."""
    errors: list[CsvError] = []
    raw_id = cell(id_index)
    problem_id = None
    if raw_id:
        if raw_id.isdigit() and int(raw_id) > 0:
            problem_id = int(raw_id)
        else:
            errors.append(CsvError(line, ID_COLUMN, f"«{raw_id}» non è un numero intero positivo: lascia vuoto per un problema nuovo."))

    description = cell(description_index)
    if not description:
        errors.append(CsvError(line, DESCRIPTION_COLUMN, "campo obbligatorio vuoto."))
    elif len(description) > MAX_PROBLEM_LENGTH:
        errors.append(CsvError(line, DESCRIPTION_COLUMN, f"testo troppo lungo ({len(description)} caratteri, massimo {MAX_PROBLEM_LENGTH})."))

    causes = []
    for slot in slots:
        cause = cell(slot.index)
        solutions = tuple(cell(position) for position in slot.solution_indexes if cell(position))
        if not cause and solutions:
            errors.append(CsvError(line, slot.label, "ci sono soluzioni senza la loro causa: scrivi la causa oppure svuota le soluzioni."))
        elif cause and not solutions:
            errors.append(CsvError(line, slot.label, "la causa non ha soluzioni: scrivine almeno una nelle colonne a destra."))
        elif cause:
            too_long = [text for text in (cause, *solutions) if len(text) > MAX_TEXT_LENGTH]
            if too_long:
                errors.append(CsvError(line, slot.label, f"testo troppo lungo nella causa o nelle sue soluzioni (massimo {MAX_TEXT_LENGTH} caratteri)."))
            causes.append((cause, solutions))
    if not causes and not any(error.column in {slot.label for slot in slots} for error in errors):
        errors.append(CsvError(line, None, "il problema non ha cause: scrivi almeno una causa con una soluzione."))

    flagged: dict[FlagKind, list[FlagColumn]] = {"line": [], "component": [], "model": [], "variant": []}
    for position, column in flags:
        value = cell(position)
        if value == "1":
            flagged[column.kind].append(column)
        elif value not in ("", "0"):
            errors.append(CsvError(line, column.label, f"valore «{value}» non valido: scrivi 1 (sì) oppure 0 o niente (no)."))
    flagged_lines = {column.id for column in flagged["line"]}
    for component in flagged["component"]:
        if component.line_id not in flagged_lines:
            line_label = index.line_labels.get(component.line_id, "")
            errors.append(CsvError(line, component.label, f"il componente è a 1 ma la sua linea {line_label} è a 0: metti 1 anche sulla linea."))

    if errors:
        return None, errors
    return (
        ProblemRow(
            line=line,
            id=problem_id,
            description=description,
            causes=tuple(causes),
            line_ids=[column.id for column in flagged["line"]],
            component_ids=[column.id for column in flagged["component"]],
            model_ids=[column.id for column in flagged["model"]],
            variant_ids=[column.id for column in flagged["variant"]],
        ),
        [],
    )
