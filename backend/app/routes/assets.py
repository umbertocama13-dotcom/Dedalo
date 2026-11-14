"""Plant registry endpoints: reading is open to every authenticated user (the chat needs
stations and machines); writing is expert-only. There is no DELETE: assets and
components are deactivated, never deleted."""

from fastapi import APIRouter, status

from app.dependencies import CurrentUser, DbConnection, ExpertUser
from app.schemas.assets import (
    AssetIn,
    AssetOut,
    AssetUpdate,
    ComponentIn,
    ComponentOut,
    ComponentUpdate,
    InstallationIn,
    InstallationOut,
)
from app.services import asset_service, component_service, installation_service

router = APIRouter(tags=["plant registry"])


@router.get("/installation", response_model=InstallationOut)
def get_installation(_: CurrentUser, connection: DbConnection) -> InstallationOut:
    """Plant and line of this installation; the chat is blocked until they are set."""
    return installation_service.get_installation(connection)


@router.post("/installation", response_model=InstallationOut, status_code=status.HTTP_201_CREATED)
def set_installation(body: InstallationIn, _: ExpertUser, connection: DbConnection) -> InstallationOut:
    """Sets plant and line once (expert only; 409 if already set)."""
    return installation_service.set_installation(connection, body)


@router.get("/assets", response_model=list[AssetOut])
def list_assets(_: CurrentUser, connection: DbConnection) -> list[AssetOut]:
    """Lists the whole hierarchy, inactive assets included (the client filters them)."""
    return asset_service.list_assets(connection)


@router.post("/assets", response_model=AssetOut, status_code=status.HTTP_201_CREATED)
def create_asset(body: AssetIn, _: ExpertUser, connection: DbConnection) -> AssetOut:
    """Creates a station or a machine (expert only)."""
    return asset_service.create_asset(connection, body)


@router.put("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: int, body: AssetUpdate, _: ExpertUser, connection: DbConnection) -> AssetOut:
    """Replaces a station or a machine, or deactivates it (expert only)."""
    return asset_service.update_asset(connection, asset_id, body)


@router.get("/components", response_model=list[ComponentOut])
def list_components(_: CurrentUser, connection: DbConnection) -> list[ComponentOut]:
    """Lists every component, inactive ones included."""
    return component_service.list_components(connection)


@router.post("/components", response_model=ComponentOut, status_code=status.HTTP_201_CREATED)
def create_component(body: ComponentIn, _: ExpertUser, connection: DbConnection) -> ComponentOut:
    """Creates a component (expert only)."""
    return component_service.create_component(connection, body)


@router.put("/components/{component_id}", response_model=ComponentOut)
def update_component(
    component_id: int, body: ComponentUpdate, _: ExpertUser, connection: DbConnection
) -> ComponentOut:
    """Replaces a component, or deactivates it (expert only)."""
    return component_service.update_component(connection, component_id, body)
