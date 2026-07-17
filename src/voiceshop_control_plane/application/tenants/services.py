"""Tenant application services and command handlers."""

from collections.abc import Callable
from hashlib import sha256
from uuid import UUID, uuid4

from voiceshop_control_plane.application.authorization import (
    PlatformActor,
    PlatformAuthorizer,
    PlatformPermission,
)
from voiceshop_control_plane.application.errors import (
    ApplicationError,
    IdempotencyConflict,
    TenantAlreadyExists,
    TenantNotFound,
)
from voiceshop_control_plane.application.results import TenantCommandResult
from voiceshop_control_plane.application.tenants.commands import (
    CommandMetadata,
    CreateTenantCommand,
    TenantTransitionCommand,
)
from voiceshop_control_plane.domain.ports.audit import AuditRecord
from voiceshop_control_plane.domain.ports.idempotency import IdempotencyRecord
from voiceshop_control_plane.domain.ports.unit_of_work import UnitOfWork
from voiceshop_control_plane.domain.shared.ids import TenantId
from voiceshop_control_plane.domain.tenants.entity import Tenant
from voiceshop_control_plane.domain.tenants.errors import DomainError
from voiceshop_control_plane.domain.tenants.states import TenantState

UnitOfWorkFactory = Callable[[], UnitOfWork]


