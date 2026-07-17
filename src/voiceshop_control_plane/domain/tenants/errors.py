"""Stable domain errors for tenant lifecycle operations."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DomainError(Exception):
    """Base error with a stable code and safe message."""

    code: str
    message: str
    retryable: bool = False

    def __post_init__(self) -> None:
        Exception.__init__(self, self.message)


class InvalidTenantTransition(DomainError):
    """Raised when a tenant transition is not allowed by the FSM."""

    def __init__(self, current_state: str, target_state: str) -> None:
        super().__init__(
            code="TENANT_INVALID_STATE_TRANSITION",
            message=f"Transition from {current_state} to {target_state} is not allowed.",
        )


class InvalidTenantName(DomainError):
    """Raised when a tenant name is blank or too long."""

    def __init__(self) -> None:
        super().__init__(
            code="TENANT_NAME_INVALID",
            message="Tenant name must contain 1 to 120 characters.",
        )


class InvalidTenantVersion(DomainError):
    """Raised when an expected aggregate version is invalid."""

    def __init__(self, expected: int, actual: int) -> None:
        super().__init__(
            code="TENANT_VERSION_CONFLICT",
            message=f"Expected tenant version {expected}, but actual version is {actual}.",
            retryable=True,
        )
