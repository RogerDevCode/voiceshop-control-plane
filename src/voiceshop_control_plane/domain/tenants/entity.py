"""Tenant aggregate and lifecycle invariants."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from voiceshop_control_plane.domain.shared.ids import TenantId, TenantSlug
from voiceshop_control_plane.domain.tenants.errors import (
    InvalidTenantName,
    InvalidTenantTransition,
    InvalidTenantVersion,
)
from voiceshop_control_plane.domain.tenants.events import TenantEvent, TenantEventType
from voiceshop_control_plane.domain.tenants.states import ALLOWED_TRANSITIONS, TenantState


def _new_events() -> list[TenantEvent]:
    """Create a typed pending-event collection for a new aggregate."""

    return []


@dataclass(slots=True)
class Tenant:
    """Aggregate root for a tenant installation in the control plane."""

    tenant_id: TenantId
    name: str
    slug: TenantSlug
    state: TenantState
    version: int
    created_at: datetime
    updated_at: datetime
    _pending_events: list[TenantEvent] = field(default_factory=_new_events, repr=False)

    @classmethod
    def request(
        cls,
        *,
        name: str,
        slug: TenantSlug,
        actor_id: UUID,
        tenant_id: TenantId | None = None,
        occurred_at: datetime | None = None,
    ) -> Tenant:
        """Create a tenant aggregate in the REQUESTED state."""

        normalized_name = name.strip()
        if not 1 <= len(normalized_name) <= 120:
            raise InvalidTenantName()

        timestamp = occurred_at or datetime.now(UTC)
        aggregate = cls(
            tenant_id=tenant_id or TenantId.new(),
            name=normalized_name,
            slug=slug,
            state=TenantState.REQUESTED,
            version=0,
            created_at=timestamp,
            updated_at=timestamp,
        )
        aggregate._pending_events.append(
            TenantEvent.created(aggregate.tenant_id, timestamp, actor_id)
        )
        return aggregate

    def transition(
        self,
        target: TenantState,
        *,
        actor_id: UUID,
        occurred_at: datetime | None = None,
        reason: str | None = None,
        expected_version: int | None = None,
    ) -> TenantEvent:
        """Apply one validated lifecycle transition and emit its event."""

        if expected_version is not None and expected_version != self.version:
            raise InvalidTenantVersion(expected_version, self.version)
        if target not in ALLOWED_TRANSITIONS[self.state]:
            raise InvalidTenantTransition(self.state.value, target.value)

        timestamp = occurred_at or datetime.now(UTC)
        previous_state = self.state
        self.state = target
        self.version += 1
        self.updated_at = timestamp
        event = TenantEvent(
            event_id=uuid4(),
            event_type=TenantEventType.TENANT_STATE_CHANGED,
            tenant_id=self.tenant_id,
            aggregate_version=self.version,
            occurred_at=timestamp,
            previous_state=previous_state,
            new_state=target,
            actor_id=actor_id,
            reason=reason,
        )
        self._pending_events.append(event)
        return event

    def pull_events(self) -> tuple[TenantEvent, ...]:
        """Return and clear events produced since the last pull."""

        events = tuple(self._pending_events)
        self._pending_events.clear()
        return events

    def peek_events(self) -> tuple[TenantEvent, ...]:
        """Return pending events without clearing them."""

        return tuple(self._pending_events)
