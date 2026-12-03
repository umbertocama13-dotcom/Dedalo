"""Reading and checking the problems CSV file, without database.

The flag columns are recognized against an index of the registry, built here by hand:

    L01: ST01 > R10, ST02 > R20      L02: ST01 > R10      model "Motore 4500": variant M-4500
"""

from app.services.problems_csv import FlagColumn, build_flag_index, parse_problems_csv

COLUMNS = [
    FlagColumn(kind="line", id=1, label="L01"),
    FlagColumn(kind="line", id=2, label="L02"),
    FlagColumn(kind="component", id=11, label="L01 – ST01 – R10", line_id=1),
    FlagColumn(kind="component", id=12, label="L01 – ST02 – R20", line_id=1),
    FlagColumn(kind="component", id=21, label="L02 – ST01 – R10", line_id=2),
    FlagColumn(kind="model", id=100, label="Motore 4500"),
    FlagColumn(kind="variant", id=101, label="Motore 4500 – M-4500"),
]
INDEX = build_flag_index(COLUMNS)

# The example of the requirements, with comma separator as Excel saves it in English.
EXAMPLE = (
    "id problema,descrizione problema,Causa 1,Soluzione 11,Soluzione 12,Soluzione 13,Causa 2,Soluzione 21,"
    "Causa 3,Soluzione 31,Soluzione 32,L01,L02,L01 – ST01 – R10,L01 – ST02 – R20\r\n"
    ",il Robot non posiziona il pezzo correttamente,Il pezzo non è stato preso correttamente,"
    '"Il pezzo era stato depositato male nella stazione precedente, regolare la stazione precedente",'
    "Le chele del robot sono allentate,Non arriva abbastanza aria alle chele,Il centraggio è sbagliato,"
    "Verificare i centraggi,Il robot ha perso i riferimenti,Rifare la posizione del robot,Eseguire la presa riferimenti,"
    "1,1,0,1\r\n"
)


def parse(*rows: str, header: str = "id problema;descrizione problema;Causa 1;Soluzione 11;Soluzione 12;Causa 2;Soluzione 21;L01;L02;L01 – ST01 – R10;Motore 4500;Motore 4500 – M-4500"):  # noqa: ANN201,E501
    return parse_problems_csv(("\r\n".join([header, *rows]) + "\r\n").encode("utf-8-sig"), INDEX)


def errors(parsed) -> list[tuple[int, str | None]]:  # noqa: ANN001 - test helper
    return [(error.line, error.column) for error in parsed.errors]


# --- The format of the requirements ---------------------------------------------------------


def test_example_of_the_requirements_is_read_whole() -> None:
    parsed = parse_problems_csv(EXAMPLE.encode("utf-8"), INDEX)

    assert parsed.errors == []
    row = parsed.rows[0]
    assert (row.line, row.id, row.description) == (2, None, "il Robot non posiziona il pezzo correttamente")
    assert [cause for cause, _ in row.causes] == [
        "Il pezzo non è stato preso correttamente",
        "Il centraggio è sbagliato",
        "Il robot ha perso i riferimenti",
    ]
    assert row.causes[0][1][0] == "Il pezzo era stato depositato male nella stazione precedente, regolare la stazione precedente"
    assert [len(solutions) for _, solutions in row.causes] == [3, 1, 2]
    assert (row.line_ids, row.component_ids, row.model_ids, row.variant_ids) == ([1, 2], [12], [], [])


def test_solutions_belong_to_the_nearest_cause_on_their_left_whatever_their_name() -> None:
    parsed = parse(
        ";Problema;C1;S1;S2;C2;S3;0;0;0;0;0",
        header="id problema;descrizione problema;Causa A;Soluzione;Soluzione;Causa B;Soluzione 111;L01;L02;L01 – ST01 – R10;Motore 4500;Motore 4500 – M-4500",
    )

    assert parsed.rows[0].causes == (("C1", ("S1", "S2")), ("C2", ("S3",)))


def test_unused_cause_columns_and_gaps_between_solutions_are_ignored() -> None:
    parsed = parse(";Problema;Causa;;Soluzione;;;0;0;0;0;0")

    assert parsed.errors == []
    assert parsed.rows[0].causes == (("Causa", ("Soluzione",)),)


def test_existing_id_is_read_as_a_number() -> None:
    assert parse("12;Problema;Causa;Soluzione;;;;;;;;").rows[0].id == 12


def test_flag_columns_ignore_case_spaces_and_the_kind_of_dash() -> None:
    parsed = parse(
        ";Problema;Causa;Soluzione;;;;1;0;1;0;1",
        header="ID Problema;Descrizione problema;causa 1;soluzione 11;Soluzione 12;Causa 2;Soluzione 21;l01;L02;L01 - st01 -  r10;MOTORE 4500;Motore 4500—m-4500",
    )

    assert parsed.errors == []
    assert (parsed.rows[0].line_ids, parsed.rows[0].component_ids, parsed.rows[0].variant_ids) == ([1], [11], [101])


