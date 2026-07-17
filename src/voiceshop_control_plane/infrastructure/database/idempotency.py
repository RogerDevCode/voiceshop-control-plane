"""Durable idempotency repository."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from voiceshop_control_plane.domain.ports.idempotency import IdempotencyRecord
from voiceshop_control_plane.infrastructure.database.models import IdempotencyRecordModel


class SqlAlchemyIdempotencyRepository:
    """Read and stage idempotency records within a transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, scope: str, idempotency_key: str) -> IdempotencyRecord | None:
        """Return an existing record for a scoped key."""

        statement = select(IdempotencyRecordModel).where(
            IdempotencyRecordModel.scope == scope,
            IdempotencyRecordModel.idempotency_key == idempotency_key,
        )
        model = await self._session.scalar(statement)
        if model is None:
            return None
        return IdempotencyRecord(
            record_id=model.record_id,
            scope=model.scope,
            idempotency_key=model.idempotency_key,
            command_id=model.command_id,
            request_id=model.request_id,
            payload_hash=model.payload_hash,
            status=model.status,
            response=model.response,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    async def add(self, record: IdempotencyRecord) -> None:
        """Stage a new idempotency record for the current transaction."""

        self._session.add(
            IdempotencyRecordModel(
                record_id=record.record_id,
                scope=record.scope,
                idempotency_key=record.idempotency_key,
                command_id=record.command_id,
                request_id=record.request_id,
                payload_hash=record.payload_hash,
                status=record.status,
                response=record.response,
                created_at=record.created_at,
                updated_at=record.updated_at,
            )
        )
