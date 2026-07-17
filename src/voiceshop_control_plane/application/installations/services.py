"""Use cases for activation credentials and runtime registration."""

from collections.abc import Callable
from datetime import datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

from voiceshop_control_plane.application.authorization import (
    PlatformActor,
    PlatformAuthorizer,
    PlatformPermission,
)
from voiceshop_control_plane.application.errors import (
    ActivationKeyInvalidError,
    ApplicationError,
    InstallationAlreadyRegisteredError,
    TenantNotFound,
)
from voiceshop_control_plane.application.tenants.commands import CommandMetadata
from voiceshop_control_plane.domain.installations.entity import TenantInstallation
from voiceshop_control_plane.domain.installations.states import ActivationKeyStatus
from voiceshop_control_plane.domain.ports.audit import AuditRecord
from voiceshop_control_plane.domain.ports.idempotency import IdempotencyRecord
from voiceshop_control_plane.domain.ports.installations import (
    ActivationKeyRecord,
    InstallationUnitOfWork,
)
from voiceshop_control_plane.domain.shared.ids import TenantId

UnitOfWorkFactory = Callable[[], InstallationUnitOfWork]
DEFAULT_KEY_TTL = timedelta(hours=24)


class ActivationKeyResult:
    """Result of issuing a key; plaintext is present only on first issuance."""

    def __init__(
        self,
        key_id: UUID,
        tenant_id: UUID,
        expires_at: datetime,
        key: str | None,
    ) -> None:
        self.key_id = key_id
        self.tenant_id = tenant_id
        self.expires_at = expires_at
        self.key = key


class InstallationApplicationService:
    """Coordinate activation and registration without Docker access."""

    def __init__(
        self,
        unit_of_work_factory: UnitOfWorkFactory,
        authorizer: type[PlatformAuthorizer] = PlatformAuthorizer,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._authorizer = authorizer

    async def issue_key(
        self,
        actor: PlatformActor,
        tenant_id: UUID,
        metadata: CommandMetadata,
        expires_at: datetime | None,
    ) -> ActivationKeyResult:
        """Issue one hashed, single-use activation key."""

        self._authorizer.require(actor, PlatformPermission.INSTALLATION_KEY_ISSUE)
        expiration = expires_at or metadata.occurred_at + DEFAULT_KEY_TTL
        scope = f"tenant:{tenant_id}:activation-key"
        payload_hash = self._hash(str(tenant_id), expiration.isoformat())
        async with self._unit_of_work_factory() as uow:
            prior = await uow.idempotency.get(scope, metadata.idempotency_key.value)
            if prior is not None:
                if prior.payload_hash != payload_hash:
                    raise ApplicationError(
                        "TENANT_IDEMPOTENCY_CONFLICT",
                        "Idempotency key was already used with a different payload.",
                    )
                response = prior.response
                return ActivationKeyResult(
                    UUID(response["key_id"]),
                    tenant_id,
                    datetime.fromisoformat(response["expires_at"]),
                    None,
                )
            if await uow.tenants.get(TenantId(tenant_id)) is None:
                raise TenantNotFound()
            plaintext = token_urlsafe(32)
            key_id = uuid4()
            await uow.activation_keys.add(
                ActivationKeyRecord(
                    key_id=key_id,
                    tenant_id=tenant_id,
                    key_hash=self._hash(plaintext),
                    issued_by=actor.actor_id,
                    issued_at=metadata.occurred_at,
                    expires_at=expiration,
                    status=ActivationKeyStatus.ISSUED,
                    redeemed_at=None,
                    revoked_at=None,
                )
            )
            result = ActivationKeyResult(key_id, tenant_id, expiration, plaintext)
            await self._record(uow, metadata, scope, payload_hash, key_id, expiration, tenant_id)
            await uow.commit()
            return result

    async def register(
        self,
        activation_key: str,
        metadata: CommandMetadata,
        compose_project: str,
        api_base_url: str | None,
        webhook_base_url: str | None,
        runtime_version: str | None,
    ) -> TenantInstallation:
        """Redeem a key and register one installation atomically."""

        now = metadata.occurred_at
        scope = "installation:register"
        payload_hash = self._hash(
            activation_key,
            compose_project,
            api_base_url or "",
            webhook_base_url or "",
        )
        async with self._unit_of_work_factory() as uow:
            prior = await uow.idempotency.get(scope, metadata.idempotency_key.value)
            if prior is not None:
                if prior.payload_hash != payload_hash:
                    raise ApplicationError(
                        "TENANT_IDEMPOTENCY_CONFLICT",
                        "Idempotency key was already used with a different payload.",
                    )
                installation = await uow.installations.get_for_tenant(
                    UUID(prior.response["tenant_id"])
                )
                if installation is None:
                    raise ApplicationError("INSTALLATION_NOT_FOUND", "Installation was not found.")
                return installation
            record = await uow.activation_keys.get_for_update(self._hash(activation_key))
            if (
                record is None
                or record.status is not ActivationKeyStatus.ISSUED
                or record.expires_at <= now
            ):
                raise ActivationKeyInvalidError()
            if await uow.installations.get_for_tenant(record.tenant_id) is not None:
                raise InstallationAlreadyRegisteredError()
            installation = TenantInstallation.register(
                tenant_id=record.tenant_id,
                compose_project=compose_project,
                api_base_url=api_base_url,
                webhook_base_url=webhook_base_url,
                runtime_version=runtime_version,
                registered_at=now,
            )
            await uow.activation_keys.redeem(record.key_id, now)
            await uow.installations.add(installation)
            await self._record(
                uow,
                metadata,
                scope,
                payload_hash,
                installation.installation_id,
                now,
                record.tenant_id,
            )
            await uow.commit()
            return installation

    async def get_installation(self, actor: PlatformActor, tenant_id: UUID) -> TenantInstallation:
        """Return installation metadata to an authorized platform actor."""

        self._authorizer.require(actor, PlatformPermission.INSTALLATION_READ)
        async with self._unit_of_work_factory() as uow:
            installation = await uow.installations.get_for_tenant(tenant_id)
            if installation is None:
                raise ApplicationError("INSTALLATION_NOT_FOUND", "Installation was not found.")
            return installation

    @staticmethod
    async def _record(
        uow: InstallationUnitOfWork,
        metadata: CommandMetadata,
        scope: str,
        payload_hash: str,
        aggregate_id: UUID,
        expires_at: datetime,
        tenant_id: UUID,
    ) -> None:
        await uow.idempotency.add(
            IdempotencyRecord(
                record_id=uuid4(),
                scope=scope,
                idempotency_key=metadata.idempotency_key.value,
                command_id=metadata.command_id,
                request_id=metadata.request_id,
                payload_hash=payload_hash,
                status="COMPLETED",
                response={
                    "key_id": str(aggregate_id),
                    "tenant_id": str(tenant_id),
                    "expires_at": expires_at.isoformat(),
                },
                created_at=metadata.occurred_at,
                updated_at=metadata.occurred_at,
            )
        )
        await uow.audit.add(
            AuditRecord(
                event_id=uuid4(),
                tenant_id=tenant_id,
                action=(
                    "ActivationKeyIssued"
                    if scope.startswith("tenant:")
                    else "InstallationRegistered"
                ),
                actor_id=metadata.actor_id,
                request_id=metadata.request_id,
                correlation_id=metadata.correlation_id,
                payload_hash=payload_hash,
                occurred_at=metadata.occurred_at,
            )
        )

    @staticmethod
    def _hash(*parts: str) -> str:
        return sha256("\x00".join(parts).encode()).hexdigest()
