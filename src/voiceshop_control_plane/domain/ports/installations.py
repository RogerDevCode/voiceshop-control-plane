"""Persistence ports for activation keys and installations."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from voiceshop_control_plane.domain.installations.entity import TenantInstallation
from voiceshop_control_plane.domain.installations.states import ActivationKeyStatus
from voiceshop_control_plane.domain.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class ActivationKeyRecord:
    """Stored one-time activation credential metadata."""

    key_id: UUID
    tenant_id: UUID
    key_hash: str
    issued_by: UUID
    issued_at: datetime
    expires_at: datetime
    status: ActivationKeyStatus
    redeemed_at: datetime | None
    revoked_at: datetime | None


class ActivationKeyRepository(Protocol):
    """Port for activation key persistence."""

    async def add(self, record: ActivationKeyRecord) -> None:
        """Stage a new activation key."""

    async def get_for_update(self, key_hash: str) -> ActivationKeyRecord | None:
        """Load and lock a key for atomic redemption."""

    async def redeem(self, key_id: UUID, redeemed_at: datetime) -> None:
        """Mark a locked key as redeemed."""


class InstallationRepository(Protocol):
    """Port for tenant installation persistence."""

    async def add(self, installation: TenantInstallation) -> None:
        """Stage a new installation."""

    async def get_for_tenant(self, tenant_id: UUID) -> TenantInstallation | None:
        """Load the installation owned by a tenant."""


class InstallationUnitOfWork(UnitOfWork, Protocol):
    """Unit of work extension required by installation use cases."""

    @property
    def activation_keys(self) -> ActivationKeyRepository:
        """Access activation key persistence."""

        ...

    @property
    def installations(self) -> InstallationRepository:
        """Access installation persistence."""

        ...
