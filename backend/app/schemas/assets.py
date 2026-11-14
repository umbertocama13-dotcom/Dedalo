"""Input/output models of the plant registry: assets, components, installation (plant + line)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Same limits as the assets and components columns.
MAX_CODE_LENGTH = 50
MAX_NAME_LENGTH = 150

AssetType = Literal["plant", "line", "station", "machine"]


class AssetIn(BaseModel):
    """A station or a machine created by an expert.

    Plant and line are not created here: they are set once, at installation (setup).
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    parent_id: int = Field(gt=0, description="The line for a station, the station for a machine")
    asset_type: Literal["station", "machine"]
    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class AssetUpdate(BaseModel):
    """Editable fields of a station or machine; the type never changes."""

    model_config = ConfigDict(str_strip_whitespace=True)

    parent_id: int = Field(gt=0)
    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    is_active: bool = True


class AssetOut(BaseModel):
    """An asset of the plant hierarchy."""

    id: int
    parent_id: int | None
    asset_type: AssetType
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ComponentIn(BaseModel):
    """A component created by an expert: of one machine, or generic (asset_id empty)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    asset_id: int | None = Field(default=None, gt=0, description="Machine of the component; empty = generic")
    code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class ComponentUpdate(ComponentIn):
    """Editable fields of a component."""

    is_active: bool = True


class ComponentOut(BaseModel):
    """A registered component, with the code and name of its machine."""

    id: int
    asset_id: int | None
    asset_code: str | None
    asset_name: str | None
    code: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class InstallationIn(BaseModel):
    """Plant and line of this installation, set once."""

    model_config = ConfigDict(str_strip_whitespace=True)

    plant_code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    plant_name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    line_code: str = Field(min_length=1, max_length=MAX_CODE_LENGTH)
    line_name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)


class InstallationOut(BaseModel):
    """Plant and line of this installation; the chat stays blocked while ``configured`` is False."""

    configured: bool
    plant: AssetOut | None
    line: AssetOut | None
