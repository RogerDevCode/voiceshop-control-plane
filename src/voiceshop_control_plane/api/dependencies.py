"""FastAPI dependencies for service and platform actor resolution."""

from typing import cast
from uuid import UUID

from fastapi import Header, HTTPException, Request

from voiceshop_control_plane.application.authorization import PlatformActor, PlatformPermission
from voiceshop_control_plane.application.installations.services import (
    InstallationApplicationService,
)
from voiceshop_control_plane.application.tenants.services import TenantApplicationService


def get_service(request: Request) -> TenantApplicationService:
    """Resolve the application service stored by the app factory."""

    return cast(TenantApplicationService, request.app.state.tenant_service)


def get_installation_service(request: Request) -> InstallationApplicationService:
    """Resolve the installation service stored by the app factory."""

    return cast(InstallationApplicationService, request.app.state.installation_service)


async def get_platform_actor(
    x_platform_actor_id: str = Header(..., alias="X-Platform-Actor-ID"),
    x_platform_permissions: str = Header("", alias="X-Platform-Permissions"),
) -> PlatformActor:
    """Resolve the initial platform-admin header authentication adapter."""

    try:
        actor_id = UUID(x_platform_actor_id)
    except ValueError as error:
        raise HTTPException(status_code=401, detail="Invalid platform actor identity") from error

    permissions: set[PlatformPermission] = set()
    for raw_permission in x_platform_permissions.split(","):
        permission = raw_permission.strip()
        if not permission:
            continue
        try:
            permissions.add(PlatformPermission(permission))
        except ValueError as error:
            raise HTTPException(status_code=403, detail="Invalid platform permission") from error

    return PlatformActor(actor_id=actor_id, permissions=frozenset(permissions))
