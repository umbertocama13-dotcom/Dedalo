"""CSV files of Dedalo: writing them for Excel and reading them back, without database access.

The format targets Excel with Italian regional settings: semicolon separator and UTF-8 with BOM
(without the BOM, Excel shows accented letters as garbage). Reading is tolerant with what Excel
produces on other systems: comma separator and Windows-1252 encoding are accepted too. The
registry and problems files (registry_csv.py, problems_csv.py) and the export of the searches
are built on these functions.

Error messages are in Italian because the expert reads them directly.
"""

import csv
import io
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

MAX_ROWS = 5000

# Excel runs a cell starting with these characters as a formula (CSV injection).
# Exported cells get a leading apostrophe, which the parser removes again, so an
# export -> Excel -> import round trip never changes the data.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class CsvError:
    """A problem found in the file, located by line and column."""

    line: int
    column: str | None
    message: str


def export_rows_csv(columns: Sequence[str], rows: Iterable[Mapping[str, Any]]) -> bytes:
    """Writes rows as an Excel-friendly CSV.

    Args:
        columns: Header, also the keys read from each row; a missing key or None is an empty cell.
        rows: Rows to write.

    Returns:
        The file content: UTF-8 with BOM, semicolon separated, cells protected against formulas.
    """
    buffer = io.StringIO()
    # QUOTE_ALL: every cell in quotes. By default only cells containing ";" or a line break are
    # quoted, so a sentence with a comma was split when the file was opened with the comma
    # among the separators (LibreOffice import dialog, Excel text-to-columns, other locales).
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_ALL)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_protect_formula("" if row.get(column) is None else str(row[column])) for column in columns])
    return buffer.getvalue().encode("utf-8-sig")


@dataclass
class CsvTable:
    """A CSV file read as text cells, before any check of its columns.

    Attributes:
        header: Header cells, trimmed (case kept).
        rows: (line where the row starts, trimmed cells) of every non-empty data row.
        errors: Empty file, missing data rows or too many rows.
    """

    header: list[str] = field(default_factory=list)
    rows: list[tuple[int, list[str]]] = field(default_factory=list)
    errors: list[CsvError] = field(default_factory=list)


def read_csv_table(data: bytes, max_rows: int = MAX_ROWS) -> CsvTable:
    """Reads any CSV file with the tolerant rules of the import: encoding, separator, formulas.

    UTF-8 (with or without BOM) or Windows-1252; ";" or "," as separator (whichever the
    header uses more); empty rows skipped; the apostrophe added by the export in front of
    formula-like cells removed.

    Args:
        data: Raw file content.
        max_rows: Maximum number of data rows accepted.

    Returns:
        Header and rows, or the errors that prevent reading them.
    """
    text = _decode(data)
    if not text.strip():
        return CsvTable(errors=[CsvError(line=1, column=None, message="Il file è vuoto.")])

    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    table = CsvTable(header=[cell.strip() for cell in next(reader)])
    # reader.line_num counts physical lines, so a cell spanning several lines is still
    # reported at the line where its row starts.
    next_row_line = reader.line_num + 1
    for values in reader:
        line = next_row_line
        next_row_line = reader.line_num + 1
        # Excel often exports empty trailing rows such as ";;;;;;;".
        if not any(value.strip() for value in values):
            continue
        if len(table.rows) == max_rows:
            table.errors.append(CsvError(line=line, column=None, message=f"Troppe righe: il massimo per un file è {max_rows}."))
            break
        table.rows.append((line, [_unprotect_formula(value.strip()) for value in values]))
    if not table.rows and not table.errors:
        table.errors.append(CsvError(line=2, column=None, message="Il file non contiene righe di dati."))
    return table


def _decode(data: bytes) -> str:
    """Decodes the file as UTF-8 (with or without BOM), falling back to Windows-1252.

    Args:
        data: Raw file content.

    Returns:
        The decoded text.
    """
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Excel on Windows saves "CSV (delimitato dal separatore)" in Windows-1252.
        # A few byte values are undefined there: replace them instead of failing.
        return data.decode("cp1252", errors="replace")


def _protect_formula(value: str) -> str:
    """Prefixes an apostrophe to a cell that Excel would run as a formula."""
    return f"'{value}" if value.startswith(_FORMULA_PREFIXES) else value


def _unprotect_formula(value: str) -> str:
    """Removes the apostrophe added by _protect_formula."""
    return value[1:] if value.startswith("'") and value[1:].startswith(_FORMULA_PREFIXES) else value
