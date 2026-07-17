"""Application service tests with in-memory ports."""

from datetime import UTC, datetime
from types import TracebackType
from uuid import UUID, uuid4

import pytest

from voiceshop_control_plane.application.authorization import (
    PlatformActor,
    PlatformPermission,
)
from voiceshop_control_plane.application.results import CommandStatus
from voiceshop_control_plane.application.tenants.commands import (
    CommandMetadata,
    CreateTenantCommand,
    TenantTransitionCommand,
)
from voiceshop_control_plane.application.tenants.services import TenantApplicationService
from voiceshop_control_plane.domain.ports.audit import AuditRecord, AuditRepository
from voiceshop_control_plane.domain.ports.idempotency import (
    IdempotencyRecord,
    IdempotencyRepository,
)
from voiceshop_control_plane.domain.ports.repositories import TenantRepository
from voiceshop_control_plane.domain.shared.ids import IdempotencyKey, TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.entity import Tenant
from voiceshop_control_plane.domain.tenants.states import TenantState


class InMemoryTenantRepository:
    """In-memory tenant repository for application unit tests."""

    def __init__(self) -> None:
        self.tenants: dict[UUID, Tenant] = {}

    async def add(self, tenant: Tenant) -> None:
        self.tenants[tenant.tenant_id.value] = tenant
        tenant.pull_events()

    async def get(self, tenant_id: TenantId) -> Tenant | None:
        return self.tenants.get(tenant_id.value)

    async def get_by_slug(self, slug: TenantSlug) -> Tenant | None:
        return next((tenant for tenant in self.tenants.values() if tenant.slug == slug), None)

    async def save(self, tenant: Tenant) -> None:
        self.tenants[tenant.tenant_id.value] = tenant
        tenant.pull_events()


class InMemoryIdempotencyRepository:
    """In-memory idempotency repository for application unit tests."""

    def __init__(self) -> None:
        self.records: dict[tuple[str, str], IdempotencyRecord] = {}

    async def get(self, scope: str, idempotency_key: str) -> IdempotencyRecord | None:
        return self.records.get((scope, idempotency_key))

    async def add(self, record: IdempotencyRecord) -> None:
        self.records[(record.scope, record.idempotency_key)] = record


class InMemoryAuditRepository:
    """In-memory audit repository for application unit tests."""

    def __init__(self) -> None:
        self.records: list[AuditRecord] = []

    async def add(self, record: AuditRecord) -> None:
        self.records.append(record)

    async def list_for_tenant(self, tenant_id: UUID) -> tuple[AuditRecord, ...]:
        return tuple(record for record in self.records if record.tenant_id == tenant_id)


class InMemoryUnitOfWork:
    """In-memory unit of work implementing the domain ports."""

    def __init__(self) -> None:
        self.tenant_store = InMemoryTenantRepository()
        self.idempotency_store = InMemoryIdempotencyRepository()
        self.audit_store = InMemoryAuditRepository()
        self.tenants: TenantRepository = self.tenant_store
        self.idempotency: IdempotencyRepository = self.idempotency_store
        self.audit: AuditRepository = self.audit_store
        self.commit_count = 0

    async def __aenter__(self) -> InMemoryUnitOfWork:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        return None


def metadata(actor_id: UUID, key: str, version: int | None = None) -> CommandMetadata:
    """Build deterministic command metadata for a test."""

    return CommandMetadata.create(
        actor_id=actor_id,
        idempotency_key=IdempotencyKey(key),
        request_id=uuid4(),
        occurred_at=datetime.now(UTC),
        expected_version=version,
    )


def full_actor(actor_id: UUID) -> PlatformActor:
    """Build a fully privileged platform actor."""

    return PlatformActor(actor_id, frozenset(PlatformPermission))


@pytest.mark.asyncio
async def test_create_tenant_is_authorized_and_idempotent() -> None:
    """Repeated creation with the same key returns the stored result."""

    actor_id = uuid4()
    unit_of_work = InMemoryUnitOfWork()
    service = TenantApplicationService(lambda: unit_of_work)
    command = CreateTenantCommand(
        metadata=metadata(actor_id, "create-acme"),
        name="Acme Store",
        slug=TenantSlug("acme-store"),
    )

    first = await service.create_tenant(full_actor(actor_id), command)
    second = await service.create_tenant(full_actor(actor_id), command)

    assert first.status is CommandStatus.COMPLETED
    assert second == first
    assert unit_of_work.commit_count == 1


@pytest.mark.asyncio
async def test_reusing_key_with_different_payload_is_rejected() -> None:
    """A key cannot be reused for a different command payload."""

    actor_id = uuid4()
    unit_of_work = InMemoryUnitOfWork()
    service = TenantApplicationService(lambda: unit_of_work)
    first_command = CreateTenantCommand(
        metadata=metadata(actor_id, "create-acme"),
        name="Acme Store",
        slug=TenantSlug("acme-store"),
    )
    second_command = CreateTenantCommand(
        metadata=metadata(actor_id, "create-acme"),
        name="Other Store",
        slug=TenantSlug("other-store"),
    )

    await service.create_tenant(full_actor(actor_id), first_command)
    result = await service.create_tenant(full_actor(actor_id), second_command)

    assert result.status is CommandStatus.REJECTED
    assert result.error is not None
    assert result.error.code == "TENANT_IDEMPOTENCY_CONFLICT"


@pytest.mark.asyncio
async def test_unauthorized_actor_cannot_create_tenant() -> None:
    """Authorization is enforced before opening a transaction."""

    actor_id = uuid4()
    unit_of_work = InMemoryUnitOfWork()
    service = TenantApplicationService(lambda: unit_of_work)
    command = CreateTenantCommand(
        metadata=metadata(actor_id, "create-acme"),
        name="Acme Store",
        slug=TenantSlug("acme-store"),
    )
    actor = PlatformActor(actor_id, frozenset({PlatformPermission.TENANT_READ}))

    result = await service.create_tenant(actor, command)

    assert result.status is CommandStatus.REJECTED
    assert result.error is not None
    assert result.error.code == "AUTHORIZATION_DENIED"
    assert unit_of_work.commit_count == 0


@pytest.mark.asyncio
async def test_transition_service_persists_new_state() -> None:
    """An authorized lifecycle command updates the aggregate once."""

    actor_id = uuid4()
    unit_of_work = InMemoryUnitOfWork()
    service = TenantApplicationService(lambda: unit_of_work)
    create_command = CreateTenantCommand(
        metadata=metadata(actor_id, "create-acme"),
        name="Acme Store",
        slug=TenantSlug("acme-store"),
    )
    created = await service.create_tenant(full_actor(actor_id), create_command)
    tenant_id = TenantId(created.aggregate_id) if created.aggregate_id is not None else None
    assert tenant_id is not None

    transition_command = TenantTransitionCommand(
        metadata=metadata(actor_id, "validate-acme", version=0),
        tenant_id=tenant_id,
        target_state=TenantState.VALIDATING,
        reason=None,
    )
    result = await service.transition_tenant(full_actor(actor_id), transition_command)

    assert result.status is CommandStatus.COMPLETED
    assert unit_of_work.tenant_store.tenants[tenant_id.value].state is TenantState.VALIDATING
