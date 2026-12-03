"""Import and export of the registry CSV and of the problems CSV, through the API.

Runs on MySQL and SQLite inside a rolled-back transaction. The registry of the problem tests
is itself loaded with the registry CSV, so the two files are tested together.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

REGISTRY_HEADER = "tipo;linea;stazione;componente;variante;nome;ordine;tipo_componente;costruttore_modello;L01;L02"
REGISTRY_ROWS = [
    "LINEA;L01;;;;Linea Assemblaggio 1;;;;;",
    "LINEA;L02;;;;Linea Assemblaggio 2;;;;;",
    "STAZIONE;L01;ST01;;;Carico pezzo;10;;;;",
    "STAZIONE;L01;ST02;;;Avvitatura motore;20;;;;",
    "STAZIONE;L02;ST01;;;Carico pezzo;10;;;;",
    "COMPONENTE;L01;ST01;R10;;Robot di carico;;robot;Fanuc M-20iD;;",
    "COMPONENTE;L01;ST02;R20;;Robot avvitatore;;robot;;;",
    "COMPONENTE;L02;ST01;R10;;Robot di carico;;robot;Fanuc M-20iD;;",
    "VARIANTE;;;;M-4500;Motore 4500;;;;1;0",
    "VARIANTE;;;;M-4501;Motore 4500;;;;1;1",
]

PROBLEMS_HEADER = (
    "id problema;descrizione problema;Causa 1;Soluzione 11;Soluzione 12;Causa 2;Soluzione 21;"
    "L01;L02;L01 – ST01 – R10;L01 – ST02 – R20;L02 – ST01 – R10;Motore 4500;Motore 4500 – M-4501"
)
ROBOT = (
    ";Il robot non posiziona il pezzo correttamente;Il pezzo non è stato preso correttamente;"
    "Regolare la stazione precedente;Serrare le chele del manipolatore;Il centraggio è sbagliato;"
    "Verificare i centraggi del modello;1;1;0;1;0;1;0"
)


def csv(header: str, *rows: str) -> bytes:
    return ("\r\n".join([header, *rows]) + "\r\n").encode("utf-8-sig")


class Expert:
    """CSV calls of an expert."""

    def __init__(self, client: TestClient, headers: dict[str, str]) -> None:
        self.client = client
        self.headers = headers

    def upload(self, path: str, content: bytes, dry_run: bool, expected: int = 200) -> dict[str, Any]:
        response = self.client.post(
            path, headers=self.headers, params={"dry_run": dry_run}, files={"file": ("file.csv", content, "text/csv")}
        )
        assert response.status_code == expected, response.text
        return response.json()

    def registry(self, *rows: str, dry_run: bool = False, expected: int = 200, header: str = REGISTRY_HEADER) -> dict[str, Any]:
        return self.upload("/registry/import", csv(header, *rows), dry_run, expected)

    def problems(self, *rows: str, dry_run: bool = False, expected: int = 200, header: str = PROBLEMS_HEADER) -> dict[str, Any]:
        return self.upload("/problems/import", csv(header, *rows), dry_run, expected)

    def get(self, path: str) -> Any:
        response = self.client.get(path, headers=self.headers)
        assert response.status_code == 200, response.text
        return response


@pytest.fixture
def expert(client: TestClient, expert_headers: dict[str, str]) -> Expert:
    return Expert(client, expert_headers)


@pytest.fixture
def loaded(expert: Expert) -> dict[str, Any]:
    """The registry of REGISTRY_ROWS, loaded through the CSV; returns GET /registry."""
    expert.registry(*REGISTRY_ROWS)
    return expert.get("/registry").json()


def counts(report: dict[str, Any]) -> tuple[int, int, int]:
    return report["to_create"], report["to_update"], report["unchanged"]


def by_code(items: list[dict[str, Any]], code: str, line_id: int | None = None) -> dict[str, Any]:
    return next(item for item in items if item["code"] == code and (line_id is None or item["line_id"] == line_id))


# --- Registry CSV --------------------------------------------------------------------------------


def test_registry_preview_writes_nothing_and_the_import_writes_everything(expert: Expert) -> None:
    preview = expert.registry(*REGISTRY_ROWS, dry_run=True)

    assert counts(preview) == (11, 0, 0)  # 2 lines, 3 stations, 3 components, 1 model, 2 variants
    assert (preview["applied"], preview["errors"], preview["warnings"]) == (False, [], [])
    assert expert.get("/registry").json()["lines"] == []

    assert expert.registry(*REGISTRY_ROWS)["applied"] is True

    registry = expert.get("/registry").json()
    l01, l02 = by_code(registry["lines"], "L01"), by_code(registry["lines"], "L02")
    r10_l02 = by_code(registry["components"], "R10", l02["id"])
    assert r10_l02["station_id"] == by_code(registry["stations"], "ST01", l02["id"])["id"]
    assert r10_l02["manufacturer_model"] == "Fanuc M-20iD"
    assert [model["name"] for model in registry["models"]] == ["Motore 4500"]
    assert by_code(registry["variants"], "M-4500")["line_ids"] == [l01["id"]]
    assert sorted(by_code(registry["variants"], "M-4501")["line_ids"]) == sorted([l01["id"], l02["id"]])


def test_registry_import_again_changes_nothing(expert: Expert, loaded: dict[str, Any]) -> None:
    report = expert.registry(*REGISTRY_ROWS, dry_run=True)

    assert counts(report) == (0, 0, 10)  # every element except the model, which has no row of its own
    assert report["warnings"] == []


def test_registry_changes_are_listed_as_warnings_before_writing(expert: Expert, loaded: dict[str, Any]) -> None:
    rows = [
        "LINEA;L01;;;;Linea Montaggio 1;;;;;",
        "COMPONENTE;L01;ST02;R20;;Robot avvitatore;;avvitatore;Atlas Copco;;",
        "VARIANTE;;;;M-4500;Motore 4600;;;;1;1",
    ]

    report = expert.registry(*rows, dry_run=True)

    assert counts(report) == (1, 3, 0)  # model "Motore 4600" is new
    messages = [warning["message"] for warning in report["warnings"]]
    assert "«Linea Assemblaggio 1» → «Linea Montaggio 1»" in messages[0]
    assert "tipo «robot» → «avvitatore»" in messages[1] and "«-» → «Atlas Copco»" in messages[1]
    assert "modello «Motore 4500» → «Motore 4600»" in messages[2] and "linee L01 → L01, L02" in messages[2]

    expert.registry(*rows)
    registry = expert.get("/registry").json()
    assert by_code(registry["lines"], "L01")["name"] == "Linea Montaggio 1"
    assert len(by_code(registry["variants"], "M-4500")["line_ids"]) == 2


def test_registry_line_without_a_column_keeps_its_variant_link(expert: Expert, loaded: dict[str, Any]) -> None:
    report = expert.registry("VARIANTE;;;;M-4501;Motore 4500;;;;0", header=REGISTRY_HEADER.removesuffix(";L02"), dry_run=True)

    # Only L01 is removed: the file has no column for L02.
    assert "linee L01, L02 → L02" in report["warnings"][0]["message"]


@pytest.mark.parametrize(
    ("row", "column", "words"),
    [
        pytest.param("STAZIONE;L01;ST01;;;Carico manuale;10;;;;", "nome", "non si modificano", id="station-renamed"),
        pytest.param("STAZIONE;L01;ST01;;;Carico pezzo;15;;;;", "ordine", "non si modificano", id="station-moved"),
        pytest.param("COMPONENTE;L01;ST02;R10;;Robot di carico;;;;;", "stazione", "non cambia stazione", id="component-moved"),
        pytest.param("COMPONENTE;L01;ST09;R30;;Robot;;;;;", "stazione", "non esiste", id="unknown-station"),
        pytest.param("STAZIONE;L09;ST01;;;Carico;10;;;;", "linea", "non esiste", id="unknown-line"),
    ],
)
def test_registry_wins_over_the_file(
    expert: Expert, loaded: dict[str, Any], db_connection: Connection, row: str, column: str, words: str
) -> None:
    before = db_connection.execute(text("SELECT COUNT(*) FROM stations")).scalar_one()

    report = expert.registry(row, "LINEA;L03;;;;Linea 3;;;;;", expected=400)

    errors = report["detail"]["errors"]
    assert [(error["line"], error["column"]) for error in errors] == [(2, column)]
    assert words in errors[0]["message"]
    # One error blocks the whole file: line L03 of the same file is not created either.
    assert [line["code"] for line in expert.get("/registry").json()["lines"]] == ["L01", "L02"]
    assert db_connection.execute(text("SELECT COUNT(*) FROM stations")).scalar_one() == before


def test_registry_new_elements_may_refer_to_elements_of_the_same_file(expert: Expert) -> None:
    report = expert.registry("COMPONENTE;L05;ST01;R10;;Robot;;;;;", "STAZIONE;L05;ST01;;;Carico;10;;;;", "LINEA;L05;;;;Linea 5;;;;;", header=REGISTRY_HEADER.replace(";L01;L02", ""))

    assert report["applied"] is True
    assert counts(report) == (3, 0, 0)


def test_registry_refuses_unknown_line_columns_and_inactive_parents(
    expert: Expert, loaded: dict[str, Any], db_connection: Connection
) -> None:
    report = expert.registry("VARIANTE;;;;M-9;Motore 9;;;;1;0;1", header=REGISTRY_HEADER + ";L09", dry_run=True)
    assert [(error["line"], error["column"]) for error in report["errors"]] == [(1, "L09")]

    db_connection.execute(text("UPDATE production_lines SET is_active = 0 WHERE code = 'L02'"))
    report = expert.registry("STAZIONE;L02;ST05;;;Nuova;50;;;;", "VARIANTE;;;;M-4500;Motore 4500;;;;1;1", dry_run=True)
    assert [(error["line"], error["column"]) for error in report["errors"]] == [(2, "linea"), (3, "L02")]


def test_registry_export_can_be_imported_again_as_it_is(expert: Expert, loaded: dict[str, Any]) -> None:
    exported = expert.get("/registry/export")

    assert exported.headers["content-disposition"] == 'attachment; filename="dedalo_anagrafica.csv"'
    report = expert.upload("/registry/import", exported.content, dry_run=True)
    assert (report["errors"], report["warnings"], report["to_create"], report["to_update"]) == ([], [], 0, 0)


def test_empty_registry_exports_example_rows_that_can_be_imported(expert: Expert) -> None:
    report = expert.upload("/registry/import", expert.get("/registry/export").content, dry_run=False)

    assert report["applied"] is True
    assert [line["code"] for line in expert.get("/registry").json()["lines"]] == ["L01"]


# --- Problems CSV --------------------------------------------------------------------------------


def test_problem_is_imported_as_a_draft_with_causes_and_flags(expert: Expert, loaded: dict[str, Any]) -> None:
    report = expert.problems(ROBOT)

    assert (report["applied"], counts(report)) == (True, (1, 0, 0))
    problem = expert.get("/problems").json()[0]
    assert problem["validation_status"] == "draft"
    assert [len(cause["solutions"]) for cause in problem["causes"]] == [2, 1]
    l01, l02 = by_code(loaded["lines"], "L01"), by_code(loaded["lines"], "L02")
    assert sorted(problem["line_ids"]) == sorted([l01["id"], l02["id"]])
    assert problem["component_ids"] == [by_code(loaded["components"], "R20", l01["id"])["id"]]
    assert problem["model_ids"] == [loaded["models"][0]["id"]]
    history = expert.get(f"/problems/{problem['id']}/history").json()
    assert [entry["operation"] for entry in history] == ["import"]


def test_example_of_the_requirements_with_comma_separator(expert: Expert, loaded: dict[str, Any]) -> None:
    header = "id problema,descrizione problema,Causa 1,Soluzione 11,Soluzione 12,Causa 2,Soluzione 21,L01,L02,L01 – ST01 – R10,L01 – ST02 – R20"
    row = ',il Robot non posiziona il pezzo,Il pezzo non è stato preso,"Regolare la stazione precedente, poi riprovare",Serrare le chele,Il centraggio è sbagliato,Verificare i centraggi,1,1,0,1'

    report = expert.upload("/problems/import", f"{header}\r\n{row}\r\n".encode(), dry_run=False)

    assert report["applied"] is True
    assert expert.get("/problems").json()[0]["causes"][0]["solutions"][0]["description"] == "Regolare la stazione precedente, poi riprovare"


def test_problem_export_can_be_imported_again_without_changes(expert: Expert, loaded: dict[str, Any]) -> None:
    expert.problems(ROBOT)

    exported = expert.get("/problems/export")

    report = expert.upload("/problems/import", exported.content, dry_run=True)
    assert (report["errors"], counts(report)) == ([], (0, 0, 1))


def test_problem_row_with_an_id_replaces_it_and_makes_it_a_draft_again(expert: Expert, loaded: dict[str, Any]) -> None:
    expert.problems(ROBOT)
    problem = expert.get("/problems").json()[0]
    expert.client.post(f"/problems/{problem['id']}/validate", headers=expert.headers)

    report = expert.problems(f"{problem['id']};Il robot sbaglia la presa;Chele allentate;Serrare le chele;;;;0;0;0;0;0;0;1")

    assert counts(report) == (0, 1, 0)
    changed = expert.get(f"/problems/{problem['id']}").json()
    assert (changed["description"], changed["validation_status"]) == ("Il robot sbaglia la presa", "draft")
    assert (changed["line_ids"], changed["model_ids"], len(changed["variant_ids"])) == ([], [], 1)


def test_problem_import_refuses_unknown_ids_and_inactive_elements(
    expert: Expert, loaded: dict[str, Any], db_connection: Connection
) -> None:
    db_connection.execute(text("UPDATE components SET is_active = 0 WHERE code = 'R20'"))

    report = expert.problems("99999;Problema;Causa;Soluzione;;;;0;0;0;0;0;0;0", ROBOT, expected=400)

    errors = [(error["line"], error["column"]) for error in report["detail"]["errors"]]
    assert errors == [(2, "id problema"), (3, "L01 – ST02 – R20")]
    assert expert.get("/problems").json() == []


def test_problem_header_that_does_not_match_the_registry_is_refused(expert: Expert, loaded: dict[str, Any]) -> None:
    report = expert.problems(ROBOT, header=PROBLEMS_HEADER.replace("L01 – ST02 – R20", "L01 – ST01 – R20"), dry_run=True)

    assert [(error["line"], error["column"]) for error in report["errors"]] == [(1, "L01 – ST01 – R20")]
    assert "L01 – ST02 – R20" in report["errors"][0]["message"]


def test_very_similar_descriptions_are_warnings_that_do_not_block(expert: Expert, loaded: dict[str, Any]) -> None:
    # The fake embedder of the tests compares words: a long description and the same one with
    # one word more are above the threshold (0.92), as a paraphrase would be with the real model.
    description = "Il robot di carico non posiziona il pezzo correttamente nel centraggio della stazione di avvitatura"
    expert.problems(ROBOT.replace("Il robot non posiziona il pezzo correttamente", description))
    similar = ROBOT.replace("Il robot non posiziona il pezzo correttamente", f"{description} motore")

    report = expert.problems(similar)

    assert report["applied"] is True
    assert len(report["warnings"]) == 1
    assert "problema" in report["warnings"][0]["message"]


def test_template_has_the_registry_columns_and_an_importable_example(expert: Expert, loaded: dict[str, Any]) -> None:
    template = expert.get("/problems/import-template").content.decode("utf-8-sig")

    header = template.splitlines()[0]
    assert header.startswith('"id problema";"descrizione problema";"Causa 1";"Soluzione 11";"Soluzione 12";"Soluzione 13";"Causa 2"')
    assert header.endswith('"L01 – ST01 – R10";"L01 – ST02 – R20";"L02 – ST01 – R10";"Motore 4500";"Motore 4500 – M-4500";"Motore 4500 – M-4501"')
    report = expert.upload("/problems/import", template.encode("utf-8-sig"), dry_run=True)
    assert (report["errors"], counts(report)) == ([], (1, 0, 0))


# --- Permissions and limits ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/registry/export"),
        ("POST", "/registry/import"),
        ("GET", "/problems/export"),
        ("GET", "/problems/import-template"),
        ("POST", "/problems/import"),
    ],
)
def test_only_experts_use_the_csv_files(client: TestClient, operator_headers: dict[str, str], method: str, path: str) -> None:
    files = {"file": ("file.csv", b"x", "text/csv")} if method == "POST" else None

    assert client.request(method, path, headers=operator_headers, files=files).status_code == 403
    assert client.request(method, path, files=files).status_code == 401


@pytest.mark.parametrize("path", ["/registry/import", "/problems/import"])
def test_too_large_file_is_refused(expert: Expert, path: str) -> None:
    report = expert.upload(path, b"x" * 2_000_001, dry_run=True, expected=400)

    assert "troppo grande" in report["detail"]
