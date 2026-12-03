"""Knowledge base endpoints (problems): reading is open to every authenticated user; writing,
validation and history are expert-only."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.dependencies import CurrentUser, DbConnection, ExpertUser
from app.schemas.common import MessageResponse
from app.schemas.problems import ProblemHistoryOut, ProblemIn, ProblemOut
from app.services import problem_service

router = APIRouter(prefix="/problems", tags=["problems"])


@router.get("", response_model=list[ProblemOut])
def list_problems(
    _: CurrentUser,
    connection: DbConnection,
    search: Annotated[str | None, Query(max_length=100)] = None,
    validation_status: Literal["draft", "validated"] | None = None,
) -> list[ProblemOut]:
    """Lists problems with causes, solutions and flags, optionally filtered by text and status."""
    return problem_service.list_problems(connection, search, validation_status)


@router.get("/{problem_id}", response_model=ProblemOut)
def get_problem(problem_id: int, _: CurrentUser, connection: DbConnection) -> ProblemOut:
    """Returns one problem."""
    return problem_service.get_problem(connection, problem_id)


@router.post("", response_model=ProblemOut, status_code=status.HTTP_201_CREATED)
def create_problem(body: ProblemIn, expert: ExpertUser, connection: DbConnection) -> ProblemOut:
    """Creates a problem with its causes, solutions and flags (expert only)."""
    return problem_service.create_problem(connection, body, created_by=expert.id)


@router.put("/{problem_id}", response_model=ProblemOut)
def update_problem(problem_id: int, body: ProblemIn, expert: ExpertUser, connection: DbConnection) -> ProblemOut:
    """Replaces a whole problem, validation status included (expert only)."""
    return problem_service.update_problem(connection, problem_id, body, updated_by=expert.id)


@router.post("/{problem_id}/validate", response_model=ProblemOut)
def validate_problem(problem_id: int, expert: ExpertUser, connection: DbConnection) -> ProblemOut:
    """Validates a draft problem, so the chat proposes it (any expert)."""
    return problem_service.validate_problem(connection, problem_id, validated_by=expert.id)


@router.get("/{problem_id}/history", response_model=list[ProblemHistoryOut])
def get_history(problem_id: int, _: ExpertUser, connection: DbConnection) -> list[ProblemHistoryOut]:
    """Returns every change of a problem, also after it was deleted (expert only)."""
    return problem_service.get_history(connection, problem_id)


@router.delete("/{problem_id}", response_model=MessageResponse)
def delete_problem(problem_id: int, expert: ExpertUser, connection: DbConnection) -> MessageResponse:
    """Deletes a problem; its history stays (expert only)."""
    problem_service.delete_problem(connection, problem_id, deleted_by=expert.id)
    return MessageResponse(message="Problem deleted")
