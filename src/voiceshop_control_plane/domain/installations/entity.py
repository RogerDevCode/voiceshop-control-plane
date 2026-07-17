"""Tenant runtime installation aggregate."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from voiceshop_control_plane.domain.installations.states import InstallationStatus


@dataclass(frozen=True, slots=True)
class TenantInstallation:
    """Non-secret metadata for one isolated tenant runtime."""

    installation_id: UUID
    tenant_id: UUID
    compose_project: str
    api_base_url: str | None
    webhook_base_url: str | None
    runtime_version: str | None
    status: InstallationStatus
    registered_at: datetime
    last_health_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def register(
        cls,
        *,
        tenant_id: UUID,
        compose_project: str,
        api_base_url: str | None,
        webhook_base_url: str | None,
        runtime_version: str | None,
        registered_at: datetime,
    ) -> TenantInstallation:
        """Create a registered installation from validated boundary data."""

        return cls(
            installation_id=uuid4(),
            tenant_id=tenant_id,
            compose_project=compose_project,
            api_base_url=api_base_url,
            webhook_base_url=webhook_base_url,
            runtime_version=runtime_version,
            status=InstallationStatus.REGISTERED,
            registered_at=registered_at,
            last_health_at=None,
            created_at=registered_at,
            updated_at=registered_at,
        )
