"""Data access for problems, problem_causes, cause_solutions, the four flag tables and problems_history.

A problem is read as one dict with its causes (each with its solutions) and its flags.
Reading many problems costs a fixed number of queries (problems, causes, solutions, one per
flag table), whatever their number: the rows are put together here, in Python.

Only SQL, shared by MySQL and SQLite; the rules are in app/services/problem_service.py.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, bindparam, text

_PROBLEM_COLUMNS = "p.id, p.description, p.validation_status, p.created_by, p.created_at, p.updated_by, p.updated_at"
# Flag table -> column holding the flagged element, as returned in the problem dict.
_FLAG_TABLES = {
    "problem_lines": ("line_id", "line_ids"),
    "problem_components": ("component_id", "component_ids"),
    "problem_models": ("model_id", "model_ids"),
    "problem_variants": ("variant_id", "variant_ids"),
}


def list_problems(
    connection: Connection, search: str | None = None, validation_status: str | None = None
) -> list[dict[str, Any]]:
    """Lists problems, with causes, solutions and flags, optionally filtered.

    Args:
        connection: Open database connection.
        search: Substring searched in the problem, its causes and its solutions.
        validation_status: Only "draft" or only "validated" problems.

    Returns:
        Problems ordered by id.
    """
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if validation_status is not None:
        conditions.append("p.validation_status = :validation_status")
        params["validation_status"] = validation_status
    if search:
        # An explicit ESCAPE character: MySQL defaults to backslash, SQLite has no default.
        conditions.append(
            "(p.description LIKE :pattern ESCAPE '!' "
            " OR EXISTS (SELECT 1 FROM problem_causes c WHERE c.problem_id = p.id AND c.description LIKE :pattern ESCAPE '!') "
            " OR EXISTS (SELECT 1 FROM problem_causes c JOIN cause_solutions s ON s.cause_id = c.id "
            "            WHERE c.problem_id = p.id AND s.description LIKE :pattern ESCAPE '!'))"
        )
        params["pattern"] = f"%{_escape_like(search)}%"
    # Only fixed SQL fragments are joined here; every user value travels as a bound parameter.
    where = f"WHERE {' AND '.join(conditions)} " if conditions else ""
    rows = connection.execute(text(f"SELECT {_PROBLEM_COLUMNS} FROM problems p {where}ORDER BY p.id"), params)
    return _with_details(connection, [dict(row) for row in rows.mappings()])


def list_descriptions(connection: Connection) -> list[str]:
    """Lists every distinct problem description, drafts included, to embed them at startup.

    Drafts are embedded too: they become candidates as soon as they are validated.
    """
    return list(connection.execute(text("SELECT DISTINCT description FROM problems")).scalars().all())


def get_problem(connection: Connection, problem_id: int) -> dict[str, Any] | None:
    """Fetches one problem with causes, solutions and flags, or None if it does not exist."""
    row = connection.execute(
        text(f"SELECT {_PROBLEM_COLUMNS} FROM problems p WHERE p.id = :id"), {"id": problem_id}
    ).mappings().first()
    if row is None:
        return None
    return _with_details(connection, [dict(row)])[0]


def insert_problem(connection: Connection, description: str, validation_status: str, created_by: int) -> int:
    """Inserts the problem row only (content goes through replace_content) and returns its id."""
    result = connection.execute(
        text("INSERT INTO problems (description, validation_status, created_by) VALUES (:description, :status, :created_by)"),
        {"description": description, "status": validation_status, "created_by": created_by},
    )
    return int(result.lastrowid)


def update_problem(connection: Connection, problem_id: int, description: str, validation_status: str, updated_by: int) -> None:
    connection.execute(
        text(
            # updated_at set explicitly: SQLite has no ON UPDATE CURRENT_TIMESTAMP.
            "UPDATE problems SET description = :description, validation_status = :status, updated_by = :updated_by, "
            "updated_at = CURRENT_TIMESTAMP WHERE id = :id"
        ),
        {"id": problem_id, "description": description, "status": validation_status, "updated_by": updated_by},
    )


def set_validation_status(connection: Connection, problem_id: int, validation_status: str, updated_by: int) -> None:
    connection.execute(
        text(
            "UPDATE problems SET validation_status = :status, updated_by = :updated_by, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = :id"
        ),
        {"id": problem_id, "status": validation_status, "updated_by": updated_by},
    )


def delete_problem(connection: Connection, problem_id: int) -> bool:
    """Deletes a problem; causes, solutions and flags go with it (ON DELETE CASCADE).

    Returns:
        True if a row was deleted.
    """
    return connection.execute(text("DELETE FROM problems WHERE id = :id"), {"id": problem_id}).rowcount > 0


def replace_content(
    connection: Connection,
    problem_id: int,
    causes: Sequence[tuple[str, Sequence[str]]],
    line_ids: Sequence[int],
    components: Sequence[tuple[int, int]],
    model_ids: Sequence[int],
    variant_ids: Sequence[int],
) -> None:
    """Replaces causes, solutions and flags of a problem.

    Args:
        connection: Open database connection.
        problem_id: The problem.
        causes: (cause text, solution texts) in order: the order gives their numbers.
        line_ids: Flagged lines.
        components: (component id, its line id) of the flagged components; their lines must
            be in ``line_ids`` (the database refuses them otherwise).
        model_ids: Models flagged by name.
        variant_ids: Flagged variants.
    """
    params = {"problem_id": problem_id}
    connection.execute(text("DELETE FROM problem_causes WHERE problem_id = :problem_id"), params)
    # problem_components goes with problem_lines (ON DELETE CASCADE), deleted after it to be explicit.
    for table in ("problem_lines", "problem_components", "problem_models", "problem_variants"):
        connection.execute(text(f"DELETE FROM {table} WHERE problem_id = :problem_id"), params)

    for cause_number, (cause_text, solutions) in enumerate(causes, start=1):
        cause_id = connection.execute(
            text("INSERT INTO problem_causes (problem_id, position, description) VALUES (:problem_id, :position, :description)"),
            {**params, "position": cause_number, "description": cause_text},
        ).lastrowid
        for solution_number, solution_text in enumerate(solutions, start=1):
            connection.execute(
                text("INSERT INTO cause_solutions (cause_id, position, description) VALUES (:cause_id, :position, :description)"),
                {"cause_id": cause_id, "position": solution_number, "description": solution_text},
            )

    # Lines before components: a component flag points at the line flag of the same problem.
    for line_id in line_ids:
        connection.execute(text("INSERT INTO problem_lines (problem_id, line_id) VALUES (:problem_id, :id)"), {**params, "id": line_id})
    for component_id, line_id in components:
        connection.execute(
            text("INSERT INTO problem_components (problem_id, line_id, component_id) VALUES (:problem_id, :line_id, :id)"),
            {**params, "line_id": line_id, "id": component_id},
        )
    for model_id in model_ids:
        connection.execute(text("INSERT INTO problem_models (problem_id, model_id) VALUES (:problem_id, :id)"), {**params, "id": model_id})
    for variant_id in variant_ids:
        connection.execute(
            text("INSERT INTO problem_variants (problem_id, variant_id) VALUES (:problem_id, :id)"), {**params, "id": variant_id}
        )


def insert_history(
    connection: Connection, problem_id: int, operation: str, changed_by: int | None, validation_status: str, snapshot_json: str
) -> None:
    """Stores one copy of a problem in the history."""
    connection.execute(
        text(
            "INSERT INTO problems_history (problem_id, operation, changed_by, validation_status, snapshot_json) "
            "VALUES (:problem_id, :operation, :changed_by, :status, :snapshot)"
        ),
        {
            "problem_id": problem_id,
            "operation": operation,
            "changed_by": changed_by,
            "status": validation_status,
            "snapshot": snapshot_json,
        },
    )


def list_history(connection: Connection, problem_id: int) -> list[dict[str, Any]]:
    """Lists the history of a problem (which may no longer exist), oldest first."""
    rows = connection.execute(
        text(
            "SELECT h.id, h.problem_id, h.operation, h.changed_by, u.username AS changed_by_username, h.changed_at, "
            "       h.snapshot_json "
            "FROM problems_history h LEFT JOIN users u ON u.id = h.changed_by "
            "WHERE h.problem_id = :problem_id ORDER BY h.id"
        ),
        {"problem_id": problem_id},
    ).mappings()
    return [dict(row) for row in rows]


def _with_details(connection: Connection, problems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Adds causes (with solutions) and flags to problem rows, with one query per table.

    Args:
        connection: Open database connection.
        problems: Problem rows.

    Returns:
        The same rows, each with ``causes`` and the four flag lists.
    """
    if not problems:
        return []
    ids = [problem["id"] for problem in problems]
    by_id = {problem["id"]: {**problem, "causes": [], **{key: [] for _, key in _FLAG_TABLES.values()}} for problem in problems}

    causes: dict[int, dict[str, Any]] = {}
    for row in _rows_of(connection, "SELECT id, problem_id, position, description FROM problem_causes WHERE problem_id IN :ids ORDER BY problem_id, position", ids):
        cause = {"position": row["position"], "description": row["description"], "solutions": []}
        causes[row["id"]] = cause
        by_id[row["problem_id"]]["causes"].append(cause)
    if causes:
        for row in _rows_of(
            connection,
            "SELECT cause_id, position, description FROM cause_solutions WHERE cause_id IN :ids ORDER BY cause_id, position",
            list(causes),
        ):
            causes[row["cause_id"]]["solutions"].append({"position": row["position"], "description": row["description"]})

    for table, (column, key) in _FLAG_TABLES.items():
        for row in _rows_of(connection, f"SELECT problem_id, {column} AS flagged FROM {table} WHERE problem_id IN :ids ORDER BY id", ids):
            by_id[row["problem_id"]][key].append(row["flagged"])
    return [by_id[problem_id] for problem_id in ids]


def _rows_of(connection: Connection, sql: str, ids: list[int]) -> list[dict[str, Any]]:
    """Runs a query with an ``IN :ids`` list (expanded into one bound parameter per id)."""
    statement = text(sql).bindparams(bindparam("ids", expanding=True))
    return [dict(row) for row in connection.execute(statement, {"ids": ids}).mappings()]


def _escape_like(value: str) -> str:
    """Escapes LIKE wildcards ("!" is the ESCAPE character of the queries)."""
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
