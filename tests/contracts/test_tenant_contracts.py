"""Pydantic tenant contract tests."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from voiceshop_control_plane.contracts.tenants import (
    CreateTenantCommandEnvelope,
    TenantResponse,
    TenantTransitionCommandEnvelope,
)
from voiceshop_control_plane.domain.tenants.states import TenantState


def envelope_base(command_name: str) -> dict[str, object]:
    """Build valid common envelope input for contract tests."""

    request_id = uuid4()
    return {
        "command_id": uuid4(),
        "command_name": command_name,
        "command_version": 1,
        "occurred_at": datetime.now(UTC),
        "actor": {"actor_id": uuid4(), "actor_type": "PLATFORM_ADMIN"},
        "context": {
            "request_id": request_id,
            "correlation_id": request_id,
            "locale": "es-CL",
        },
        "control": {"idempotency_key": "create-1"},
    }


def test_create_tenant_contract_accepts_valid_payload() -> None:
    """A valid creation envelope is parsed into typed contracts."""

    data = envelope_base("CreateTenant")
    data["payload"] = {"name": "Acme Store", "slug": "acme-store"}

    contract = CreateTenantCommandEnvelope.model_validate(data)

    assert contract.payload.slug == "acme-store"


def test_contract_rejects_unknown_fields() -> None:
    """Contracts are closed and reject accidental payload expansion."""

    data = envelope_base("CreateTenant")
    data["payload"] = {"name": "Acme Store", "slug": "acme-store", "unknown": True}

    with pytest.raises(ValidationError):
        CreateTenantCommandEnvelope.model_validate(data)


def test_transition_contract_rejects_wrong_command_name() -> None:
    """A transition envelope cannot masquerade as tenant creation."""

    data = envelope_base("CreateTenant")
    data["payload"] = {"reason": "security review"}

    with pytest.raises(ValidationError):
        TenantTransitionCommandEnvelope.model_validate(data)


def test_tenant_response_requires_timezone_aware_timestamps() -> None:
    """Public responses cannot contain ambiguous timestamps."""

    data = {
        "tenant_id": uuid4(),
        "name": "Acme Store",
        "slug": "acme-store",
        "state": TenantState.ACTIVE,
        "version": 1,
        "created_at": datetime(2026, 7, 16),
        "updated_at": datetime.now(UTC),
    }

    with pytest.raises(ValidationError):
        TenantResponse.model_validate(data)
