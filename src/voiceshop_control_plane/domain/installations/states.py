"""Installation lifecycle states."""

from enum import StrEnum


class InstallationStatus(StrEnum):
    """Operational state reported for a tenant runtime."""

    REGISTERED = "REGISTERED"
    HEALTHY = "HEALTHY"
    UNHEALTHY = "UNHEALTHY"
    SUSPENDED = "SUSPENDED"
    DECOMMISSIONED = "DECOMMISSIONED"


class ActivationKeyStatus(StrEnum):
    """State of a one-time activation credential."""

    ISSUED = "ISSUED"
    REDEEMED = "REDEEMED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"
