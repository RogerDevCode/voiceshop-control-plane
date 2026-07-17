"""PostgreSQL repository integration tests."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from os import environ
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from voiceshop_control_plane.application.authorization import PlatformActor, PlatformPermission
from voiceshop_control_plane.application.results import CommandStatus
from voiceshop_control_plane.application.tenants.commands import (
    CommandMetadata,
    CreateTenantCommand,
)
from voiceshop_control_plane.application.tenants.services import TenantApplicationService
from voiceshop_control_plane.domain.shared.ids import IdempotencyKey, TenantSlug
from voiceshop_control_plane.domain.tenants.entity import Tenant
from voiceshop_control_plane.domain.tenants.states import TenantState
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


@pytest.mark.asyncio
async def test_tenant_round_trip_and_versioned_update(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """A tenant and its lifecycle update survive PostgreSQL persistence."""

    actor_id = uuid4()
    tenant = Tenant.request(
        name="Integration Store",
        slug=TenantSlug(f"integration-{uuid4().hex[:12]}"),
        actor_id=actor_id,
        occurred_at=datetime.now(UTC),
    )

    async with session_factory() as session:
        repository = SqlAlchemyTenantRepository(session)
        await repository.add(tenant)
        await session.commit()

    async with session_factory() as session:
        repository = SqlAlchemyTenantRepository(session)
        loaded = await repository.get(tenant.tenant_id)
        assert loaded is not None
        assert loaded.state is TenantState.REQUESTED
        assert loaded.version == 0

        loaded.transition(TenantState.VALIDATING, actor_id=actor_id, expected_version=0)
        await repository.save(loaded)
        await session.commit()

    async with session_factory() as session:
        loaded = await SqlAlchemyTenantRepository(session).get(tenant.tenant_id)
        assert loaded is not None
        assert loaded.state is TenantState.VALIDATING
        assert loaded.version == 1


@pytest.mark.asyncio
async def test_application_service_reuses_postgres_idempotency_result() -> None:
    """The real unit of work returns one result for repeated command delivery."""

    if DATABASE_URL is None:
        pytest.skip("VSHOP_TEST_DATABASE_URL is not configured")

    engine = create_engine(DATABASE_URL)
    factory = create_session_factory(engine)
    actor_id = uuid4()
    command = CreateTenantCommand(
        metadata=CommandMetadata.create(
            actor_id=actor_id,
            idempotency_key=IdempotencyKey(f"integration-{uuid4().hex}"),
            request_id=uuid4(),
            occurred_at=datetime.now(UTC),
        ),
        name="Service Integration Store",
        slug=TenantSlug(f"service-{uuid4().hex[:12]}"),
    )
    actor = PlatformActor(actor_id, frozenset(PlatformPermission))
    service = TenantApplicationService(lambda: SqlAlchemyUnitOfWork(factory))

    try:
        first = await service.create_tenant(actor, command)
        second = await service.create_tenant(actor, command)
    finally:
        await engine.dispose()

    assert first.status is CommandStatus.COMPLETED
    assert second == first
