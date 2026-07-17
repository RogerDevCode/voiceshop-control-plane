"""Operational guarantee tests against PostgreSQL."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from os import environ
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from voiceshop_control_plane.application.authorization import PlatformActor, PlatformPermission
from voiceshop_control_plane.application.results import CommandStatus
from voiceshop_control_plane.application.tenants.commands import (
    CommandMetadata,
    CreateTenantCommand,
    TenantTransitionCommand,
)
from voiceshop_control_plane.application.tenants.services import TenantApplicationService
from voiceshop_control_plane.domain.shared.ids import IdempotencyKey, TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.states import TenantState
from voiceshop_control_plane.infrastructure.database.errors import PersistenceConcurrencyError
from voiceshop_control_plane.infrastructure.database.models import (
    AuditEventModel,
    IdempotencyRecordModel,
    OutboxEventModel,
    TenantModel,
    TenantStateTransitionModel,
)
from voiceshop_control_plane.infrastructure.database.repositories import SqlAlchemyTenantRepository
from voiceshop_control_plane.infrastructure.database.session import (
    create_engine,
    create_session_factory,
)
from voiceshop_control_plane.infrastructure.database.uow import SqlAlchemyUnitOfWork

DATABASE_URL = environ.get("VSHOP_TEST_DATABASE_URL")
pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def session_factory() -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
    """Create a session factory for the configured integration database."""

    if DATABASE_URL is None:
        pytest.skip("VSHOP_TEST_DATABASE_URL is not configured")

    engine = create_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    yield factory
    await engine.dispose()


def full_platform_actor() -> PlatformActor:
    """Build the initial platform actor with every lifecycle permission."""

    return PlatformActor(uuid4(), frozenset(PlatformPermission))


def create_command(*, key: str, slug: str, actor_id: UUID) -> CreateTenantCommand:
    """Build a deterministic create command for an integration scenario."""

    return CreateTenantCommand(
        metadata=CommandMetadata.create(
            actor_id=actor_id,
            idempotency_key=IdempotencyKey(key),
            request_id=uuid4(),
            occurred_at=datetime.now(UTC),
        ),
        name="Operational Test Store",
        slug=TenantSlug(slug),
    )


def transition_command(
    *,
    tenant_id: TenantId,
    key: str,
    target_state: TenantState,
    actor_id: UUID,
    expected_version: int | None = None,
) -> TenantTransitionCommand:
    """Build a lifecycle command for an integration scenario."""

    return TenantTransitionCommand(
        metadata=CommandMetadata.create(
            actor_id=actor_id,
            idempotency_key=IdempotencyKey(key),
            request_id=uuid4(),
            occurred_at=datetime.now(UTC),
            expected_version=expected_version,
        ),
        tenant_id=tenant_id,
        target_state=target_state,
        reason=None,
    )


async def create_tenant(
    service: TenantApplicationService,
    actor: PlatformActor,
    *,
    key: str,
) -> UUID:
    """Create one tenant and return its aggregate ID."""

    result = await service.create_tenant(
        actor,
        create_command(key=key, slug=f"ops-{uuid4().hex[:12]}", actor_id=actor.actor_id),
    )
    assert result.status is CommandStatus.COMPLETED
    assert result.aggregate_id is not None
    return result.aggregate_id


@pytest.mark.asyncio
async def test_idempotency_conflict_does_not_create_a_second_tenant(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Reusing a key with a different payload is rejected durably."""

    actor = full_platform_actor()
    service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(session_factory))
    key = f"same-key-{uuid4().hex}"
    first_command = create_command(
        key=key,
        slug=f"first-{uuid4().hex[:12]}",
        actor_id=actor.actor_id,
    )
    second_command = create_command(
        key=key,
        slug=f"second-{uuid4().hex[:12]}",
        actor_id=actor.actor_id,
    )

    first = await service.create_tenant(actor, first_command)
    second = await service.create_tenant(actor, second_command)

    assert first.status is CommandStatus.COMPLETED
    assert second.status is CommandStatus.REJECTED
    assert second.error is not None
    assert second.error.code == "TENANT_IDEMPOTENCY_CONFLICT"

    async with session_factory() as session:
        first_tenant = await session.scalar(
            select(TenantModel).where(TenantModel.slug == first_command.slug.value)
        )
        second_tenant = await session.scalar(
            select(TenantModel).where(TenantModel.slug == second_command.slug.value)
        )
        record = await session.scalar(
            select(IdempotencyRecordModel).where(
                IdempotencyRecordModel.idempotency_key == key,
            )
        )
    assert first_tenant is not None
    assert second_tenant is None
    assert record is not None
    assert record.command_id == first.command_id


