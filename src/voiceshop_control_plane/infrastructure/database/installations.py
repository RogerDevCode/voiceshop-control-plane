"""SQLAlchemy adapters for activation keys and installations."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from voiceshop_control_plane.domain.installations.entity import TenantInstallation
from voiceshop_control_plane.domain.installations.states import (
    ActivationKeyStatus,
    InstallationStatus,
)
from voiceshop_control_plane.domain.ports.installations import ActivationKeyRecord
from voiceshop_control_plane.infrastructure.database.models import (
    TenantActivationKeyModel,
    TenantInstallationModel,
)


class SqlAlchemyActivationKeyRepository:
    """Persist and lock hashed activation keys."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, record: ActivationKeyRecord) -> None:
        """Stage a key."""

        self._session.add(
            TenantActivationKeyModel(
                key_id=record.key_id,
                tenant_id=record.tenant_id,
                key_hash=record.key_hash,
                issued_by=record.issued_by,
                issued_at=record.issued_at,
                expires_at=record.expires_at,
                status=record.status.value,
                redeemed_at=record.redeemed_at,
                revoked_at=record.revoked_at,
            )
        )

    async def get_for_update(self, key_hash: str) -> ActivationKeyRecord | None:
        """Load a key with a row lock for one-time redemption."""

        statement = (
            select(TenantActivationKeyModel)
            .where(TenantActivationKeyModel.key_hash == key_hash)
            .with_for_update()
        )
        model = await self._session.scalar(statement)
        if model is None:
            return None
        return ActivationKeyRecord(
            key_id=model.key_id,
            tenant_id=model.tenant_id,
            key_hash=model.key_hash,
            issued_by=model.issued_by,
            issued_at=model.issued_at,
            expires_at=model.expires_at,
            status=ActivationKeyStatus(model.status),
            redeemed_at=model.redeemed_at,
            revoked_at=model.revoked_at,
        )

    async def redeem(self, key_id: UUID, redeemed_at: datetime) -> None:
        """Mark a locked key as redeemed."""

        await self._session.execute(
            update(TenantActivationKeyModel)
            .where(TenantActivationKeyModel.key_id == key_id)
            .values(status=ActivationKeyStatus.REDEEMED.value, redeemed_at=redeemed_at)
        )


class SqlAlchemyInstallationRepository:
    """Persist and query one installation per tenant."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, installation: TenantInstallation) -> None:
        """Stage an installation."""

        self._session.add(
            TenantInstallationModel(
                installation_id=installation.installation_id,
                tenant_id=installation.tenant_id,
                compose_project=installation.compose_project,
                api_base_url=installation.api_base_url,
                webhook_base_url=installation.webhook_base_url,
                runtime_version=installation.runtime_version,
                status=installation.status.value,
                registered_at=installation.registered_at,
                last_health_at=installation.last_health_at,
                created_at=installation.created_at,
                updated_at=installation.updated_at,
            )
        )

    async def get_for_tenant(self, tenant_id: UUID) -> TenantInstallation | None:
        """Load the tenant installation."""

        model = await self._session.scalar(
            select(TenantInstallationModel).where(TenantInstallationModel.tenant_id == tenant_id)
        )
        if model is None:
            return None
        return TenantInstallation(
            installation_id=model.installation_id,
            tenant_id=model.tenant_id,
            compose_project=model.compose_project,
            api_base_url=model.api_base_url,
            webhook_base_url=model.webhook_base_url,
            runtime_version=model.runtime_version,
            status=InstallationStatus(model.status),
            registered_at=model.registered_at,
            last_health_at=model.last_health_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
