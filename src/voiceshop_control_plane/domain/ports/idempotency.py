"""Idempotency persistence port."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    """Durable result associated with a scoped command key."""

    record_id: UUID
    scope: str
    idempotency_key: str
    command_id: UUID
    request_id: UUID
    payload_hash: str
    status: str
    response: dict[str, str]
    created_at: datetime
    updated_at: datetime


class IdempotencyRepository(Protocol):
    """Persistence port for command idempotency records."""

    async def get(self, scope: str, idempotency_key: str) -> IdempotencyRecord | None:
        """Find a prior result by scope and key."""

    async def add(self, record: IdempotencyRecord) -> None:
        """Stage a new idempotency record."""
