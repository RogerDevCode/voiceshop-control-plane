"""Audit persistence port."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """Immutable evidence of an application action."""

    event_id: UUID
    tenant_id: UUID | None
    action: str
    actor_id: UUID
    request_id: UUID
    correlation_id: UUID
    payload_hash: str | None
    occurred_at: datetime


class AuditRepository(Protocol):
    """Persistence port for audit records."""

    async def add(self, record: AuditRecord) -> None:
        """Stage an audit record."""

    async def list_for_tenant(self, tenant_id: UUID) -> tuple[AuditRecord, ...]:
        """List tenant audit records in chronological order."""

        ...
