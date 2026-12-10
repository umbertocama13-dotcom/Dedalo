"""First-start setup of an installation without users.

The installer ships no credentials: the person who opens the app first creates the
expert account. The setup endpoint works only while the users table is empty, so it
cannot be used to create extra accounts later.

The sample data (a registry and its problems) goes through the same imports an expert uses,
then the problems are validated: they are meant to be tried in the chat at once.
"""

from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.repositories import problems_repository, registry_repository, users_repository
from app.schemas.users import SetupIn, SetupResult, UserIn
from app.services import problem_import_service, problem_service, registry_import_service, user_service


def needs_setup(connection: Connection) -> bool:
    """Tells whether the application has no users yet.

    Args:
        connection: Open database connection.

    Returns:
        True if the first expert still has to be created.
    """
    return users_repository.count_users(connection) == 0


def sample_data_available(sample_registry: Path | None, sample_problems: Path | None) -> bool:
    """Tells whether this installation ships the sample data (desktop app, not a server)."""
    return sample_registry is not None and sample_problems is not None and sample_registry.is_file() and sample_problems.is_file()


def create_first_expert(
    connection: Connection, data: SetupIn, sample_registry: Path | None, sample_problems: Path | None
) -> SetupResult:
    """Creates the first expert, the plant if given, and optionally the sample data.

    Known limit: two setup requests sent at the very same moment could both create an
    expert. On a single-PC install only one person is looking at the setup screen.

    Args:
        connection: Open database connection with the request transaction.
        data: Username, password, plant and sample-data choice.
        sample_registry: Registry CSV of the sample data, or None if not available.
        sample_problems: Problems CSV of the sample data, or None if not available.

    Returns:
        The new expert and how many sample problems were loaded.

    Raises:
        HTTPException: 409 if a user already exists; 400 if the sample data was requested but
            is not available, or the password is too long.
    """
    if not needs_setup(connection):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Setup already completed")
    if data.load_sample_diagnostics and not sample_data_available(sample_registry, sample_problems):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sample data is not available in this installation")

    expert = user_service.create_user(connection, UserIn(username=data.username, password=data.password, role="expert"))
    if data.plant_code is not None:
        registry_repository.save_plant(connection, data.plant_code, data.plant_name)
    loaded = 0
    if data.load_sample_diagnostics:
        loaded = load_sample_data(connection, sample_registry.read_bytes(), sample_problems.read_bytes(), expert.id)
    return SetupResult(user=expert, sample_problems_loaded=loaded)


def load_sample_data(connection: Connection, registry_csv: bytes, problems_csv: bytes, expert_id: int) -> int:
    """Loads a registry and its problems through the CSV imports, and validates the problems.

    Also used by the matching quality tests and by scripts/evaluate_matching.py, which need a
    database with the sample data.

    Args:
        connection: Open database connection, in the caller's transaction.
        registry_csv: Content of the registry CSV.
        problems_csv: Content of the problems CSV, whose flags refer to that registry.
        expert_id: Author of the problems and of their validation.

    Returns:
        How many problems were created.

    Raises:
        HTTPException: 400 with the import report if one of the files has errors.
    """
    registry_import_service.import_registry_csv(connection, registry_csv, dry_run=False)
    report = problem_import_service.import_problems_csv(connection, problems_csv, imported_by=expert_id, dry_run=False)
    for problem in problems_repository.list_problems(connection, validation_status="draft"):
        problem_service.validate_problem(connection, problem["id"], validated_by=expert_id)
    return report.to_create
