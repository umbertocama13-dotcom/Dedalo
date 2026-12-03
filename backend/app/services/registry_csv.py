"""The registry CSV file: reading and checking it (without database) and writing it.

One row per element, its type in the first column:

    tipo;linea;stazione;componente;variante;nome;ordine;tipo_componente;costruttore_modello;L01;L02
    LINEA;L01;;;;Linea Assemblaggio 1;;;;;
    STAZIONE;L01;ST01;;;Avvitatura motore;10;;;;
    COMPONENTE;L01;ST01;R10;;Robot avvitatore;;robot;Fanuc M-20iD;;
    VARIANTE;;;;M-4500;Motore 4500;;;;1;0

The columns after the fixed ones are line codes, read only on VARIANTE rows (1 = processed on
that line, 0 or empty = not). On a VARIANTE row ``nome`` is the name of its model.

Checks done here: header, types, required cells, lengths, numbers, flag values, the same
element twice in the file. Checks against the registry already stored (lines that do not
exist, stations that would change...) are done by registry_import_service.
Error messages are in Italian because the expert reads them directly.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from app.schemas.registry import MAX_CODE_LENGTH, MAX_NAME_LENGTH, MAX_TYPE_LENGTH
from app.services.csv_service import CsvError, export_rows_csv, read_csv_table

REGISTRY_COLUMNS = (
    "tipo",
    "linea",
    "stazione",
    "componente",
    "variante",
    "nome",
    "ordine",
    "tipo_componente",
    "costruttore_modello",
)
ROW_TYPES = ("LINEA", "STAZIONE", "COMPONENTE", "VARIANTE")
# Cells that must be filled, by row type.
REQUIRED = {
    "LINEA": ("linea", "nome"),
    "STAZIONE": ("linea", "stazione", "nome", "ordine"),
    "COMPONENTE": ("linea", "stazione", "componente", "nome"),
    "VARIANTE": ("variante", "nome"),
}
LIMITS = {
    "linea": MAX_CODE_LENGTH,
    "stazione": MAX_CODE_LENGTH,
    "componente": MAX_CODE_LENGTH,
    "variante": MAX_CODE_LENGTH,
    "nome": MAX_NAME_LENGTH,
    "tipo_componente": MAX_TYPE_LENGTH,
    "costruttore_modello": MAX_NAME_LENGTH,
}


@dataclass(frozen=True)
class LineRow:
    line: int
    code: str
    name: str


@dataclass(frozen=True)
class StationRow:
    line: int
    line_code: str
    code: str
    name: str
    position: int


@dataclass(frozen=True)
class ComponentRow:
    line: int
    line_code: str
    station_code: str
    code: str
    name: str
    component_type: str | None
    manufacturer_model: str | None


@dataclass(frozen=True)
class VariantRow:
    """A variant; ``line_flags`` holds only the lines that have a column in the file."""

    line: int
    code: str
    model_name: str
    line_flags: dict[str, bool]


@dataclass
class ParsedRegistry:
    """Valid rows by type, the line codes of the flag columns, and every error found."""

    lines: list[LineRow] = field(default_factory=list)
    stations: list[StationRow] = field(default_factory=list)
    components: list[ComponentRow] = field(default_factory=list)
    variants: list[VariantRow] = field(default_factory=list)
    line_columns: list[str] = field(default_factory=list)
    errors: list[CsvError] = field(default_factory=list)


def parse_registry_csv(data: bytes) -> ParsedRegistry:
    """Reads and checks a registry CSV file, without touching the database.

    Args:
        data: Raw file content.

    Returns:
        The valid rows and every error found, in file order.
    """
    table = read_csv_table(data)
    parsed = ParsedRegistry(errors=list(table.errors))
    if not table.header:
        return parsed

    names = [cell.casefold() for cell in table.header]
    missing = [column for column in REGISTRY_COLUMNS if column not in names]
    if missing:
        message = f"Intestazione non valida: mancano le colonne {', '.join(missing)}. Scarica l'export dell'anagrafica per vedere l'intestazione corretta."
        return ParsedRegistry(errors=[CsvError(1, None, message)])
    positions = {column: names.index(column) for column in REGISTRY_COLUMNS}
    line_positions = [(index, cell) for index, cell in enumerate(table.header) if cell and cell.casefold() not in REGISTRY_COLUMNS]
    seen_columns: set[str] = set()
    for _, code in line_positions:
        if code.casefold() in seen_columns:
            return ParsedRegistry(errors=[CsvError(1, code, f"la colonna della linea {code} compare due volte.")])
        seen_columns.add(code.casefold())
    parsed.line_columns = [code for _, code in line_positions]

    first_line_of: dict[tuple[str, ...], int] = {}
    for line, values in table.rows:
        cells = {column: values[index] if index < len(values) else "" for column, index in positions.items()}
        flags = {code: values[index] if index < len(values) else "" for index, code in line_positions}
        row_errors = _check_row(line, cells, flags)
        key = _element_key(cells)
        if not row_errors and key in first_line_of:
            row_errors.append(
                CsvError(line, None, f"{key[0]} {' '.join(key[1:]).upper()} compare già alla riga {first_line_of[key]}.")
            )
        if row_errors:
            parsed.errors.extend(row_errors)
            continue
        first_line_of[key] = line
        _add_row(parsed, line, cells, flags)
    parsed.errors.sort(key=lambda error: error.line)
    return parsed


def build_registry_csv(
    lines: Iterable[Mapping[str, Any]],
    stations: Iterable[Mapping[str, Any]],
    components: Iterable[Mapping[str, Any]],
    models: Iterable[Mapping[str, Any]],
    variants: Iterable[Mapping[str, Any]],
) -> bytes:
    """Writes the registry in the format read by parse_registry_csv.

    Args:
        lines: Lines (id, code, name).
        stations: Stations (line_id, code, name, position).
        components: Components (line_id, station_id, code, name, component_type, manufacturer_model).
        models: Models (id, name).
        variants: Variants (model_id, code, line_ids).

    Returns:
        The file content: one column per line for the VARIANTE rows.
    """
    lines = list(lines)
    line_codes = {line["id"]: line["code"] for line in lines}
    station_codes = {}
    rows: list[dict[str, Any]] = [{"tipo": "LINEA", "linea": line["code"], "nome": line["name"]} for line in lines]
    for station in stations:
        station_codes[station["id"]] = station["code"]
        rows.append(
            {
                "tipo": "STAZIONE",
                "linea": line_codes[station["line_id"]],
                "stazione": station["code"],
                "nome": station["name"],
                "ordine": station["position"],
            }
        )
    for component in components:
        rows.append(
            {
                "tipo": "COMPONENTE",
                "linea": line_codes[component["line_id"]],
                "stazione": station_codes[component["station_id"]],
                "componente": component["code"],
                "nome": component["name"],
                "tipo_componente": component["component_type"],
                "costruttore_modello": component["manufacturer_model"],
            }
        )
    model_names = {model["id"]: model["name"] for model in models}
    for variant in variants:
        row = {"tipo": "VARIANTE", "variante": variant["code"], "nome": model_names[variant["model_id"]]}
        row.update({code: 1 if line_id in variant["line_ids"] else 0 for line_id, code in line_codes.items()})
        rows.append(row)
    return export_rows_csv([*REGISTRY_COLUMNS, *line_codes.values()], rows)


def _check_row(line: int, cells: dict[str, str], flags: dict[str, str]) -> list[CsvError]:
    """Checks one row: type, required cells, lengths, position, flags."""
    row_type = cells["tipo"].upper()
    if row_type not in ROW_TYPES:
        return [CsvError(line, "tipo", f"tipo «{cells['tipo']}» non valido: usa LINEA, STAZIONE, COMPONENTE o VARIANTE.")]

    errors = []
    for column in REQUIRED[row_type]:
        if not cells[column]:
            hint = " (il nome del modello)" if row_type == "VARIANTE" and column == "nome" else ""
            errors.append(CsvError(line, column, f"campo obbligatorio vuoto{hint}."))
    for column, limit in LIMITS.items():
        if len(cells[column]) > limit:
            errors.append(CsvError(line, column, f"testo troppo lungo ({len(cells[column])} caratteri, massimo {limit})."))
    if row_type == "STAZIONE" and cells["ordine"] and not cells["ordine"].isdigit():
        errors.append(CsvError(line, "ordine", f"«{cells['ordine']}» non è un numero intero da 0 in su."))

    for code, value in flags.items():
        if value not in ("", "0", "1"):
            errors.append(CsvError(line, code, f"valore «{value}» non valido: scrivi 1 (sì) oppure 0 o niente (no)."))
            break
        if value == "1" and row_type != "VARIANTE":
            errors.append(CsvError(line, code, "le colonne delle linee valgono solo per le righe VARIANTE."))
            break
    return errors


def _element_key(cells: dict[str, str]) -> tuple[str, ...]:
    """Identifies the element of a row, to find it twice in the file (codes ignore case)."""
    row_type = cells["tipo"].upper()
    if row_type == "LINEA":
        return (row_type, cells["linea"].casefold())
    if row_type == "STAZIONE":
        return (row_type, cells["linea"].casefold(), cells["stazione"].casefold())
    if row_type == "COMPONENTE":
        return (row_type, cells["linea"].casefold(), cells["componente"].casefold())
    return (row_type, cells["variante"].casefold())


def _add_row(parsed: ParsedRegistry, line: int, cells: dict[str, str], flags: dict[str, str]) -> None:
    row_type = cells["tipo"].upper()
    if row_type == "LINEA":
        parsed.lines.append(LineRow(line, cells["linea"], cells["nome"]))
    elif row_type == "STAZIONE":
        parsed.stations.append(StationRow(line, cells["linea"], cells["stazione"], cells["nome"], int(cells["ordine"])))
    elif row_type == "COMPONENTE":
        parsed.components.append(
            ComponentRow(
                line,
                cells["linea"],
                cells["stazione"],
                cells["componente"],
                cells["nome"],
                cells["tipo_componente"] or None,
                cells["costruttore_modello"] or None,
            )
        )
    else:
        parsed.variants.append(VariantRow(line, cells["variante"], cells["nome"], {code: value == "1" for code, value in flags.items()}))
