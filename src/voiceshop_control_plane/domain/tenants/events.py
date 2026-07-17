"""Domain events emitted by tenant lifecycle changes."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from voiceshop_control_plane.domain.shared.ids import TenantId
from voiceshop_control_plane.domain.tenants.states import TenantState


class TenantEventType(StrEnum):
    """Supported lifecycle event types."""

    TENANT_CREATED = "TenantCreated"
    TENANT_STATE_CHANGED = "TenantStateChanged"


@dataclass(frozen=True, slots=True)
class TenantEvent:
    """Immutable event carrying the evidence of a tenant mutation."""

    event_id: UUID
    event_type: TenantEventType
    tenant_id: TenantId
    aggregate_version: int
    occurred_at: datetime
    previous_state: TenantState | None
    new_state: TenantState
    actor_id: UUID
    reason: str | None

    @classmethod
    def created(
        cls,
        tenant_id: TenantId,
        occurred_at: datetime,
        actor_id: UUID,
    ) -> TenantEvent:
        """Build the creation event for a new tenant aggregate."""

        return cls(
            event_id=uuid4(),
            event_type=TenantEventType.TENANT_CREATED,
            tenant_id=tenant_id,
            aggregate_version=0,
            occurred_at=occurred_at,
            previous_state=None,
            new_state=TenantState.REQUESTED,
            actor_id=actor_id,
            reason=None,
        )
