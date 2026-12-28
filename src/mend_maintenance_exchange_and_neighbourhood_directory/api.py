"""Public API entry points, including the HTTP application factory."""

from .http import MarketplaceWSGI, create_app
from .service import ProjectService

# Backwards-compatible scaffold API retained for existing consumers.
service = ProjectService()


def create_record(payload: dict) -> dict:
    """Create a legacy generic record."""
    return service.create(payload)


def get_record(record_id: str) -> dict:
    """Retrieve a legacy generic record by identifier."""
    return service.get(record_id)


__all__ = ["MarketplaceWSGI", "create_app", "create_record", "get_record"]
