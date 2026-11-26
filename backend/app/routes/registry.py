"""Registry endpoints. Reading is open to every authenticated user (the chat needs lines,
components and models); writing is expert-only. There is no DELETE: elements are
deactivated, never deleted."""

from fastapi import APIRouter, status

from app.dependencies import CurrentUser, DbConnection, ExpertUser
from app.schemas.registry import (
    ComponentIn,
    ComponentOut,
    ComponentUpdate,
    LineIn,
    LineOut,
    LineUpdate,
    ModelIn,
    ModelOut,
    ModelUpdate,
    PlantIn,
    PlantOut,
    RegistryOut,
    StationIn,
    StationOut,
    StationUpdate,
    VariantIn,
    VariantOut,
    VariantUpdate,
)
from app.services import registry_service

router = APIRouter(prefix="/registry", tags=["registry"])


@router.get("", response_model=RegistryOut)
def get_registry(_: CurrentUser, connection: DbConnection) -> RegistryOut:
    """The whole registry, inactive elements included (the client filters them)."""
    return registry_service.get_registry(connection)


@router.put("/plant", response_model=PlantOut)
def save_plant(body: PlantIn, _: ExpertUser, connection: DbConnection) -> PlantOut:
    """Sets or corrects the plant shown as header of the knowledge base (expert only)."""
    return registry_service.save_plant(connection, body)


@router.post("/lines", response_model=LineOut, status_code=status.HTTP_201_CREATED)
def create_line(body: LineIn, _: ExpertUser, connection: DbConnection) -> LineOut:
    """Creates a production line (expert only)."""
    return registry_service.create_line(connection, body)


@router.put("/lines/{line_id}", response_model=LineOut)
def update_line(line_id: int, body: LineUpdate, _: ExpertUser, connection: DbConnection) -> LineOut:
    """Changes code, name or active flag of a line (expert only)."""
    return registry_service.update_line(connection, line_id, body)


@router.post("/stations", response_model=StationOut, status_code=status.HTTP_201_CREATED)
def create_station(body: StationIn, _: ExpertUser, connection: DbConnection) -> StationOut:
    """Creates a station; it cannot be changed afterwards, only deactivated (expert only)."""
    return registry_service.create_station(connection, body)


@router.put("/stations/{station_id}", response_model=StationOut)
def update_station(station_id: int, body: StationUpdate, _: ExpertUser, connection: DbConnection) -> StationOut:
    """Activates or deactivates a station (expert only)."""
    return registry_service.update_station(connection, station_id, body)


@router.post("/components", response_model=ComponentOut, status_code=status.HTTP_201_CREATED)
def create_component(body: ComponentIn, _: ExpertUser, connection: DbConnection) -> ComponentOut:
    """Creates a component of a station (expert only)."""
    return registry_service.create_component(connection, body)


@router.put("/components/{component_id}", response_model=ComponentOut)
def update_component(component_id: int, body: ComponentUpdate, _: ExpertUser, connection: DbConnection) -> ComponentOut:
    """Changes name, type, maker/model or active flag of a component (expert only)."""
    return registry_service.update_component(connection, component_id, body)


@router.post("/models", response_model=ModelOut, status_code=status.HTTP_201_CREATED)
def create_model(body: ModelIn, _: ExpertUser, connection: DbConnection) -> ModelOut:
    """Creates a product model (expert only)."""
    return registry_service.create_model(connection, body)


@router.put("/models/{model_id}", response_model=ModelOut)
def update_model(model_id: int, body: ModelUpdate, _: ExpertUser, connection: DbConnection) -> ModelOut:
    """Changes name or active flag of a model (expert only)."""
    return registry_service.update_model(connection, model_id, body)


@router.post("/variants", response_model=VariantOut, status_code=status.HTTP_201_CREATED)
def create_variant(body: VariantIn, _: ExpertUser, connection: DbConnection) -> VariantOut:
    """Creates a variant of a model and the lines it is processed on (expert only)."""
    return registry_service.create_variant(connection, body)


@router.put("/variants/{variant_id}", response_model=VariantOut)
def update_variant(variant_id: int, body: VariantUpdate, _: ExpertUser, connection: DbConnection) -> VariantOut:
    """Changes model, lines or active flag of a variant (expert only)."""
    return registry_service.update_variant(connection, variant_id, body)
