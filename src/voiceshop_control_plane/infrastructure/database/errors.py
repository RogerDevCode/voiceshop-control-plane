"""Database adapter errors."""


class PersistenceConcurrencyError(RuntimeError):
    """Raised when an aggregate update loses an optimistic concurrency race."""