@pytest.mark.asyncio
async def test_invalid_transition_is_audited_without_mutating_tenant(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """A rejected lifecycle command preserves state while retaining evidence."""

    actor = full_platform_actor()
    service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(session_factory))
    tenant_id = await create_tenant(service, actor, key=f"invalid-{uuid4().hex}")

    result = await service.transition_tenant(
        actor,
        transition_command(
            tenant_id=TenantId(tenant_id),
            key=f"invalid-transition-{uuid4().hex}",
            target_state=TenantState.SUSPENDING,
            actor_id=actor.actor_id,
            expected_version=0,
        ),
    )

    assert result.status is CommandStatus.REJECTED
    assert result.error is not None
    assert result.error.code == "TENANT_INVALID_STATE_TRANSITION"
    async with session_factory() as session:
        tenant = await session.get(TenantModel, tenant_id)
        transition_count = await session.scalar(
            select(func.count())
            .select_from(TenantStateTransitionModel)
            .where(
                TenantStateTransitionModel.tenant_id == tenant_id,
            )
        )
        audit_count = await session.scalar(
            select(func.count())
            .select_from(AuditEventModel)
            .where(
                AuditEventModel.tenant_id == tenant_id,
            )
        )
        assert tenant is not None
    assert tenant.state == TenantState.REQUESTED.value
    assert tenant.version == 0
    assert transition_count == 1
    assert audit_count == 2


@pytest.mark.asyncio
async def test_transition_audit_and_outbox_are_committed_atomically(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """A successful command has matching lifecycle, audit and outbox evidence."""

    actor = full_platform_actor()
    service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(session_factory))
    tenant_id = await create_tenant(service, actor, key=f"atomic-{uuid4().hex}")
    result = await service.transition_tenant(
        actor,
        transition_command(
            tenant_id=TenantId(tenant_id),
            key=f"activate-{uuid4().hex}",
            target_state=TenantState.VALIDATING,
            actor_id=actor.actor_id,
            expected_version=0,
        ),
    )

    assert result.status is CommandStatus.COMPLETED
    assert len(result.event_ids) == 1
    event_id = result.event_ids[0]
    async with session_factory() as session:
        transition = await session.get(TenantStateTransitionModel, event_id)
        outbox = await session.get(OutboxEventModel, event_id)
        tenant_audit_count = await session.scalar(
            select(func.count())
            .select_from(AuditEventModel)
            .where(
                AuditEventModel.tenant_id == tenant_id,
            )
        )
    assert transition is not None
    assert outbox is not None
    assert transition.aggregate_version == 1
    assert outbox.aggregate_id == tenant_id
    assert outbox.published_at is None
    assert tenant_audit_count == 2


@pytest.mark.asyncio
async def test_optimistic_concurrency_rejects_stale_aggregate(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Two writers loaded at one version cannot both persist a transition."""

    actor = full_platform_actor()
    service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(session_factory))
    tenant_id = await create_tenant(service, actor, key=f"concurrency-{uuid4().hex}")

    async with session_factory() as first_session, session_factory() as second_session:
        first = await SqlAlchemyTenantRepository(first_session).get(TenantId(tenant_id))
        second = await SqlAlchemyTenantRepository(second_session).get(TenantId(tenant_id))
        assert first is not None
        assert second is not None
        first.transition(TenantState.VALIDATING, actor_id=actor.actor_id, expected_version=0)
        second.transition(TenantState.VALIDATING, actor_id=actor.actor_id, expected_version=0)
        await SqlAlchemyTenantRepository(first_session).save(first)
        await first_session.commit()
        with pytest.raises(PersistenceConcurrencyError):
            await SqlAlchemyTenantRepository(second_session).save(second)
        await second_session.rollback()

    async with session_factory() as session:
        tenant = await session.get(TenantModel, tenant_id)
    assert tenant is not None
    assert tenant.state == TenantState.VALIDATING.value
    assert tenant.version == 1


@pytest.mark.asyncio
async def test_audit_query_is_scoped_to_one_tenant(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Tenant-scoped audit reads never include another tenant's records."""

    first_actor = full_platform_actor()
    second_actor = full_platform_actor()
    service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(session_factory))
    first_id = await create_tenant(service, first_actor, key=f"scope-a-{uuid4().hex}")
    second_id = await create_tenant(service, second_actor, key=f"scope-b-{uuid4().hex}")

    first_audit = await service.list_audit(first_actor, TenantId(first_id))
    second_audit = await service.list_audit(second_actor, TenantId(second_id))

    assert first_audit
    assert second_audit
    assert {record.tenant_id for record in first_audit} == {first_id}
    assert {record.tenant_id for record in second_audit} == {second_id}
