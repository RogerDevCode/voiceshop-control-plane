"""Unit-of-work port for atomic domain changes."""

from types import TracebackType
from typing import Protocol, Self

from voiceshop_control_plane.domain.ports.audit import AuditRepository
from voiceshop_control_plane.domain.ports.idempotency import IdempotencyRepository
from voiceshop_control_plane.domain.ports.repositories import TenantRepository


class UnitOfWork(Protocol):
    """Transaction boundary exposed to application services."""

    @property
    def tenants(self) -> TenantRepository:
        """Access the tenant repository in the active transaction."""

        ...

    @property
    def idempotency(self) -> IdempotencyRepository:
        """Access idempotency persistence in the active transaction."""

        ...

    @property
    def audit(self) -> AuditRepository:
        """Access audit persistence in the active transaction."""

        ...

    async def __aenter__(self) -> Self:
        """Open a transaction scope."""

        ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the transaction scope."""

    async def commit(self) -> None:
        """Commit all changes in the scope."""

    async def rollback(self) -> None:
        """Roll back all changes in the scope."""
