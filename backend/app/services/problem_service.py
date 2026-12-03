"""Knowledge base management: problems with their causes, solutions and flags.

* A problem is always written whole: saving it replaces causes, solutions and flags. Causes
  and solutions are numbered by their order (Causa 1, 2...); the statistics of a cause follow
  the problem id and the cause number, so a corrected text keeps them.
* Every flagged element must exist (404). Flagging an inactive element is refused (400),
  unless the problem already had that flag: deactivating a line must not make its problems
  impossible to save.
* A component can be flagged only together with its line (400); the database enforces the
  same rule with a composite foreign key.
* Every change stores a full copy of the problem in the history; a delete stores the last state.

Status codes: 404 for a problem or a flagged element that does not exist, 400 for an inactive
element or a component whose line is not flagged.
"""

import json
from collections.abc import Callable, Sequence
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import chat_log_repository, problems_repository, registry_repository
from app.schemas.problems import ProblemContent, ProblemHistoryOut, ProblemIn, ProblemOut
from app.services import chat_log_service


def list_problems(
    connection: Connection, search: str | None = None, validation_status: str | None = None
) -> list[ProblemOut]:
    """Lists problems, optionally filtered by text and validation status.

    Args:
        connection: Open database connection.
        search: Substring searched in problem, causes and solutions.
        validation_status: Only "draft" (to validate) or only "validated" problems.

    Returns:
        The problems ordered by id.
    """
    return [ProblemOut.model_validate(row) for row in problems_repository.list_problems(connection, search, validation_status)]


def get_problem(connection: Connection, problem_id: int) -> ProblemOut:
    """Fetches one problem.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    row = problems_repository.get_problem(connection, problem_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found")
    return ProblemOut.model_validate(row)


def create_problem(
    connection: Connection,
    data: ProblemIn,
    created_by: int,
    operation: str = "create",
    source_conversation_id: str | None = None,
) -> ProblemOut:
    """Creates a problem with its causes, solutions and flags, optionally from a logged search.

    With ``source_conversation_id`` the logged search is folded into the usage counters and
    deleted in the same transaction as the creation: if one fails, neither happens.

    Args:
        connection: Open database connection.
        data: The whole problem.
        created_by: Expert creating it.
        operation: Recorded in the history: "create", or "import" for the CSV.
        source_conversation_id: Logged search the problem was written from.

    Returns:
        The stored problem.

    Raises:
        HTTPException: 404 for an unknown flagged element or source search, 400 for an
            inactive element or a component whose line is not flagged.
    """
    # Checked first, so a wrong id fails before anything is written.
    if source_conversation_id is not None and chat_log_repository.get_session(connection, source_conversation_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found in the log")
    components = _check_flags(connection, data, current=None)
    problem_id = problems_repository.insert_problem(connection, data.description, data.validation_status, created_by)
    _write_content(connection, problem_id, data, components)
    problem = _record(connection, problem_id, operation, created_by)
    if source_conversation_id is not None:
        chat_log_service.discard_session(connection, source_conversation_id)
    return problem


def update_problem(
    connection: Connection, problem_id: int, data: ProblemIn, updated_by: int, operation: str = "update"
) -> ProblemOut:
    """Replaces a whole problem: texts, causes, solutions, flags and validation status.

    Args:
        connection: Open database connection.
        problem_id: The problem.
        data: Its new content.
        updated_by: Expert making the change.
        operation: Recorded in the history: "update", or "import" for the CSV.

    Returns:
        The updated problem.

    Raises:
        HTTPException: 404 if the problem or a flagged element do not exist, 400 for an
            inactive element newly flagged or a component whose line is not flagged.
    """
    current = get_problem(connection, problem_id)
    components = _check_flags(connection, data, current=current)
    problems_repository.update_problem(connection, problem_id, data.description, data.validation_status, updated_by)
    _write_content(connection, problem_id, data, components)
    return _record(connection, problem_id, operation, updated_by)


def validate_problem(connection: Connection, problem_id: int, validated_by: int) -> ProblemOut:
    """Marks a problem as validated, so the chat proposes it. Any expert can do it.

    Validating an already validated problem changes nothing and writes no history.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    current = get_problem(connection, problem_id)
    if current.validation_status == "validated":
        return current
    problems_repository.set_validation_status(connection, problem_id, "validated", validated_by)
    return _record(connection, problem_id, "validate", validated_by)


