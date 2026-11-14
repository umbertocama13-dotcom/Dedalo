from functools import lru_cache
from typing import Any

import jwt
from fastapi import HTTPException, status
from sqlalchemy import Connection

from app.config import Settings
from app.repositories import users_repository
from app.services.login_attempts import LoginAttemptTracker
from app.services.security import create_access_token, decode_access_token, hash_password, verify_password

INVALID_CREDENTIALS_DETAIL = "Incorrect username or password"
# Response header of a failed login carrying the number of consecutive failures, once the
# warning threshold is reached. A header keeps the body of the error unchanged for clients.
FAILED_ATTEMPTS_HEADER = "X-Failed-Login-Attempts"


@lru_cache
def _dummy_password_hash() -> str:
    """Returns a throwaway bcrypt hash, computed lazily on first use (not at import)."""
    return hash_password("dummy-password-for-timing")


def authenticate_user(
    connection: Connection, username: str, password: str, settings: Settings, attempts: LoginAttemptTracker
) -> tuple[str, int | None]:
    """Checks credentials and issues an access token.

    Unknown user, wrong password and deactivated account all get the same answer, and
    bcrypt runs in every case, so neither the message nor the response time reveals
    which usernames exist or are active.

    Args:
        connection: Open database connection.
        username: Username submitted at login.
        password: Plain-text password submitted at login.
        settings: Settings used to sign the token.
        attempts: Counter of failed logins (warning only, never a block).

    Returns:
        A signed access token, and the number of failed attempts that preceded this login
        if it reached the warning threshold (else None).

    Raises:
        HTTPException: 400 with the same message for unknown user, wrong password and
            deactivated account; with X-Failed-Login-Attempts from the threshold on.
    """
    user = users_repository.get_user_by_username(connection, username)
    # Run bcrypt anyway for an unknown user: otherwise it answers much faster than a
    # wrong password, and response time would reveal which usernames exist.
    password_hash = user["password_hash"] if user is not None else _dummy_password_hash()
    password_ok = verify_password(password, password_hash)
    if user is None or not password_ok or not user["is_active"]:
        failures = attempts.record_failure(username)
        headers = {FAILED_ATTEMPTS_HEADER: str(failures)} if failures is not None else None
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_CREDENTIALS_DETAIL, headers=headers)

    warning = attempts.record_success(username)
    return create_access_token(user_id=user["id"], role=user["role"], settings=settings), warning


def get_user_from_token(connection: Connection, token: str, settings: Settings) -> dict[str, Any]:
    """Resolves a token to the current database user.

    The role is taken from the database, not from the token, so a role change or a
    deleted account takes effect immediately instead of when the token expires.

    Args:
        connection: Open database connection.
        token: Bearer token sent by the client.
        settings: Settings used to validate the token.

    Returns:
        The user row (id, username, role, is_active, created_at), without the password hash.

    Raises:
        HTTPException: 401 if the token is invalid, its user no longer exists or has been
            deactivated (the token stops working at the next request, not at its expiry).
    """
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token, settings)
    except jwt.InvalidTokenError:
        raise credentials_error from None

    user = users_repository.get_user_by_id(connection, payload.user_id)
    if user is None or not user["is_active"]:
        raise credentials_error
    return user