class TenantApplicationService:
    """Coordinate tenant use cases without containing domain rules."""

    def __init__(
        self,
        unit_of_work_factory: UnitOfWorkFactory,
        authorizer: type[PlatformAuthorizer] = PlatformAuthorizer,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._authorizer = authorizer

    async def create_tenant(
        self,
        actor: PlatformActor,
        command: CreateTenantCommand,
    ) -> TenantCommandResult:
        """Handle tenant creation with authorization and idempotency."""

        command_id = command.metadata.command_id
        try:
            self._authorizer.require(actor, PlatformPermission.TENANT_CREATE)
        except ApplicationError as error:
            return TenantCommandResult.rejected(command_id, error)

        scope = "tenant:create"
        payload_hash = self._hash_payload(command.name, command.slug.value)
        async with self._unit_of_work_factory() as uow:
            prior = await self._prior_result(
                uow,
                scope,
                command.metadata.idempotency_key.value,
                payload_hash,
                command_id,
            )
            if prior is not None:
                return prior

            if await uow.tenants.get_by_slug(command.slug) is not None:
                result = TenantCommandResult.rejected(command_id, TenantAlreadyExists())
                return await self._finish(
                    uow, command.metadata, scope, payload_hash, result, "CreateTenant"
                )

            try:
                tenant = Tenant.request(
                    name=command.name,
                    slug=command.slug,
                    actor_id=command.metadata.actor_id,
                    occurred_at=command.metadata.occurred_at,
                )
            except DomainError as error:
                result = self._rejected_domain(command_id, error)
                return await self._finish(
                    uow, command.metadata, scope, payload_hash, result, "CreateTenant"
                )

            event_ids = tuple(event.event_id for event in tenant.peek_events())
            await uow.tenants.add(tenant)
            result = TenantCommandResult.completed(
                command_id,
                tenant.tenant_id.value,
                tenant.version,
                event_ids,
            )
            return await self._finish(
                uow, command.metadata, scope, payload_hash, result, "CreateTenant"
            )

    async def transition_tenant(
        self,
        actor: PlatformActor,
        command: TenantTransitionCommand,
    ) -> TenantCommandResult:
        """Handle one tenant lifecycle transition."""

        command_id = command.metadata.command_id
        permissions = self._permissions_for(command.target_state)
        try:
            self._authorizer.require_any(actor, permissions)
        except ApplicationError as error:
            return TenantCommandResult.rejected(command_id, error)

        scope = f"tenant:{command.tenant_id}:lifecycle"
        payload_hash = self._hash_payload(
            str(command.tenant_id),
            command.target_state.value,
            command.reason or "",
        )
        async with self._unit_of_work_factory() as uow:
            prior = await self._prior_result(
                uow,
                scope,
                command.metadata.idempotency_key.value,
                payload_hash,
                command_id,
            )
            if prior is not None:
                return prior

            tenant = await uow.tenants.get(command.tenant_id)
            if tenant is None:
                result = TenantCommandResult.rejected(command_id, TenantNotFound())
                return await self._finish(
                    uow,
                    command.metadata,
                    scope,
                    payload_hash,
                    result,
                    "TenantTransition",
                    tenant_id=command.tenant_id.value,
                )

            try:
                tenant.transition(
                    command.target_state,
                    actor_id=command.metadata.actor_id,
                    occurred_at=command.metadata.occurred_at,
                    reason=command.reason,
                    expected_version=command.metadata.expected_version,
                )
            except DomainError as error:
                result = self._rejected_domain(command_id, error)
                return await self._finish(
                    uow,
                    command.metadata,
                    scope,
                    payload_hash,
                    result,
                    "TenantTransition",
                    tenant_id=command.tenant_id.value,
                )

            event_ids = tuple(event.event_id for event in tenant.peek_events())
            await uow.tenants.save(tenant)
            result = TenantCommandResult.completed(
                command_id,
                tenant.tenant_id.value,
                tenant.version,
                event_ids,
            )
            return await self._finish(
                uow,
                command.metadata,
                scope,
                payload_hash,
                result,
                "TenantTransition",
                tenant_id=command.tenant_id.value,
            )

    async def get_tenant(self, actor: PlatformActor, tenant_id: TenantId) -> Tenant:
        """Return a tenant after enforcing platform read permission."""

        self._authorizer.require(actor, PlatformPermission.TENANT_READ)
        async with self._unit_of_work_factory() as uow:
            tenant = await uow.tenants.get(tenant_id)
            if tenant is None:
                raise TenantNotFound()
            return tenant

    async def list_audit(
        self,
        actor: PlatformActor,
        tenant_id: TenantId,
    ) -> tuple[AuditRecord, ...]:
        """Return tenant-scoped audit records after authorization."""

        self._authorizer.require(actor, PlatformPermission.AUDIT_READ)
        async with self._unit_of_work_factory() as uow:
            return await uow.audit.list_for_tenant(tenant_id.value)

    @staticmethod
    def _permissions_for(target_state: TenantState) -> tuple[PlatformPermission, ...]:
        permissions = {
            TenantState.VALIDATING: (PlatformPermission.TENANT_ACTIVATE,),
            TenantState.PROVISIONING: (PlatformPermission.TENANT_ACTIVATE,),
            TenantState.PENDING_CONFIGURATION: (PlatformPermission.TENANT_ACTIVATE,),
            TenantState.ACTIVE: (
                PlatformPermission.TENANT_ACTIVATE,
                PlatformPermission.TENANT_REACTIVATE,
            ),
            TenantState.SUSPENDING: (PlatformPermission.TENANT_SUSPEND,),
            TenantState.SUSPENDED: (PlatformPermission.TENANT_SUSPEND,),
            TenantState.REACTIVATING: (PlatformPermission.TENANT_REACTIVATE,),
            TenantState.TERMINATING: (PlatformPermission.TENANT_DECOMMISSION,),
            TenantState.TERMINATED: (PlatformPermission.TENANT_DECOMMISSION,),
        }
        return permissions.get(target_state, (PlatformPermission.TENANT_ACTIVATE,))

    @staticmethod
    async def _prior_result(
        uow: UnitOfWork,
        scope: str,
        idempotency_key: str,
        payload_hash: str,
        command_id: UUID,
    ) -> TenantCommandResult | None:
        record = await uow.idempotency.get(scope, idempotency_key)
        if record is None:
            return None
        if record.payload_hash != payload_hash:
            return TenantCommandResult.rejected(command_id, IdempotencyConflict())
        return TenantCommandResult.from_record(record)

    @staticmethod
    async def _record_result(
        uow: UnitOfWork,
        metadata: CommandMetadata,
        scope: str,
        payload_hash: str,
        result: TenantCommandResult,
    ) -> None:
        timestamp = metadata.occurred_at
        await uow.idempotency.add(
            IdempotencyRecord(
                record_id=uuid4(),
                scope=scope,
                idempotency_key=metadata.idempotency_key.value,
                command_id=metadata.command_id,
                request_id=metadata.request_id,
                payload_hash=payload_hash,
                status=result.status.value,
                response=result.to_record_response(),
                created_at=timestamp,
                updated_at=timestamp,
            )
        )

    @staticmethod
    async def _finish(
        uow: UnitOfWork,
        metadata: CommandMetadata,
        scope: str,
        payload_hash: str,
        result: TenantCommandResult,
        action: str,
        tenant_id: UUID | None = None,
    ) -> TenantCommandResult:
        """Persist idempotency and audit evidence before committing a command."""

        await TenantApplicationService._record_result(uow, metadata, scope, payload_hash, result)
        await uow.audit.add(
            AuditRecord(
                event_id=uuid4(),
                tenant_id=tenant_id if tenant_id is not None else result.aggregate_id,
                action=action,
                actor_id=metadata.actor_id,
                request_id=metadata.request_id,
                correlation_id=metadata.correlation_id,
                payload_hash=payload_hash,
                occurred_at=metadata.occurred_at,
            )
        )
        await uow.commit()
        return result

    @staticmethod
    def _hash_payload(*parts: str) -> str:
        return sha256("\x00".join(parts).encode("utf-8")).hexdigest()

    @staticmethod
    def _rejected_domain(command_id: UUID, error: DomainError) -> TenantCommandResult:
        return TenantCommandResult.rejected(
            command_id,
            ApplicationError(error.code, error.message, error.retryable),
        )
