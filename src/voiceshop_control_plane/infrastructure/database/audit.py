"""SQLAlchemy audit repository adapter."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from voiceshop_control_plane.domain.ports.audit import AuditRecord
from voiceshop_control_plane.infrastructure.database.models import AuditEventModel


class SqlAlchemyAuditRepository:
    """Persist and query immutable audit records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, record: AuditRecord) -> None:
        """Stage an audit record in the active transaction."""

        self._session.add(
            AuditEventModel(
                event_id=record.event_id,
                tenant_id=record.tenant_id,
                action=record.action,
                actor_id=record.actor_id,
                request_id=record.request_id,
                correlation_id=record.correlation_id,
                payload_hash=record.payload_hash,
                occurred_at=record.occurred_at,
            )
        )

    async def list_for_tenant(self, tenant_id: UUID) -> tuple[AuditRecord, ...]:
        """Return tenant audit records in chronological order."""

        statement = (
            select(AuditEventModel)
            .where(AuditEventModel.tenant_id == tenant_id)
            .order_by(AuditEventModel.occurred_at.asc(), AuditEventModel.event_id.asc())
        )
        models = (await self._session.scalars(statement)).all()
        return tuple(
            AuditRecord(
                event_id=model.event_id,
                tenant_id=model.tenant_id,
                action=model.action,
                actor_id=model.actor_id,
                request_id=model.request_id,
                correlation_id=model.correlation_id,
                payload_hash=model.payload_hash,
                occurred_at=model.occurred_at,
            )
            for model in models
        )
