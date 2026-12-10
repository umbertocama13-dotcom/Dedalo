"""Reading and checking the registry CSV file, without database.

Format: one row per element, the type in the first column; the columns after the fixed
ones are line codes, used only by VARIANTE rows (1 = the variant is processed on that line).
"""

from app.services.registry_csv import parse_registry_csv

HEADER = "tipo;linea;stazione;componente;variante;nome;ordine;tipo_componente;costruttore_modello;L01;L02"


def parse(*rows: str, header: str = HEADER):  # noqa: ANN201 - test helper
    return parse_registry_csv(("\r\n".join([header, *rows]) + "\r\n").encode("utf-8-sig"))


def messages(parsed) -> list[str]:  # noqa: ANN001 - test helper
    return [f"{error.line}:{error.column}:{error.message}" for error in parsed.errors]


def test_every_row_type_is_read() -> None:
    parsed = parse(
        "LINEA;L01;;;;Linea Assemblaggio 1;;;;;",
        "STAZIONE;L01;ST01;;;Avvitatura motore;10;;;;",
        "COMPONENTE;L01;ST01;R10;;Robot avvitatore;;robot;Fanuc M-20iD;;",
        "VARIANTE;;;;M-4500;Motore 4500;;;;1;0",
    )

    assert parsed.errors == []
    assert [(row.line, row.code, row.name) for row in parsed.lines] == [(2, "L01", "Linea Assemblaggio 1")]
    station = parsed.stations[0]
    assert (station.line_code, station.code, station.name, station.position) == ("L01", "ST01", "Avvitatura motore", 10)
    component = parsed.components[0]
    assert (component.line_code, component.station_code, component.code) == ("L01", "ST01", "R10")
    assert (component.component_type, component.manufacturer_model) == ("robot", "Fanuc M-20iD")
    variant = parsed.variants[0]
    assert (variant.code, variant.model_name) == ("M-4500", "Motore 4500")
    assert variant.line_flags == {"L01": True, "L02": False}
    assert parsed.line_columns == ["L01", "L02"]


def test_type_and_header_names_ignore_case_and_comma_files_are_accepted() -> None:
    parsed = parse(
        "linea,L01,,,,Linea 1,,,,,",
        header=HEADER.replace(";", ",").replace("tipo", "TIPO"),
    )

    assert parsed.errors == []
    assert parsed.lines[0].code == "L01"


def test_optional_component_texts_may_be_empty() -> None:
    parsed = parse("COMPONENTE;L01;ST01;R10;;Robot;;;;;")

    assert parsed.errors == []
    assert (parsed.components[0].component_type, parsed.components[0].manufacturer_model) == (None, None)


def test_empty_flag_cell_means_not_processed_and_missing_columns_say_nothing() -> None:
    parsed = parse("VARIANTE;;;;M-4500;Motore 4500;;;;;1")

    # L01 empty = 0; a line without a column is simply absent (its link is left as it is).
    assert parsed.variants[0].line_flags == {"L01": False, "L02": True}


def test_missing_fixed_column_stops_the_check() -> None:
    parsed = parse("LINEA;L01;Linea", header="tipo;linea;nome")

    assert len(parsed.errors) == 1
    assert "stazione" in parsed.errors[0].message
    assert parsed.lines == []


def test_unknown_type_is_an_error() -> None:
    parsed = parse("MACCHINA;L01;;;;Robot;;;;;")

    assert messages(parsed) == ["2:tipo:tipo «MACCHINA» non valido: usa LINEA, STAZIONE, COMPONENTE o VARIANTE."]


def test_required_cells_depend_on_the_type() -> None:
    parsed = parse(
        "LINEA;;;;;Linea senza codice;;;;;",
        "STAZIONE;L01;;;;Senza codice;10;;;;",
        "STAZIONE;L01;ST02;;;Senza ordine;;;;;",
        "COMPONENTE;L01;;R10;;Senza stazione;;;;;",
        "VARIANTE;;;;M-1;;;;;;",
    )

    assert messages(parsed) == [
        "2:linea:campo obbligatorio vuoto.",
        "3:stazione:campo obbligatorio vuoto.",
        "4:ordine:campo obbligatorio vuoto.",
        "5:stazione:campo obbligatorio vuoto.",
        "6:nome:campo obbligatorio vuoto (il nome del modello).",
    ]


def test_position_must_be_a_whole_number_from_zero() -> None:
    parsed = parse("STAZIONE;L01;ST01;;;A;-5;;;;", "STAZIONE;L01;ST02;;;B;1.5;;;;", "STAZIONE;L01;ST03;;;C;0;;;;")

    assert [error.line for error in parsed.errors] == [2, 3]
    assert all(error.column == "ordine" for error in parsed.errors)
    assert [station.position for station in parsed.stations] == [0]


def test_flags_must_be_0_or_1_and_only_on_variants() -> None:
    parsed = parse("VARIANTE;;;;M-1;Motore;;;;sì;1", "LINEA;L03;;;;Linea 3;;;;1;")

    assert messages(parsed) == [
        "2:L01:valore «sì» non valido: scrivi 1 (sì) oppure 0 o niente (no).",
        "3:L01:le colonne delle linee valgono solo per le righe VARIANTE.",
    ]


def test_texts_longer_than_the_columns_are_errors() -> None:
    parsed = parse(f"LINEA;{'L' * 51};;;;Linea;;;;;", f"COMPONENTE;L01;ST01;R10;;{'n' * 151};;;;;")

    assert [(error.line, error.column) for error in parsed.errors] == [(2, "linea"), (3, "nome")]


def test_the_same_element_twice_in_the_file_is_an_error() -> None:
    parsed = parse(
        "LINEA;L01;;;;Linea 1;;;;;",
        "LINEA;l01;;;;Linea 1 bis;;;;;",
        "STAZIONE;L01;ST01;;;A;10;;;;",
        "STAZIONE;L02;ST01;;;A;10;;;;",  # same code on another line: allowed
        "STAZIONE;L01;st01;;;B;20;;;;",
        "COMPONENTE;L01;ST01;R10;;Robot;;;;;",
        "COMPONENTE;L01;ST02;R10;;Robot;;;;;",
        "VARIANTE;;;;M-1;Motore;;;;;",
        "VARIANTE;;;;m-1;Motore;;;;;",
    )

    assert [error.line for error in parsed.errors] == [3, 6, 8, 10]
    assert all("compare già alla riga" in error.message for error in parsed.errors)


def test_repeated_line_column_is_an_error() -> None:
    parsed = parse("VARIANTE;;;;M-1;Motore;;;;1;1", header=HEADER.replace("L02", "l01"))

    assert len(parsed.errors) == 1
    assert "L01" in parsed.errors[0].message.upper()
