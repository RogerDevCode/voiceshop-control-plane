"""Standard command results and durable idempotency serialization."""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from voiceshop_control_plane.application.errors import ApplicationError
from voiceshop_control_plane.domain.ports.idempotency import IdempotencyRecord


class CommandStatus(StrEnum):
    """Lifecycle status returned by a command handler."""

    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


@dataclass(frozen=True, slots=True)
class CommandError:
    """Safe error body in a command result."""

    code: str
    message: str
    retryable: bool


@dataclass(frozen=True, slots=True)
class TenantCommandResult:
    """Deterministic result of a tenant command."""

    command_id: UUID
    status: CommandStatus
    aggregate_id: UUID | None
    aggregate_version: int | None
    event_ids: tuple[UUID, ...]
    error: CommandError | None

    @classmethod
    def completed(
        cls,
        command_id: UUID,
        aggregate_id: UUID,
        aggregate_version: int,
        event_ids: tuple[UUID, ...],
    ) -> TenantCommandResult:
        """Build a successful result."""

        return cls(
            command_id=command_id,
            status=CommandStatus.COMPLETED,
            aggregate_id=aggregate_id,
            aggregate_version=aggregate_version,
            event_ids=event_ids,
            error=None,
        )

    @classmethod
    def rejected(cls, command_id: UUID, error: ApplicationError) -> TenantCommandResult:
        """Build a safe rejected result."""

        return cls(
            command_id=command_id,
            status=CommandStatus.REJECTED,
            aggregate_id=None,
            aggregate_version=None,
            event_ids=(),
            error=CommandError(error.code, error.message, error.retryable),
        )

    def to_record_response(self) -> dict[str, str]:
        """Serialize the result to the narrow idempotency JSON contract."""

        return {
            "command_id": str(self.command_id),
            "status": self.status.value,
            "aggregate_id": str(self.aggregate_id) if self.aggregate_id else "",
            "aggregate_version": (
                str(self.aggregate_version) if self.aggregate_version is not None else ""
            ),
            "event_ids": ",".join(str(event_id) for event_id in self.event_ids),
            "error_code": self.error.code if self.error else "",
            "error_message": self.error.message if self.error else "",
            "error_retryable": str(self.error.retryable).lower() if self.error else "",
        }

    @classmethod
    def from_record(cls, record: IdempotencyRecord) -> TenantCommandResult:
        """Restore a result previously committed for the same idempotency key."""

        response = record.response
        aggregate_id = UUID(response["aggregate_id"]) if response["aggregate_id"] else None
        aggregate_version = (
            int(response["aggregate_version"]) if response["aggregate_version"] else None
        )
        event_ids = tuple(UUID(value) for value in response["event_ids"].split(",") if value)
        error = None
        if response["error_code"]:
            error = CommandError(
                code=response["error_code"],
                message=response["error_message"],
                retryable=response["error_retryable"] == "true",
            )
        return cls(
            command_id=record.command_id,
            status=CommandStatus(response["status"]),
            aggregate_id=aggregate_id,
            aggregate_version=aggregate_version,
            event_ids=event_ids,
            error=error,
        )
