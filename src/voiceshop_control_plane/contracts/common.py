"""Common Pydantic contract primitives."""

from datetime import datetime
from typing import Annotated, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

RequestId = Annotated[UUID, Field(description="Unique request identifier.")]
IdempotencyKeyValue = Annotated[str, Field(min_length=1, max_length=255)]
EnvironmentName = Literal["development", "test", "staging", "production"]
PayloadT = TypeVar("PayloadT", bound=BaseModel)


class ContractModel(BaseModel):
    """Base model enforcing strict, closed contracts."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        str_strip_whitespace=True,
    )


class ActorContract(ContractModel):
    """Authenticated actor metadata."""

    actor_id: UUID
    actor_type: Literal["PLATFORM_ADMIN"]


class CommandContext(ContractModel):
    """Request and tenant scope metadata."""

    request_id: RequestId
    correlation_id: UUID
    causation_id: UUID | None = None
    tenant_id: UUID | None = None
    locale: str = Field(min_length=2, max_length=16)


class CommandControl(ContractModel):
    """Idempotency and optimistic concurrency metadata."""

    idempotency_key: IdempotencyKeyValue
    expected_version: int | None = Field(default=None, ge=0)
    expires_at: datetime | None = None

    @field_validator("expires_at")
    @classmethod
    def require_aware_expiration(cls, value: datetime | None) -> datetime | None:
        """Reject expiration timestamps without an explicit timezone."""

        if value is not None and value.tzinfo is None:
            raise ValueError("expires_at must include a timezone")
        return value


class CommandEnvelope(ContractModel):
    """Common envelope for a tenant lifecycle command."""

    command_id: UUID
    command_name: str = Field(min_length=1, max_length=120)
    command_version: int = Field(ge=1)
    occurred_at: datetime
    actor: ActorContract
    context: CommandContext
    control: CommandControl

    @field_validator("occurred_at")
    @classmethod
    def require_aware_occurrence(cls, value: datetime) -> datetime:
        """Reject occurrence timestamps without an explicit timezone."""

        if value.tzinfo is None:
            raise ValueError("occurred_at must include a timezone")
        return value
