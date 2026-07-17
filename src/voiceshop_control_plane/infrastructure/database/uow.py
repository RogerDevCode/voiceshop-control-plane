"""SQLAlchemy unit-of-work adapter."""

from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from voiceshop_control_plane.infrastructure.database.audit import SqlAlchemyAuditRepository
from voiceshop_control_plane.infrastructure.database.idempotency import (
    SqlAlchemyIdempotencyRepository,
)
from voiceshop_control_plane.infrastructure.database.installations import (
    SqlAlchemyActivationKeyRepository,
    SqlAlchemyInstallationRepository,
)
from voiceshop_control_plane.infrastructure.database.repositories import SqlAlchemyTenantRepository


class SqlAlchemyUnitOfWork:
    """Transaction boundary for application services."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    @property
    def tenants(self) -> SqlAlchemyTenantRepository:
        """Return the tenant repository for the open transaction."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        return SqlAlchemyTenantRepository(self._session)

    @property
    def idempotency(self) -> SqlAlchemyIdempotencyRepository:
        """Return the idempotency repository for the open transaction."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        return SqlAlchemyIdempotencyRepository(self._session)

    @property
    def audit(self) -> SqlAlchemyAuditRepository:
        """Return the audit repository for the open transaction."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        return SqlAlchemyAuditRepository(self._session)

    @property
    def activation_keys(self) -> SqlAlchemyActivationKeyRepository:
        """Return the activation key repository."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        return SqlAlchemyActivationKeyRepository(self._session)

    @property
    def installations(self) -> SqlAlchemyInstallationRepository:
        """Return the installation repository."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        return SqlAlchemyInstallationRepository(self._session)

    async def __aenter__(self) -> Self:
        self._session = self._session_factory()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._session is None:
            return
        if exc_type is not None:
            await self._session.rollback()
        await self._session.close()
        self._session = None

    async def commit(self) -> None:
        """Commit the active transaction."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        await self._session.commit()

    async def rollback(self) -> None:
        """Roll back the active transaction."""

        if self._session is None:
            raise RuntimeError("Unit of work is not active")
        await self._session.rollback()
