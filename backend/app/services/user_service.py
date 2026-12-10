"""User management: list, create, reset passwords, activate/deactivate (expert); change
one's own password (any user). Users are never deleted: sessions and history point at them.

Status codes: 400 for a password over the bcrypt limit or a wrong current password, 404
for an unknown user, 409 for a username already taken or a deactivation that would lock
the installation out.
"""

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import Connection
from sqlalchemy.exc import IntegrityError

from app.repositories import users_repository
from app.schemas.auth import UserOut
from app.schemas.users import PasswordChangeIn, PasswordResetIn, UserIn
from app.services.security import hash_password, verify_password


def list_users(connection: Connection) -> list[UserOut]:
    """Lists every user.

    Args:
        connection: Open database connection.

    Returns:
        The users ordered by username, without password hashes.
    """
    return [UserOut.model_validate(row) for row in users_repository.list_users(connection)]


def create_user(connection: Connection, data: UserIn) -> UserOut:
    """Creates a user with a bcrypt-hashed password.

    Args:
        connection: Open database connection.
        data: Validated username, password and role.

    Returns:
        The new user.

    Raises:
        HTTPException: 400 if the password exceeds bcrypt's 72-byte limit,
            409 if the username is already taken (ignoring case).
    """
    try:
        password_hash = hash_password(data.password)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Password too long: at most 72 bytes"
        ) from error

    if users_repository.get_user_by_username(connection, data.username) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    try:
        new_id = users_repository.insert_user(connection, data.username, password_hash, data.role)
    except IntegrityError as error:
        # Two requests creating the same username at the same moment: the UNIQUE constraint decides.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists") from error
    return UserOut(id=new_id, username=data.username, role=data.role)


def change_own_password(connection: Connection, user_id: int, data: PasswordChangeIn) -> None:
    """Changes the password of the logged-in user after checking the current one.

    Args:
        connection: Open database connection.
        user_id: The authenticated user.
        data: Current and new password.

    Raises:
        HTTPException: 400 if the current password is wrong or the new one exceeds 72 bytes.
    """
    current_hash = users_repository.get_password_hash(connection, user_id)
    if current_hash is None or not verify_password(data.current_password, current_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is wrong")
    users_repository.update_password_hash(connection, user_id, _hash_or_400(data.new_password))


def reset_password(connection: Connection, user_id: int, data: PasswordResetIn) -> UserOut:
    """Sets a new password for a user (expert action, e.g. a forgotten password).

    Args:
        connection: Open database connection.
        user_id: User whose password is reset.
        data: The new password.

    Returns:
        The user.

    Raises:
        HTTPException: 404 if the user does not exist, 400 for a password over 72 bytes.
    """
    user = _require_user(connection, user_id)
    users_repository.update_password_hash(connection, user_id, _hash_or_400(data.password))
    return UserOut.model_validate(user)


def set_active(connection: Connection, user_id: int, is_active: bool, acting_user_id: int) -> UserOut:
    """Activates or deactivates a user; a deactivated user loses access at the next request.

    Args:
        connection: Open database connection.
        user_id: User to change.
        is_active: New state.
        acting_user_id: Expert making the change.

    Returns:
        The updated user.

    Raises:
        HTTPException: 404 if the user does not exist; 409 for deactivating oneself or the
            last active expert (nobody could manage users any more).
    """
    user = _require_user(connection, user_id)
    if not is_active and user["is_active"]:
        if user_id == acting_user_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You cannot deactivate your own account")
        if user["role"] == "expert" and users_repository.count_active_experts(connection) <= 1:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The last active expert cannot be deactivated")
    users_repository.set_active(connection, user_id, is_active)
    return UserOut.model_validate(_require_user(connection, user_id))


def _require_user(connection: Connection, user_id: int) -> dict[str, Any]:
    """Returns the user row or raises 404."""
    user = users_repository.get_user_by_id(connection, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _hash_or_400(password: str) -> str:
    """Hashes a password, turning bcrypt's 72-byte limit into a 400 instead of a 500."""
    try:
        return hash_password(password)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password too long: at most 72 bytes") from error
