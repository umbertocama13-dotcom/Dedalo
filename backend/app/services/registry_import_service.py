"""Import and export of the registry CSV file (format: app/services/registry_csv.py).

The code of each element is its key: a new code adds the element, a known one with
different data changes it, and the preview lists every change as a **warning** with old ->
new value, so the expert sees it before confirming. The file never deletes or deactivates.

What a file may change, as in the app: line name; component name, type and maker/model;
model and lines of a variant. What it may not, reported as **errors** (the stored registry
wins): a station with another name or position, a component on another station, a reference
to a line or station that is neither stored nor in the file, a new element under an inactive one.

One error blocks the whole file: nothing is written. Error messages are in Italian because
the expert reads them directly.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import registry_repository as repo
from app.schemas.imports import CsvImportReport, ImportIssue
from app.services.registry_csv import (
    ComponentRow,
    LineRow,
    ParsedRegistry,
    StationRow,
    VariantRow,
    build_registry_csv,
    parse_registry_csv,
)

MAX_FILE_BYTES = 2_000_000


@dataclass
class _Stored:
    """The registry already in the database, by case-insensitive key."""

    lines: dict[str, dict[str, Any]]
    stations: dict[tuple[str, str], dict[str, Any]]
    components: dict[tuple[str, str], dict[str, Any]]
    models: dict[str, dict[str, Any]]
    variants: dict[str, dict[str, Any]]
    line_codes: dict[int, str]
    station_codes: dict[int, str]


@dataclass
class _Plan:
    """What the file changes, in the order it must be written."""

    writes: list[Callable[[Connection], None]] = field(default_factory=list)
    to_create: int = 0
    to_update: int = 0
    unchanged: int = 0
    errors: list[ImportIssue] = field(default_factory=list)
    warnings: list[ImportIssue] = field(default_factory=list)

    def error(self, line: int, column: str | None, message: str) -> None:
        self.errors.append(ImportIssue(line=line, column=column, message=message))

    def warning(self, line: int, column: str | None, message: str) -> None:
        self.warnings.append(ImportIssue(line=line, column=column, message=message))


def import_registry_csv(connection: Connection, data: bytes, dry_run: bool) -> CsvImportReport:
    """Checks a registry CSV file and, unless it is a dry run, writes it.

    Args:
        connection: Open database connection with the request transaction.
        data: Raw file content.
        dry_run: If True, only report what would change.

    Returns:
        The report; ``applied`` is True only when the file was written.

    Raises:
        HTTPException: 400 if the file is too large, or with the report as detail if it has
            errors and dry_run is False.
    """
    _check_size(data)
    parsed = parse_registry_csv(data)
    plan = _Plan(errors=[ImportIssue(line=e.line, column=e.column, message=e.message) for e in parsed.errors])
    if not parsed.errors:
        _plan_changes(_load(connection), parsed, plan)

    plan.errors.sort(key=lambda issue: issue.line)
    report = CsvImportReport(
        applied=False,
        to_create=plan.to_create,
        to_update=plan.to_update,
        unchanged=plan.unchanged,
        errors=plan.errors,
        warnings=sorted(plan.warnings, key=lambda issue: issue.line),
    )
    if dry_run:
        return report
    if plan.errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=report.model_dump())
    # Every write runs in the request transaction: if one fails, get_connection rolls back all of them.
    for write in plan.writes:
        write(connection)
    return report.model_copy(update={"applied": True})


def export_registry_csv(connection: Connection) -> bytes:
    """Writes the whole registry; an empty registry gives a file with example rows.

    Args:
        connection: Open database connection.

    Returns:
        The CSV file content, importable as it is.
    """
    lines = repo.list_lines(connection)
    if not lines:
        return build_registry_csv(
            lines=[{"id": 1, "code": "L01", "name": "Esempio: Linea Assemblaggio 1"}],
            stations=[{"id": 1, "line_id": 1, "code": "ST01", "name": "Esempio: Avvitatura motore", "position": 10}],
            components=[
                {
                    "line_id": 1,
                    "station_id": 1,
                    "code": "R10",
                    "name": "Esempio: Robot avvitatore",
                    "component_type": "robot",
                    "manufacturer_model": "Fanuc M-20iD",
                }
            ],
            models=[{"id": 1, "name": "Esempio: Motore 4500"}],
            variants=[{"model_id": 1, "code": "M-4500", "line_ids": [1]}],
        )
    return build_registry_csv(
        lines, repo.list_stations(connection), repo.list_components(connection), repo.list_models(connection), repo.list_variants(connection)
    )


def _check_size(data: bytes) -> None:
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"File troppo grande: il massimo è {MAX_FILE_BYTES // 1_000_000} MB."
        )


def _load(connection: Connection) -> _Stored:
    lines = repo.list_lines(connection)
    stations = repo.list_stations(connection)
    line_codes = {line["id"]: line["code"] for line in lines}
    station_codes = {station["id"]: station["code"] for station in stations}
    return _Stored(
        lines={line["code"].casefold(): line for line in lines},
        stations={(line_codes[s["line_id"]].casefold(), s["code"].casefold()): s for s in stations},
        components={(line_codes[c["line_id"]].casefold(), c["code"].casefold()): c for c in repo.list_components(connection)},
        models={model["name"].casefold(): model for model in repo.list_models(connection)},
        variants={variant["code"].casefold(): variant for variant in repo.list_variants(connection)},
        line_codes=line_codes,
        station_codes=station_codes,
    )


def _plan_changes(stored: _Stored, parsed: ParsedRegistry, plan: _Plan) -> None:
    """Compares the file with the stored registry and fills the plan, in dependency order."""
    new_lines = {row.code.casefold() for row in parsed.lines if row.code.casefold() not in stored.lines}
    new_stations = {
        (row.line_code.casefold(), row.code.casefold())
        for row in parsed.stations
        if (row.line_code.casefold(), row.code.casefold()) not in stored.stations
    }
    for row in parsed.lines:
        _plan_line(stored, row, plan)
    for row in parsed.stations:
        _plan_station(stored, new_lines, row, plan)
    for row in parsed.components:
        _plan_component(stored, new_lines, new_stations, row, plan)
    unknown_columns = [code for code in parsed.line_columns if code.casefold() not in stored.lines and code.casefold() not in new_lines]
    for code in unknown_columns:
        plan.error(1, code, f"la linea {code} della colonna non esiste: aggiungi una riga LINEA o creala nell'Anagrafica.")
    if unknown_columns:
        return
    # Line codes as written (stored or in the file), for the messages: the keys are lower case.
    display = {key: line["code"] for key, line in stored.lines.items()} | {row.code.casefold(): row.code for row in parsed.lines}
    created_models: set[str] = set()
    for row in parsed.variants:
        _plan_variant(stored, display, created_models, row, plan)


def _plan_line(stored: _Stored, row: LineRow, plan: _Plan) -> None:
    current = stored.lines.get(row.code.casefold())
    if current is None:
        plan.to_create += 1
        plan.writes.append(lambda c: repo.insert_line(c, row.code, row.name))
    elif current["name"] != row.name:
        plan.to_update += 1
        plan.warning(row.line, "nome", f"la linea {current['code']} cambia nome: «{current['name']}» → «{row.name}».")
        plan.writes.append(lambda c: repo.update_line(c, current["id"], current["code"], row.name, current["is_active"]))
    else:
        plan.unchanged += 1


def _plan_station(stored: _Stored, new_lines: set[str], row: StationRow, plan: _Plan) -> None:
    line_key = row.line_code.casefold()
    line = stored.lines.get(line_key)
    if line is None and line_key not in new_lines:
        plan.error(row.line, "linea", f"la linea {row.line_code} non esiste: aggiungi una riga LINEA o creala nell'Anagrafica.")
        return
    current = stored.stations.get((line_key, row.code.casefold()))
    if current is not None:
        label = f"la stazione {current['code']} della linea {row.line_code}"
        if current["name"] != row.name:
            plan.error(row.line, "nome", f"{label} si chiama «{current['name']}»: le stazioni non si modificano (vince l'anagrafica).")
        elif current["position"] != row.position:
            plan.error(row.line, "ordine", f"{label} ha ordine {current['position']}: le stazioni non si modificano (vince l'anagrafica).")
        else:
            plan.unchanged += 1
        return
    if line is not None and not line["is_active"]:
        plan.error(row.line, "linea", f"la linea {row.line_code} è disattivata: non si possono aggiungere stazioni.")
        return
    plan.to_create += 1

    def write(connection: Connection) -> None:
        line_id = repo.get_line_by_code(connection, row.line_code)["id"]
        repo.insert_station(connection, line_id, row.code, row.name, row.position)

    plan.writes.append(write)


def _plan_component(stored: _Stored, new_lines: set[str], new_stations: set[tuple[str, str]], row: ComponentRow, plan: _Plan) -> None:
    line_key, station_key = row.line_code.casefold(), row.station_code.casefold()
    line = stored.lines.get(line_key)
    if line is None and line_key not in new_lines:
        plan.error(row.line, "linea", f"la linea {row.line_code} non esiste: aggiungi una riga LINEA o creala nell'Anagrafica.")
        return
    station = stored.stations.get((line_key, station_key))
    if station is None and (line_key, station_key) not in new_stations:
        plan.error(row.line, "stazione", f"la stazione {row.station_code} della linea {row.line_code} non esiste: aggiungi una riga STAZIONE.")
        return

    current = stored.components.get((line_key, row.code.casefold()))
    if current is not None:
        current_station = stored.station_codes[current["station_id"]]
        if current_station.casefold() != station_key:
            plan.error(
                row.line,
                "stazione",
                f"il componente {current['code']} della linea {row.line_code} è nella stazione {current_station}: "
                "un componente non cambia stazione (vince l'anagrafica).",
            )
            return
        changes = [
            f"{label} «{current[key] or '-'}» → «{value or '-'}»"
            for label, key, value in (
                ("nome", "name", row.name),
                ("tipo", "component_type", row.component_type),
                ("costruttore/modello", "manufacturer_model", row.manufacturer_model),
            )
            if current[key] != value
        ]
        if not changes:
            plan.unchanged += 1
            return
        plan.to_update += 1
        plan.warning(row.line, None, f"il componente {current['code']} della linea {row.line_code} cambia: {'; '.join(changes)}.")
        plan.writes.append(
            lambda c: repo.update_component(c, current["id"], row.name, row.component_type, row.manufacturer_model, current["is_active"])
        )
        return

    if (line is not None and not line["is_active"]) or (station is not None and not station["is_active"]):
        plan.error(row.line, "stazione", f"la stazione {row.station_code} o la linea {row.line_code} è disattivata: non si possono aggiungere componenti.")
        return
    plan.to_create += 1

    def write(connection: Connection) -> None:
        line_id = repo.get_line_by_code(connection, row.line_code)["id"]
        station_id = repo.get_station_by_code(connection, line_id, row.station_code)["id"]
        repo.insert_component(connection, line_id, station_id, row.code, row.name, row.component_type, row.manufacturer_model)

    plan.writes.append(write)


def _plan_variant(stored: _Stored, display: dict[str, str], created_models: set[str], row: VariantRow, plan: _Plan) -> None:
    model_key = row.model_name.casefold()
    model = stored.models.get(model_key)
    current = stored.variants.get(row.code.casefold())
    current_lines = {stored.line_codes[line_id].casefold() for line_id in current["line_ids"]} if current else set()
    # Columns the file has: 1 adds the line, 0 removes it; lines without a column keep their link.
    new_lines = (current_lines | {code.casefold() for code, on in row.line_flags.items() if on}) - {
        code.casefold() for code, on in row.line_flags.items() if not on
    }
    inactive_added = [
        code for code in new_lines - current_lines if code in stored.lines and not stored.lines[code]["is_active"]
    ]
    if inactive_added:
        code = display[inactive_added[0]]
        plan.error(row.line, code, f"la linea {code} è disattivata: non si possono aggiungere varianti.")
        return
    model_changes = current is None or model is None or current["model_id"] != model["id"]
    if model is not None and not model["is_active"] and model_changes:
        plan.error(row.line, "nome", f"il modello «{model['name']}» è disattivato: non si possono aggiungervi varianti.")
        return
    if model is None and model_key not in created_models:
        created_models.add(model_key)
        plan.to_create += 1
        plan.writes.append(lambda c: repo.insert_model(c, row.model_name))

    def write_lines(connection: Connection, variant_id: int) -> None:
        line_ids = [repo.get_line_by_code(connection, code)["id"] for code in sorted(new_lines)]
        repo.set_variant_lines(connection, variant_id, line_ids)

    if current is None:
        plan.to_create += 1

        def create(connection: Connection) -> None:
            model_id = repo.get_model_by_name(connection, row.model_name)["id"]
            write_lines(connection, repo.insert_variant(connection, model_id, row.code))

        plan.writes.append(create)
        return

    changes = []
    if model_changes:
        old_name = next(m["name"] for m in stored.models.values() if m["id"] == current["model_id"])
        changes.append(f"modello «{old_name}» → «{row.model_name}»")
    if new_lines != current_lines:
        changes.append(f"linee {_codes(current_lines, display)} → {_codes(new_lines, display)}")
    if not changes:
        plan.unchanged += 1
        return
    plan.to_update += 1
    plan.warning(row.line, None, f"la variante {current['code']} cambia: {'; '.join(changes)}.")

    def update(connection: Connection) -> None:
        model_id = repo.get_model_by_name(connection, row.model_name)["id"]
        repo.update_variant(connection, current["id"], model_id, current["is_active"])
        write_lines(connection, current["id"])

    plan.writes.append(update)


def _codes(keys: set[str], display: dict[str, str]) -> str:
    return ", ".join(sorted(display[key] for key in keys)) or "nessuna"
