"""HTTP-specific request and response contracts."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from voiceshop_control_plane.contracts.common import ContractModel
from voiceshop_control_plane.contracts.tenants import (
    TenantNameValue,
    TenantSlugValue,
)
from voiceshop_control_plane.domain.tenants.states import TenantState


class CreateTenantRequest(ContractModel):
    """HTTP body for tenant creation."""

    name: TenantNameValue
    slug: TenantSlugValue


class TenantTransitionRequest(ContractModel):
    """HTTP body for one lifecycle transition."""

    reason: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=0)


class CommandResultResponse(ContractModel):
    """HTTP representation of an application command result."""

    command_id: UUID
    status: str
    aggregate_id: UUID | None
    aggregate_version: int | None
    event_ids: tuple[UUID, ...]
    error: dict[str, str | bool] | None


class AuditRecordResponse(ContractModel):
    """HTTP representation of an audit record."""

    event_id: UUID
    tenant_id: UUID | None
    action: str
    actor_id: UUID
    request_id: UUID
    correlation_id: UUID
    payload_hash: str | None
    occurred_at: datetime


class HealthResponse(ContractModel):
    """Health endpoint response."""

    status: str
    database: str | None = None


class TenantStateResponse(ContractModel):
    """Small response for transition status."""

    tenant_id: UUID
    state: TenantState
    version: int = Field(ge=0)
