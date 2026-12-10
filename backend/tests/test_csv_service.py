"""Writing and reading CSV files for Excel, without database (app/services/csv_service.py).

The registry and problems formats built on these functions are tested in test_registry_csv.py
and test_problems_csv.py.
"""

import pytest

from app.services.csv_service import export_rows_csv, read_csv_table


def test_export_is_excel_friendly() -> None:
    content = export_rows_csv(["a", "b"], [{"a": "uno", "b": 2}])

    assert content.startswith(b"\xef\xbb\xbf")  # BOM: Excel reads the accents correctly
    assert content.decode("utf-8-sig") == '"a";"b"\r\n"uno";"2"\r\n'


def test_a_comma_inside_a_sentence_is_never_a_separator() -> None:
    # Every cell is quoted: a program that also splits on commas keeps the sentence whole.
    content = export_rows_csv(["testo"], [{"testo": "Pulire la lente, poi riallineare"}]).decode("utf-8-sig")

    assert '"Pulire la lente, poi riallineare"' in content


def test_missing_values_and_none_become_empty_cells() -> None:
    content = export_rows_csv(["a", "b", "c"], [{"a": None, "c": "x"}]).decode("utf-8-sig")

    assert content.splitlines()[1] == '"";"";"x"'


def test_cells_that_excel_would_run_as_formulas_are_neutralized_and_read_back_unchanged() -> None:
    values = ["=SOMMA(A1)", "+39 0123", "-5 gradi", "@utente", "normale"]

    exported = export_rows_csv(["v"], [{"v": value} for value in values])
    table = read_csv_table(exported)

    assert all(line.startswith("\"'") for line in exported.decode("utf-8-sig").splitlines()[1:5])
    assert [cells[0] for _, cells in table.rows] == values


@pytest.mark.parametrize(
    "data",
    [
        "a;b\r\n1;2\r\n".encode("utf-8-sig"),
        "a;b\n1;2\n".encode(),
        "a,b\r\n1,2\r\n".encode(),
    ],
    ids=["semicolon-bom", "semicolon-lf", "comma"],
)
def test_accepted_file_variants(data: bytes) -> None:
    table = read_csv_table(data)

    assert (table.header, table.rows, table.errors) == (["a", "b"], [(2, ["1", "2"])], [])


def test_windows_1252_accents_are_decoded() -> None:
    table = read_csv_table("nome\r\nperché\r\n".encode("cp1252"))

    assert table.rows == [(2, ["perché"])]


def test_blank_rows_are_skipped_and_lines_stay_correct() -> None:
    table = read_csv_table(b'a;b\r\n;;\r\n"due\r\nrighe";x\r\n\r\nultima;y\r\n')

    # The cell on two lines takes lines 3-4, line 5 is blank: the last row starts at line 6.
    assert [line for line, _ in table.rows] == [3, 6]
    assert table.rows[0][1] == ["due\r\nrighe", "x"]


def test_empty_file_and_header_without_data_are_errors() -> None:
    assert read_csv_table(b"  \r\n").errors[0].message == "Il file è vuoto."
    assert read_csv_table(b"a;b\r\n").errors[0].message == "Il file non contiene righe di dati."


def test_too_many_rows_stops_reading() -> None:
    table = read_csv_table(b"a\r\n1\r\n2\r\n3\r\n", max_rows=2)

    assert len(table.rows) == 2
    assert table.errors[0].line == 4
