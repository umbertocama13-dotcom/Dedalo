from typing import Literal

from pydantic import BaseModel


class TokenResponse(BaseModel):
    """Access token returned by the login endpoint (OAuth2 password flow format)."""

    access_token: str
    token_type: str = "bearer"
    # Set when several failed logins for this username preceded this one: the frontend shows
    # the warning once (the counter restarts after a successful login).
    failed_attempts_warning: int | None = None


class UserOut(BaseModel):
    """Public view of a user: never includes the password hash."""

    id: int
    username: str
    role: Literal["expert", "operator"]
    is_active: bool = True
