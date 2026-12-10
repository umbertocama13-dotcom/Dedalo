from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm

from app.dependencies import AppSettings, CurrentUser, DbConnection
from app.schemas.auth import TokenResponse, UserOut
from app.schemas.common import MessageResponse
from app.schemas.users import PasswordChangeIn
from app.services import auth_service, user_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], request: Request, connection: DbConnection, settings: AppSettings
) -> TokenResponse:
    """Exchanges username and password (form fields) for a bearer token.

    After several failed attempts for the same username the error carries the header
    X-Failed-Login-Attempts, and the next successful login returns failed_attempts_warning.
    """
    token, warning = auth_service.authenticate_user(
        connection, form.username, form.password, settings, request.app.state.login_attempts
    )
    return TokenResponse(access_token=token, failed_attempts_warning=warning)


@router.post("/password", response_model=MessageResponse)
def change_password(body: PasswordChangeIn, user: CurrentUser, connection: DbConnection) -> MessageResponse:
    """Changes the password of the logged-in user (400 if the current one is wrong)."""
    user_service.change_own_password(connection, user.id, body)
    return MessageResponse(message="Password changed")


@router.get("/me", response_model=UserOut)
def read_current_user(user: CurrentUser) -> UserOut:
    """Returns the authenticated user, so the frontend knows the role."""
    return user
