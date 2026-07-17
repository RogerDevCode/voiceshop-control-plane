"""Application-layer errors and authorization failures."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ApplicationError(Exception):
    """Safe error returned by an application command handler."""

    code: str
    message: str
    retryable: bool = False

    def __post_init__(self) -> None:
        Exception.__init__(self, self.message)


class AuthorizationDenied(ApplicationError):
    """Raised when a platform actor lacks the required permission."""

    def __init__(self, permission: str) -> None:
        super().__init__(
            code="AUTHORIZATION_DENIED",
            message=f"Actor is not authorized for permission {permission}.",
        )


class TenantNotFound(ApplicationError):
    """Raised when a requested tenant does not exist."""

    def __init__(self) -> None:
        super().__init__(code="TENANT_NOT_FOUND", message="Tenant was not found.")


class TenantAlreadyExists(ApplicationError):
    """Raised when a tenant slug is already registered."""

    def __init__(self) -> None:
        super().__init__(code="TENANT_ALREADY_EXISTS", message="Tenant already exists.")


class IdempotencyConflict(ApplicationError):
    """Raised when a key is reused with a different payload."""

    def __init__(self) -> None:
        super().__init__(
            code="TENANT_IDEMPOTENCY_CONFLICT",
            message="Idempotency key was already used with a different payload.",
        )


class ActivationKeyInvalidError(ApplicationError):
    """Raised when an activation key cannot be redeemed."""

    def __init__(self) -> None:
        super().__init__(code="ACTIVATION_KEY_INVALID", message="Activation key is invalid.")


class InstallationAlreadyRegisteredError(ApplicationError):
    """Raised when a tenant already has an installation."""

    def __init__(self) -> None:
        super().__init__(
            code="INSTALLATION_ALREADY_REGISTERED",
            message="Tenant installation is already registered.",
        )