def delete_problem(connection: Connection, problem_id: int, deleted_by: int) -> None:
    """Deletes a problem, keeping a copy of its last state in the history.

    Raises:
        HTTPException: 404 if it does not exist.
    """
    current = get_problem(connection, problem_id)
    # Copied first: after the delete there is nothing left to copy. Rolled back with the
    # request transaction if the delete fails.
    _insert_history(connection, current, "delete", deleted_by)
    problems_repository.delete_problem(connection, problem_id)


def get_history(connection: Connection, problem_id: int) -> list[ProblemHistoryOut]:
    """Returns the history of a problem, also after it was deleted.

    Raises:
        HTTPException: 404 if the problem has neither a row nor any history.
    """
    entries = problems_repository.list_history(connection, problem_id)
    if not entries:
        get_problem(connection, problem_id)
    return [
        ProblemHistoryOut.model_validate({**entry, "snapshot": json.loads(entry["snapshot_json"])}) for entry in entries
    ]


def _write_content(connection: Connection, problem_id: int, data: ProblemIn, components: Sequence[tuple[int, int]]) -> None:
    problems_repository.replace_content(
        connection,
        problem_id,
        causes=[(cause.description, [solution.description for solution in cause.solutions]) for cause in data.causes],
        line_ids=data.line_ids,
        components=components,
        model_ids=data.model_ids,
        variant_ids=data.variant_ids,
    )


def _record(connection: Connection, problem_id: int, operation: str, changed_by: int) -> ProblemOut:
    """Reads the problem after a change and stores its copy in the history."""
    problem = get_problem(connection, problem_id)
    _insert_history(connection, problem, operation, changed_by)
    return problem


def _insert_history(connection: Connection, problem: ProblemOut, operation: str, changed_by: int) -> None:
    snapshot = ProblemContent.model_validate(problem.model_dump()).model_dump()
    problems_repository.insert_history(
        connection,
        problem.id,
        operation,
        changed_by,
        problem.validation_status,
        # ensure_ascii=False: accented letters stay readable in the stored text.
        json.dumps(snapshot, ensure_ascii=False),
    )


def _check_flags(connection: Connection, data: ProblemIn, current: ProblemOut | None) -> list[tuple[int, int]]:
    """Checks every flagged element and returns the components with their lines.

    Args:
        connection: Open database connection.
        data: The problem being saved.
        current: The problem as stored now, None when creating: its flags may point at
            elements deactivated in the meantime.

    Returns:
        (component id, line id) of each flagged component.

    Raises:
        HTTPException: 404 for an unknown element, 400 for an inactive element not flagged
            before, or a component whose line is not flagged.
    """
    _check_elements(connection, data.line_ids, current.line_ids if current else [], registry_repository.get_line, "Production line")
    _check_elements(connection, data.model_ids, current.model_ids if current else [], registry_repository.get_model, "Model")
    _check_elements(connection, data.variant_ids, current.variant_ids if current else [], registry_repository.get_variant, "Variant")
    components = _check_elements(
        connection, data.component_ids, current.component_ids if current else [], registry_repository.get_component, "Component"
    )
    flagged_lines = set(data.line_ids)
    for component in components:
        if component["line_id"] not in flagged_lines:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Component {component['code']} is flagged but its production line is not",
            )
    return [(component["id"], component["line_id"]) for component in components]


def _check_elements(
    connection: Connection,
    ids: Sequence[int],
    already_flagged: Sequence[int],
    fetch: Callable[[Connection, int], dict[str, Any] | None],
    label: str,
) -> list[dict[str, Any]]:
    """Fetches the flagged elements of one kind, refusing unknown ones and newly flagged inactive ones."""
    elements = []
    for element_id in ids:
        element = fetch(connection, element_id)
        if element is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} {element_id} not found")
        if not element["is_active"] and element_id not in already_flagged:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{label} {element_id} is deactivated")
        elements.append(element)
    return elements
