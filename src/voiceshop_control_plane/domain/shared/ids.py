"""Strongly typed identifiers and constrained scalar values."""

from dataclasses import dataclass
from re import fullmatch
from uuid import UUID, uuid4


class InvalidValueObject(ValueError):
    """Raised when a value object receives an invalid value."""


@dataclass(frozen=True, slots=True)
class TenantId:
    """Identity of a tenant in the control plane."""

    value: UUID

    @classmethod
    def new(cls) -> TenantId:
        """Create a new tenant identity."""

        return cls(uuid4())

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class TenantSlug:
    """URL-safe, lowercase tenant slug."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if not 3 <= len(normalized) <= 63:
            raise InvalidValueObject("Tenant slug must contain 3 to 63 characters.")
        if fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", normalized) is None:
            raise InvalidValueObject(
                "Tenant slug must contain lowercase letters, numbers and hyphens."
            )
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class RequestId:
    """Correlation identity for an incoming request."""

    value: UUID

    @classmethod
    def new(cls) -> RequestId:
        """Create a new request identity."""

        return cls(uuid4())

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class IdempotencyKey:
    """Bounded key used to make a write command repeatable."""

    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip()
        if not 1 <= len(normalized) <= 255:
            raise InvalidValueObject("Idempotency key must contain 1 to 255 characters.")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value
