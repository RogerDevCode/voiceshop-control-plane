"""Repository ports required by the application layer."""

from typing import Protocol

from voiceshop_control_plane.domain.shared.ids import TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.entity import Tenant


class TenantRepository(Protocol):
    """Persistence port for the tenant aggregate."""

    async def add(self, tenant: Tenant) -> None:
        """Persist a new tenant aggregate and its pending events."""

    async def get(self, tenant_id: TenantId) -> Tenant | None:
        """Load a tenant aggregate by identity."""

    async def get_by_slug(self, slug: TenantSlug) -> Tenant | None:
        """Load a tenant aggregate by its unique slug."""

    async def save(self, tenant: Tenant) -> None:
        """Persist an existing tenant aggregate and its pending events."""
