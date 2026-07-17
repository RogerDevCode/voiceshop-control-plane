"""SQLAlchemy repository adapters."""

from collections.abc import Sequence
from typing import cast

from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from voiceshop_control_plane.domain.shared.ids import TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.entity import Tenant
from voiceshop_control_plane.domain.tenants.events import TenantEvent
from voiceshop_control_plane.domain.tenants.states import TenantState
from voiceshop_control_plane.infrastructure.database.errors import PersistenceConcurrencyError
from voiceshop_control_plane.infrastructure.database.models import (
    OutboxEventModel,
    TenantModel,
    TenantStateTransitionModel,
)


class SqlAlchemyTenantRepository:
    """Persist and restore Tenant aggregates in one SQLAlchemy session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, tenant: Tenant) -> None:
        """Persist a new aggregate and all events produced during creation."""

        self._session.add(self._tenant_model(tenant))
        await self._append_events(tenant.pull_events())

    async def get(self, tenant_id: TenantId) -> Tenant | None:
        """Load an aggregate without exposing ORM objects to the domain."""

        model = await self._session.get(TenantModel, tenant_id.value)
        return None if model is None else self._to_domain(model)

    async def get_by_slug(self, slug: TenantSlug) -> Tenant | None:
        """Load a tenant aggregate by its unique slug."""

        statement = select(TenantModel).where(TenantModel.slug == slug.value)
        model = await self._session.scalar(statement)
        return None if model is None else self._to_domain(model)

    async def save(self, tenant: Tenant) -> None:
        """Persist an aggregate using its previous version as a concurrency guard."""

        events = tenant.pull_events()
        previous_version = tenant.version - len(events)
        statement = (
            update(TenantModel)
            .where(
                TenantModel.tenant_id == tenant.tenant_id.value,
                TenantModel.version == previous_version,
            )
            .values(
                name=tenant.name,
                slug=tenant.slug.value,
                state=tenant.state.value,
                version=tenant.version,
                updated_at=tenant.updated_at,
            )
        )
        result = cast(CursorResult[tuple[object, ...]], await self._session.execute(statement))
        if result.rowcount != 1:
            raise PersistenceConcurrencyError(
                f"Tenant {tenant.tenant_id} changed before version {previous_version} was saved."
            )
        await self._append_events(events)

    async def _append_events(self, events: Sequence[TenantEvent]) -> None:
        for event in events:
            self._session.add(
                TenantStateTransitionModel(
                    event_id=event.event_id,
                    tenant_id=event.tenant_id.value,
                    event_type=event.event_type.value,
                    aggregate_version=event.aggregate_version,
                    previous_state=(
                        event.previous_state.value if event.previous_state is not None else None
                    ),
                    new_state=event.new_state.value,
                    actor_id=event.actor_id,
                    reason=event.reason,
                    occurred_at=event.occurred_at,
                )
            )
            self._session.add(
                OutboxEventModel(
                    event_id=event.event_id,
                    aggregate_type="Tenant",
                    aggregate_id=event.tenant_id.value,
                    aggregate_version=event.aggregate_version,
                    event_type=event.event_type.value,
                    payload={
                        "tenant_id": str(event.tenant_id),
                        "new_state": event.new_state.value,
                    },
                    occurred_at=event.occurred_at,
                )
            )

    @staticmethod
    def _tenant_model(tenant: Tenant) -> TenantModel:
        return TenantModel(
            tenant_id=tenant.tenant_id.value,
            name=tenant.name,
            slug=tenant.slug.value,
            state=tenant.state.value,
            version=tenant.version,
            created_at=tenant.created_at,
            updated_at=tenant.updated_at,
        )

    @staticmethod
    def _to_domain(model: TenantModel) -> Tenant:
        return Tenant(
            tenant_id=TenantId(model.tenant_id),
            name=model.name,
            slug=TenantSlug(model.slug),
            state=TenantState(model.state),
            version=model.version,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
