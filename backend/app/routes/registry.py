"""Registry endpoints. Reading is open to every authenticated user (the chat needs lines,
components and models); writing is expert-only. There is no DELETE: elements are
deactivated, never deleted."""

from fastapi import APIRouter, Response, UploadFile, status

from app.dependencies import CurrentUser, DbConnection, ExpertUser
from app.routes.downloads import CSV_RESPONSES, csv_download
from app.schemas.imports import CsvImportReport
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
from app.services import registry_import_service, registry_service

router = APIRouter(prefix="/registry", tags=["registry"])


@router.get("", response_model=RegistryOut)
def get_registry(_: CurrentUser, connection: DbConnection) -> RegistryOut:
    """The whole registry, inactive elements included (the client filters them)."""
    return registry_service.get_registry(connection)


@router.get("/export", response_class=Response, responses=CSV_RESPONSES)
def export_registry(_: ExpertUser, connection: DbConnection) -> Response:
    """Downloads the registry as CSV, also usable as template (expert only)."""
    return csv_download(registry_import_service.export_registry_csv(connection), "dedalo_anagrafica.csv")


@router.post("/import", response_model=CsvImportReport)
def import_registry(_: ExpertUser, connection: DbConnection, file: UploadFile, dry_run: bool = True) -> CsvImportReport:
    """Imports the registry from a CSV file (expert only).

    With dry_run=true (the default) nothing is written and the report shows what would change,
    changes to existing elements included (warnings). With dry_run=false the file is written
    only if it has no errors (otherwise 400).
    """
    # One byte more than the limit is enough to know the file is too large without reading all of it.
    data = file.file.read(registry_import_service.MAX_FILE_BYTES + 1)
    return registry_import_service.import_registry_csv(connection, data, dry_run=dry_run)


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
