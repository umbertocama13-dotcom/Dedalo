from typing import Any

from sqlalchemy import Connection, text


def get_user_by_username(connection: Connection, username: str) -> dict[str, Any] | None:
    """Fetches a user by username, including the password hash for login checks.

    The comparison ignores case: MySQL's collation and SQLite's NOCASE column both do.

    Args:
        connection: Open database connection.
        username: Username to look up.

    Returns:
        The user row as a dict, or None if no user has that username.
    """
    row = connection.execute(
        text("SELECT id, username, password_hash, role, is_active, created_at FROM users WHERE username = :username"),
        {"username": username},
    ).mappings().first()
    return _normalize(row) if row else None


def get_user_by_id(connection: Connection, user_id: int) -> dict[str, Any] | None:
    """Fetches a user by id, without the password hash.

    Args:
        connection: Open database connection.
        user_id: Primary key of the user.

    Returns:
        The user row as a dict, or None if the user does not exist.
    """
    row = connection.execute(
        text("SELECT id, username, role, is_active, created_at FROM users WHERE id = :user_id"),
        {"user_id": user_id},
    ).mappings().first()
    return _normalize(row) if row else None


def get_password_hash(connection: Connection, user_id: int) -> str | None:
    """Returns the bcrypt hash of a user's password, for the password change check."""
    return connection.execute(
        text("SELECT password_hash FROM users WHERE id = :user_id"), {"user_id": user_id}
    ).scalar_one_or_none()


def count_users(connection: Connection) -> int:
    """Counts the users, used to know whether the first-start setup is still needed.

    Args:
        connection: Open database connection.

    Returns:
        The number of users.
    """
    return int(connection.execute(text("SELECT COUNT(*) FROM users")).scalar_one())


def list_users(connection: Connection) -> list[dict[str, Any]]:
    """Lists every user, without password hashes.

    Args:
        connection: Open database connection.

    Returns:
        User rows as dicts, ordered by username.
    """
    rows = connection.execute(
        text("SELECT id, username, role, is_active, created_at FROM users ORDER BY username")
    ).mappings().all()
    return [_normalize(row) for row in rows]


def count_active_experts(connection: Connection) -> int:
    """Counts the active experts: the last one cannot be deactivated."""
    return int(
        connection.execute(text("SELECT COUNT(*) FROM users WHERE role = 'expert' AND is_active = :yes"), {"yes": True}).scalar_one()
    )


def update_password_hash(connection: Connection, user_id: int, password_hash: str) -> bool:
    """Replaces the password hash of a user.

    Returns:
        True if the user exists.
    """
    result = connection.execute(
        text("UPDATE users SET password_hash = :password_hash WHERE id = :user_id"),
        {"user_id": user_id, "password_hash": password_hash},
    )
    return result.rowcount > 0


def set_active(connection: Connection, user_id: int, is_active: bool) -> bool:
    """Activates or deactivates a user.

    Returns:
        True if the user exists.
    """
    result = connection.execute(
        text("UPDATE users SET is_active = :is_active WHERE id = :user_id"), {"user_id": user_id, "is_active": is_active}
    )
    return result.rowcount > 0


def _normalize(row: Any) -> dict[str, Any]:
    """Turns a result row into a dict with is_active as a real boolean (MySQL returns 0/1)."""
    values = dict(row)
    values["is_active"] = bool(values["is_active"])
    return values


def insert_user(connection: Connection, username: str, password_hash: str, role: str) -> int:
    """Inserts a user.

    Args:
        connection: Open database connection.
        username: Unique username (case-insensitive).
        password_hash: bcrypt hash of the password, never the plain text.
        role: "expert" or "operator".

    Returns:
        The id of the new user.
    """
    result = connection.execute(
        text("INSERT INTO users (username, password_hash, role) VALUES (:username, :password_hash, :role)"),
        {"username": username, "password_hash": password_hash, "role": role},
    )
    return int(result.lastrowid)
