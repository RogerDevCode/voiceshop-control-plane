"""Stable installation errors."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InstallationError(Exception):
    """Base error for installation operations."""

    code: str
    message: str
    retryable: bool = False

    def __post_init__(self) -> None:
        Exception.__init__(self, self.message)


class ActivationKeyInvalid(InstallationError):
    """Raised when a credential cannot be redeemed."""

    def __init__(self) -> None:
        super().__init__("ACTIVATION_KEY_INVALID", "Activation key is invalid.")


class InstallationAlreadyRegistered(InstallationError):
    """Raised when a tenant already has a runtime registration."""

    def __init__(self) -> None:
        super().__init__(
            "INSTALLATION_ALREADY_REGISTERED",
            "Tenant installation is already registered.",
        )
