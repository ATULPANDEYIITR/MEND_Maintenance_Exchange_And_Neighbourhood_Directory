"""Typed application errors mapped to stable API responses."""


class DomainError(Exception):
    """Base class for expected business-rule failures."""


class ValidationError(DomainError, ValueError):
    """Input data violates a domain invariant."""


class NotFoundError(DomainError, LookupError):
    """A requested marketplace resource does not exist."""


class ConflictError(DomainError):
    """A requested operation conflicts with the current resource state."""


class AuthenticationError(DomainError):
    """A caller did not provide valid write credentials."""
