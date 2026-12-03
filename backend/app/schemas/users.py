from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.registry import MAX_CODE_LENGTH, MAX_NAME_LENGTH
from app.schemas.auth import UserOut

# Letters, digits, dot, dash and underscore: no spaces, so a username is never ambiguous to type.
USERNAME_PATTERN = r"^[A-Za-z0-9._-]+$"
MIN_PASSWORD_LENGTH = 8


class UserIn(BaseModel):
    """Fields an expert provides to create a user."""

    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    # Not stripped: spaces are valid password characters. The 72-byte bcrypt limit is checked when hashing.
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    role: Literal["expert", "operator"]


class PasswordChangeIn(BaseModel):
    """A user changing their own password: the current one is asked again."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


class PasswordResetIn(BaseModel):
    """An expert setting a new password for another user."""

    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


class UserActiveIn(BaseModel):
    """Activation or deactivation of a user."""

    is_active: bool


class SetupIn(BaseModel):
    """First-start setup: the first expert, the plant, and whether to load the sample data.

    The plant is the header of the knowledge base; lines, stations and components are created
    afterwards in the registry. It is optional for API compatibility (a client that sends only
    the expert): the expert can set it later in the registry.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    # The name predates the 3.0 sample data (registry and problems), kept for API compatibility.
    load_sample_diagnostics: bool = True
    plant_code: str | None = Field(default=None, min_length=1, max_length=MAX_CODE_LENGTH)
    plant_name: str | None = Field(default=None, min_length=1, max_length=MAX_NAME_LENGTH)

    @model_validator(mode="after")
    def _plant_pair(self) -> Self:
        """Code and name of the plant go together."""
        if (self.plant_code is None) != (self.plant_name is None):
            raise ValueError("plant_code and plant_name must be given together")
        return self


class SetupStatus(BaseModel):
    """Whether the application still needs its first expert, and whether sample data can be loaded."""

    needs_setup: bool
    # False on a server install (no sample files): the setup screen hides the option.
    sample_diagnostics_available: bool = False


class SetupResult(BaseModel):
    """Outcome of the first-start setup."""

    user: UserOut
    # Problems of the sample data (0 when not requested).
    sample_problems_loaded: int = 0
