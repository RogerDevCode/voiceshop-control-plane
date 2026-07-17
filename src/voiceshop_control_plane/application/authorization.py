"""Platform authorization policies for application commands."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from voiceshop_control_plane.application.errors import AuthorizationDenied


class PlatformPermission(StrEnum):
    """Permissions available to platform administrators."""

    TENANT_CREATE = "tenant:create"
    TENANT_ACTIVATE = "tenant:activate"
    TENANT_SUSPEND = "tenant:suspend"
    TENANT_REACTIVATE = "tenant:reactivate"
    TENANT_DECOMMISSION = "tenant:decommission"
    TENANT_READ = "tenant:read"
    AUDIT_READ = "audit:read"
    INSTALLATION_KEY_ISSUE = "installation:key:issue"
    INSTALLATION_READ = "installation:read"


@dataclass(frozen=True, slots=True)
class PlatformActor:
    """Authenticated platform actor and assigned permissions."""

    actor_id: UUID
    permissions: frozenset[PlatformPermission]


class PlatformAuthorizer:
    """Authorize platform actors without coupling the domain to identity systems."""

    @staticmethod
    def require(actor: PlatformActor, permission: PlatformPermission) -> None:
        """Raise a safe error when the actor lacks a permission."""

        if permission not in actor.permissions:
            raise AuthorizationDenied(permission.value)

    @staticmethod
    def require_any(actor: PlatformActor, permissions: tuple[PlatformPermission, ...]) -> None:
        """Authorize an actor when any one of several permissions is sufficient."""

        if not any(permission in actor.permissions for permission in permissions):
            raise AuthorizationDenied(permissions[0].value)
