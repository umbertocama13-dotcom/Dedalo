from pydantic import BaseModel, ConfigDict, Field

# Same limits as the product_families and cycle_phases columns.
MAX_FAMILY_NAME_LENGTH = 100
MAX_PHASE_NAME_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 2000


class FamilyIn(BaseModel):
    """A product family written by an expert."""

    model_config = ConfigDict(str_strip_whitespace=True)

    family_name: str = Field(min_length=1, max_length=MAX_FAMILY_NAME_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_DESCRIPTION_LENGTH)


class PhaseIn(BaseModel):
    """A phase of a family's cycle written by an expert."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # SMALLINT UNSIGNED on MySQL, CHECK (>= 0) on SQLite.
    phase_number: int = Field(ge=0, le=65535)
    phase_name: str = Field(min_length=1, max_length=MAX_PHASE_NAME_LENGTH)


class FamilyOut(BaseModel):
    """A product family."""

    id: int
    family_name: str
    description: str | None


class PhaseOut(BaseModel):
    """A phase of a family's work cycle."""

    id: int
    family_id: int
    phase_number: int
    phase_name: str
