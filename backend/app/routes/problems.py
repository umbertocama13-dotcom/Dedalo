"""Knowledge base endpoints (problems): reading is open to every authenticated user; writing,
validation and history are expert-only."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response, UploadFile, status

from app.dependencies import AppSettings, CurrentUser, DbConnection, ExpertUser
from app.routes.downloads import CSV_RESPONSES, csv_download
from app.schemas.common import MessageResponse
from app.schemas.imports import CsvImportReport
from app.schemas.problems import ProblemHistoryOut, ProblemIn, ProblemOut
from app.services import problem_import_service, problem_service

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


# The fixed paths below are declared before "/{problem_id}": routes are matched in order, and
# "export" would otherwise be taken as a (non-numeric) problem id.


@router.get("/export", response_class=Response, responses=CSV_RESPONSES)
def export_problems(_: ExpertUser, connection: DbConnection) -> Response:
    """Downloads every problem as CSV (expert only)."""
    return csv_download(problem_import_service.export_problems_csv(connection), "dedalo_problemi.csv")


@router.get("/import-template", response_class=Response, responses=CSV_RESPONSES)
def download_import_template(_: ExpertUser, connection: DbConnection) -> Response:
    """Downloads the CSV template: one column per active element of the registry and an example row (expert only)."""
    return csv_download(problem_import_service.template_problems_csv(connection), "dedalo_modello_problemi.csv")


@router.post("/import", response_model=CsvImportReport)
def import_problems(
    expert: ExpertUser, connection: DbConnection, settings: AppSettings, request: Request, file: UploadFile, dry_run: bool = True
) -> CsvImportReport:
    """Imports problems from a CSV file (expert only).

    With dry_run=true (the default) nothing is written and the report shows what would change.
    With dry_run=false the file is written only if it has no errors (otherwise 400). Very
    similar descriptions are reported as warnings and never block the import.
    """
    # One byte more than the limit is enough to know the file is too large without reading all of it.
    data = file.file.read(problem_import_service.MAX_FILE_BYTES + 1)
    return problem_import_service.import_problems_csv(
        connection,
        data,
        imported_by=expert.id,
        dry_run=dry_run,
        embedding_cache=request.app.state.embedding_cache,
        duplicate_threshold=settings.import_duplicate_threshold,
    )


@router.get("/{problem_id}", response_model=ProblemOut)
def get_problem(problem_id: int, _: CurrentUser, connection: DbConnection) -> ProblemOut:
    """Returns one problem."""
    return problem_service.get_problem(connection, problem_id)


@router.post("", response_model=ProblemOut, status_code=status.HTTP_201_CREATED)
def create_problem(
    body: ProblemIn, expert: ExpertUser, connection: DbConnection, source_conversation_id: UUID | None = None
) -> ProblemOut:
    """Creates a problem with its causes, solutions and flags (expert only).

    With source_conversation_id the logged search it was written from is deleted in the same
    transaction (after being folded into the usage counters).
    """
    source = str(source_conversation_id) if source_conversation_id is not None else None
    return problem_service.create_problem(connection, body, created_by=expert.id, source_conversation_id=source)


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
