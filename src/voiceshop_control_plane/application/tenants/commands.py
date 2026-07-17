"""Typed commands accepted by tenant application handlers."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from voiceshop_control_plane.domain.shared.ids import IdempotencyKey, TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.states import TenantState


@dataclass(frozen=True, slots=True)
class CommandMetadata:
    """Common metadata required by every write command."""

    command_id: UUID
    actor_id: UUID
    idempotency_key: IdempotencyKey
    request_id: UUID
    correlation_id: UUID
    causation_id: UUID | None
    expected_version: int | None
    occurred_at: datetime

    @classmethod
    def create(
        cls,
        *,
        actor_id: UUID,
        idempotency_key: IdempotencyKey,
        request_id: UUID,
        occurred_at: datetime,
        correlation_id: UUID | None = None,
        causation_id: UUID | None = None,
        expected_version: int | None = None,
    ) -> CommandMetadata:
        """Create command metadata with generated command and correlation IDs."""

        return cls(
            command_id=uuid4(),
            actor_id=actor_id,
            idempotency_key=idempotency_key,
            request_id=request_id,
            correlation_id=correlation_id or request_id,
            causation_id=causation_id,
            expected_version=expected_version,
            occurred_at=occurred_at,
        )


@dataclass(frozen=True, slots=True)
class CreateTenantCommand:
    """Request creation of a tenant aggregate."""

    metadata: CommandMetadata
    name: str
    slug: TenantSlug


@dataclass(frozen=True, slots=True)
class TenantTransitionCommand:
    """Request a lifecycle transition for an existing tenant."""

    metadata: CommandMetadata
    tenant_id: TenantId
    target_state: TenantState
    reason: str | None
