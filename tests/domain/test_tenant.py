"""Tenant aggregate lifecycle tests."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from voiceshop_control_plane.domain.shared.ids import IdempotencyKey, TenantSlug
from voiceshop_control_plane.domain.tenants.entity import Tenant
from voiceshop_control_plane.domain.tenants.errors import (
    InvalidTenantTransition,
    InvalidTenantVersion,
)
from voiceshop_control_plane.domain.tenants.events import TenantEventType
from voiceshop_control_plane.domain.tenants.states import TenantState


@pytest.fixture
def actor_id() -> UUID:
    return uuid4()


@pytest.fixture
def created_tenant(actor_id: UUID) -> Tenant:
    return Tenant.request(
        name="Acme Store",
        slug=TenantSlug("acme-store"),
        actor_id=actor_id,
        occurred_at=datetime(2026, 7, 16, tzinfo=UTC),
    )


def test_tenant_starts_requested_with_creation_event(created_tenant: Tenant) -> None:
    """Creation establishes the initial state and emits evidence."""

    assert created_tenant.state is TenantState.REQUESTED
    assert created_tenant.version == 0
    events = created_tenant.pull_events()

    assert len(events) == 1
    assert events[0].event_type is TenantEventType.TENANT_CREATED
    assert events[0].new_state is TenantState.REQUESTED
    assert created_tenant.pull_events() == ()


def test_tenant_applies_valid_transition_and_increments_version(
    created_tenant: Tenant,
    actor_id: UUID,
) -> None:
    """A valid transition changes state exactly once."""

    created_tenant.pull_events()
    event = created_tenant.transition(
        TenantState.VALIDATING,
        actor_id=actor_id,
        expected_version=0,
    )

    assert created_tenant.state is TenantState.VALIDATING
    assert created_tenant.version == 1
    assert event.previous_state is TenantState.REQUESTED
    assert event.new_state is TenantState.VALIDATING


def test_tenant_rejects_invalid_transition_without_mutation(
    created_tenant: Tenant,
    actor_id: UUID,
) -> None:
    """An invalid transition leaves state and version untouched."""

    with pytest.raises(InvalidTenantTransition):
        created_tenant.transition(TenantState.ACTIVE, actor_id=actor_id)

    assert created_tenant.state is TenantState.REQUESTED
    assert created_tenant.version == 0


def test_tenant_rejects_stale_expected_version(created_tenant: Tenant, actor_id: UUID) -> None:
    """Optimistic concurrency rejects stale commands."""

    with pytest.raises(InvalidTenantVersion):
        created_tenant.transition(
            TenantState.VALIDATING,
            actor_id=actor_id,
            expected_version=7,
        )

    assert created_tenant.state is TenantState.REQUESTED
    assert created_tenant.version == 0


def test_value_objects_normalize_and_validate() -> None:
    """Scalar value objects enforce their domain constraints."""

    assert str(TenantSlug("  Acme-Store ")) == "acme-store"
    assert str(IdempotencyKey("  request-1 ")) == "request-1"

    with pytest.raises(ValueError):
        TenantSlug("not valid")