def test_model_and_variant_flags() -> None:
    row = parse(";Problema;Causa;Soluzione;;;;0;0;0;1;1").rows[0]

    assert (row.model_ids, row.variant_ids) == ([100], [101])


def test_missing_flag_columns_mean_zero() -> None:
    parsed = parse(";Problema;Causa;Soluzione", header="id problema;descrizione problema;Causa 1;Soluzione 11")

    assert parsed.errors == []
    assert (parsed.rows[0].line_ids, parsed.rows[0].component_ids) == ([], [])


# --- Header errors: the registry wins -----------------------------------------------------------


def test_missing_id_or_description_column_stops_the_check() -> None:
    parsed = parse(";Causa;Soluzione", header="id problema;Causa 1;Soluzione 11")

    assert errors(parsed) == [(1, None)]
    assert "descrizione problema" in parsed.errors[0].message


def test_solution_before_any_cause_is_a_header_error() -> None:
    parsed = parse(";Problema;Soluzione;Causa", header="id problema;descrizione problema;Soluzione 11;Causa 1")

    assert errors(parsed) == [(1, "Soluzione 11")]


def test_column_that_matches_nothing_in_the_registry_is_an_error() -> None:
    parsed = parse(";P;C;S;1", header="id problema;descrizione problema;Causa 1;Soluzione 11;L09")

    assert errors(parsed) == [(1, "L09")]
    assert "anagrafica" in parsed.errors[0].message
    assert parsed.rows == []


def test_component_in_the_wrong_station_names_the_right_one() -> None:
    parsed = parse(";P;C;S;1;1", header="id problema;descrizione problema;Causa 1;Soluzione 11;L01;L01 – ST01 – R20")

    assert errors(parsed) == [(1, "L01 – ST01 – R20")]
    assert "ST02" in parsed.errors[0].message


def test_variant_of_another_model_is_an_error() -> None:
    parsed = parse(";P;C;S;1", header="id problema;descrizione problema;Causa 1;Soluzione 11;Motore 9000 – M-4500")

    assert errors(parsed) == [(1, "Motore 9000 – M-4500")]


def test_the_same_flag_column_twice_is_an_error() -> None:
    parsed = parse(";P;C;S;1;1", header="id problema;descrizione problema;Causa 1;Soluzione 11;L01;l01")

    assert errors(parsed) == [(1, "l01")]


def test_line_code_equal_to_a_model_name_is_ambiguous() -> None:
    index = build_flag_index([*COLUMNS, FlagColumn(kind="model", id=200, label="L02")])

    parsed = parse_problems_csv("id problema;descrizione problema;Causa 1;Soluzione 11;L02\r\n;P;C;S;1\r\n".encode(), index)

    assert errors(parsed) == [(1, "L02")]
    assert "ambigua" in parsed.errors[0].message


# --- Row errors --------------------------------------------------------------------------------


def test_solution_without_its_cause_is_an_error() -> None:
    # Causa 3 of the original example was empty, with two solutions: the file is refused.
    parsed = parse(";Problema;Causa;Soluzione;;;Soluzione orfana;0;0;0;0;0")

    assert errors(parsed) == [(2, "Causa 2")]
    assert "soluzion" in parsed.errors[0].message


def test_cause_without_solutions_is_an_error() -> None:
    parsed = parse(";Problema;Causa;;;Causa 2;Soluzione;0;0;0;0;0")

    assert errors(parsed) == [(2, "Causa 1")]


def test_problem_without_causes_or_description_is_an_error() -> None:
    parsed = parse(";Problema;;;;;;0;0;0;0;0", ";;Causa;Soluzione;;;;0;0;0;0;0")

    assert errors(parsed) == [(2, None), (3, "descrizione problema")]


def test_component_flagged_with_its_line_at_zero_is_an_error() -> None:
    parsed = parse(";Problema;Causa;Soluzione;;;;0;1;1;0;0")

    assert errors(parsed) == [(2, "L01 – ST01 – R10")]
    assert "L01" in parsed.errors[0].message


def test_flag_values_other_than_0_and_1_are_errors() -> None:
    parsed = parse(";Problema;Causa;Soluzione;;;;x;0;0;0;0")

    assert errors(parsed) == [(2, "L01")]


def test_bad_ids_lengths_and_repeated_ids_are_errors() -> None:
    parsed = parse(
        "abc;Problema;Causa;Soluzione;;;;;;;;",
        f";{'p' * 501};Causa;Soluzione;;;;;;;;",
        "7;Problema;Causa;Soluzione;;;;;;;;",
        "7;Altro;Causa;Soluzione;;;;;;;;",
    )

    assert errors(parsed) == [(2, "id problema"), (3, "descrizione problema"), (5, "id problema")]
