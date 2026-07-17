"""Tenant lifecycle request and response contracts."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field, field_validator

from voiceshop_control_plane.contracts.common import CommandEnvelope, ContractModel
from voiceshop_control_plane.domain.tenants.states import TenantState

TenantSlugValue = Annotated[
    str,
    Field(min_length=3, max_length=63, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
]
TenantNameValue = Annotated[str, Field(min_length=1, max_length=120)]


class CreateTenantPayload(ContractModel):
    """Payload for requesting a new tenant."""

    name: TenantNameValue
    slug: TenantSlugValue


class TenantTransitionPayload(ContractModel):
    """Payload for a lifecycle transition command."""

    reason: str | None = Field(default=None, max_length=500)


class CreateTenantCommandEnvelope(CommandEnvelope):
    """Envelope for tenant creation."""

    payload: CreateTenantPayload

    @field_validator("command_name")
    @classmethod
    def require_create_command(cls, value: str) -> str:
        """Ensure this envelope identifies a creation command."""

        if value != "CreateTenant":
            raise ValueError("command_name must be CreateTenant")
        return value


class TenantTransitionCommandEnvelope(CommandEnvelope):
    """Envelope for tenant lifecycle transitions."""

    payload: TenantTransitionPayload

    @field_validator("command_name")
    @classmethod
    def require_transition_command(cls, value: str) -> str:
        """Ensure this envelope identifies a supported transition command."""

        allowed_commands = {
            "ActivateTenant",
            "SuspendTenant",
            "ReactivateTenant",
            "DecommissionTenant",
        }
        if value not in allowed_commands:
            raise ValueError("command_name must identify a tenant transition")
        return value


class TenantResponse(ContractModel):
    """Public tenant representation."""

    tenant_id: UUID
    name: TenantNameValue
    slug: TenantSlugValue
    state: TenantState
    version: int = Field(ge=0)
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def require_aware_timestamp(cls, value: datetime) -> datetime:
        """Reject response timestamps without an explicit timezone."""

        if value.tzinfo is None:
            raise ValueError("timestamps must include a timezone")
        return value


class ErrorDetail(ContractModel):
    """Safe machine-readable error detail."""

    code: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=500)
    retryable: bool


class ErrorResponse(ContractModel):
    """Standard error response."""

    request_id: UUID
    error: ErrorDetail
