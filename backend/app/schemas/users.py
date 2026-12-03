from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.assets import MAX_CODE_LENGTH, MAX_NAME_LENGTH, InstallationIn, InstallationOut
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

    The plant is the header of the 3.0 knowledge base (its lines are created in the registry).
    The line is still accepted for the 2.x interface, which needs plant and line together;
    without a plant nothing is configured (API compatibility with clients that send only the expert).
    """

    username: str = Field(min_length=3, max_length=50, pattern=USERNAME_PATTERN)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    load_sample_diagnostics: bool = True
    plant_code: str | None = Field(default=None, min_length=1, max_length=MAX_CODE_LENGTH)
    plant_name: str | None = Field(default=None, min_length=1, max_length=MAX_NAME_LENGTH)
    line_code: str | None = Field(default=None, min_length=1, max_length=MAX_CODE_LENGTH)
    line_name: str | None = Field(default=None, min_length=1, max_length=MAX_NAME_LENGTH)

    @model_validator(mode="after")
    def _installation_pairs(self) -> Self:
        """Code and name go together; a line needs its plant."""
        if (self.plant_code is None) != (self.plant_name is None):
            raise ValueError("plant_code and plant_name must be given together")
        if (self.line_code is None) != (self.line_name is None):
            raise ValueError("line_code and line_name must be given together")
        if self.line_code is not None and self.plant_code is None:
            raise ValueError("line_code requires plant_code: plant and line go together")
        return self

    def installation(self) -> InstallationIn | None:
        """Returns plant and line as an InstallationIn, or None if they were not given."""
        if self.line_code is None:
            return None
        return InstallationIn(
            plant_code=self.plant_code, plant_name=self.plant_name, line_code=self.line_code, line_name=self.line_name
        )


class SetupStatus(BaseModel):
    """Whether the application still needs its first expert, and whether sample data can be loaded."""

    needs_setup: bool
    # False on a server install (no SAMPLE_DIAGNOSTICS_CSV): the setup screen hides the option.
    sample_diagnostics_available: bool = False


class SetupResult(BaseModel):
    """Outcome of the first-start setup."""

    user: UserOut
    sample_diagnostics_loaded: int
    # Problems of the 3.0 sample data (0 when not requested or not available).
    sample_problems_loaded: int = 0
    installation: InstallationOut
