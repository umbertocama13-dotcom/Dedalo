"""Input/output models of the registry: plant, production lines, stations, components, models, variants."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Same limits as the columns (migration 0007).
MAX_CODE_LENGTH = 50
MAX_NAME_LENGTH = 150
MAX_TYPE_LENGTH = 50


class _Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


def _empty_to_none(value: object) -> object:
    """Turns an empty optional text into None, so "" and a missing value are stored the same way."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


class PlantIn(_Input):
    """The plant: only the header that tells where the knowledge base comes from."""

    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class PlantOut(BaseModel):
    code: str
    name: str


class LineIn(_Input):
    """A new production line."""

    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class LineUpdate(LineIn):
    """Editable fields of a line: the code too, but only from the app (never from the CSV)."""

    is_active: bool = True


class LineOut(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class StationIn(_Input):
    """A new station. Nothing of it can change afterwards: it can only be deactivated."""

    line_id: int = Field(gt=0)
    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    position: int = Field(ge=0, description="Position in the flow of the line")


class StationUpdate(_Input):
    """The only change allowed on a station: (de)activating it."""

    is_active: bool


class StationOut(BaseModel):
    id: int
    line_id: int
    code: str
    name: str
    position: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ComponentUpdate(_Input):
    """Editable fields of a component: code and station never change."""

    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    component_type: str | None = Field(default=None, max_length=MAX_TYPE_LENGTH)
    manufacturer_model: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    is_active: bool = True

    _optional_texts = field_validator("component_type", "manufacturer_model", mode="before")(_empty_to_none)


class ComponentIn(_Input):
    """A new component (machine) of a station; its line is the line of the station."""

    station_id: int = Field(gt=0)
    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    component_type: str | None = Field(default=None, max_length=MAX_TYPE_LENGTH)
    manufacturer_model: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)

    _optional_texts = field_validator("component_type", "manufacturer_model", mode="before")(_empty_to_none)


class ComponentOut(BaseModel):
    id: int
    line_id: int
    station_id: int
    code: str
    name: str
    component_type: str | None
    manufacturer_model: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ModelIn(_Input):
    """A product model: the common name of its variants (e.g. "Motore 4500")."""

    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class ModelUpdate(ModelIn):
    is_active: bool = True


class ModelOut(BaseModel):
    id: int
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VariantUpdate(_Input):
    """Editable fields of a variant: its model and the lines it is processed on. The code never changes."""

    model_id: int = Field(gt=0)
    line_ids: list[int] = Field(default_factory=list)
    is_active: bool = True

    @field_validator("line_ids")
    @classmethod
    def _unique_lines(cls, value: list[int]) -> list[int]:
        """Removes repeated ids, keeping the order (a line is either flagged or not)."""
        return list(dict.fromkeys(value))


class VariantIn(VariantUpdate):
    """A new variant, identified by a code unique in the whole plant (e.g. "M-4500")."""

    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    is_active: bool = True


class VariantOut(BaseModel):
    id: int
    model_id: int
    code: str
    is_active: bool
    line_ids: list[int]
    created_at: datetime
    updated_at: datetime


class RegistryOut(BaseModel):
    """The whole registry, inactive elements included (the client filters them)."""

    plant: PlantOut | None
    lines: list[LineOut]
    stations: list[StationOut]
    components: list[ComponentOut]
    models: list[ModelOut]
    variants: list[VariantOut]
