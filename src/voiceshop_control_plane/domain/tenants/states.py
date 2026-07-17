"""Tenant lifecycle states and allowed transitions."""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class TenantState(StrEnum):
    """Canonical lifecycle states for a tenant installation."""

    REQUESTED = "REQUESTED"
    VALIDATING = "VALIDATING"
    PROVISIONING = "PROVISIONING"
    PENDING_CONFIGURATION = "PENDING_CONFIGURATION"
    ACTIVE = "ACTIVE"
    SUSPENDING = "SUSPENDING"
    SUSPENDED = "SUSPENDED"
    REACTIVATING = "REACTIVATING"
    TERMINATING = "TERMINATING"
    TERMINATED = "TERMINATED"
    DELETION_PENDING = "DELETION_PENDING"
    DELETED = "DELETED"
    FAILED = "FAILED"


ALLOWED_TRANSITIONS: Final[Mapping[TenantState, frozenset[TenantState]]] = MappingProxyType(
    {
        TenantState.REQUESTED: frozenset({TenantState.VALIDATING}),
        TenantState.VALIDATING: frozenset({TenantState.PROVISIONING, TenantState.FAILED}),
        TenantState.PROVISIONING: frozenset(
            {TenantState.PENDING_CONFIGURATION, TenantState.FAILED}
        ),
        TenantState.PENDING_CONFIGURATION: frozenset({TenantState.ACTIVE, TenantState.FAILED}),
        TenantState.ACTIVE: frozenset({TenantState.SUSPENDING, TenantState.TERMINATING}),
        TenantState.SUSPENDING: frozenset({TenantState.SUSPENDED, TenantState.FAILED}),
        TenantState.SUSPENDED: frozenset({TenantState.REACTIVATING, TenantState.TERMINATING}),
        TenantState.REACTIVATING: frozenset({TenantState.ACTIVE, TenantState.FAILED}),
        TenantState.TERMINATING: frozenset({TenantState.TERMINATED, TenantState.FAILED}),
        TenantState.TERMINATED: frozenset({TenantState.DELETION_PENDING}),
        TenantState.DELETION_PENDING: frozenset({TenantState.DELETED}),
        TenantState.DELETED: frozenset(),
        TenantState.FAILED: frozenset({TenantState.VALIDATING, TenantState.REACTIVATING}),
    }
)
