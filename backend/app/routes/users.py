"""User management endpoints (expert only). Users are deactivated, never deleted."""

from fastapi import APIRouter, status

from app.dependencies import DbConnection, ExpertUser
from app.schemas.auth import UserOut
from app.schemas.users import PasswordResetIn, UserActiveIn, UserIn
from app.services import user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(_: ExpertUser, connection: DbConnection) -> list[UserOut]:
    """Lists every user (expert only)."""
    return user_service.list_users(connection)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(body: UserIn, _: ExpertUser, connection: DbConnection) -> UserOut:
    """Creates an operator or expert account (expert only)."""
    return user_service.create_user(connection, body)


@router.put("/{user_id}/password", response_model=UserOut)
def reset_password(user_id: int, body: PasswordResetIn, _: ExpertUser, connection: DbConnection) -> UserOut:
    """Sets a new password for a user (expert only)."""
    return user_service.reset_password(connection, user_id, body)


@router.put("/{user_id}/active", response_model=UserOut)
def set_active(user_id: int, body: UserActiveIn, expert: ExpertUser, connection: DbConnection) -> UserOut:
    """Activates or deactivates a user (expert only; not oneself, not the last active expert)."""
    return user_service.set_active(connection, user_id, body.is_active, acting_user_id=expert.id)
