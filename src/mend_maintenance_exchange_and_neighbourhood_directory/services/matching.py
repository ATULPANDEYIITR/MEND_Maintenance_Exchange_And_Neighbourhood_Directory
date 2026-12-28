"""Deterministic provider ranking from category, service area, trust, and outcomes."""

from __future__ import annotations

from ..domain.enums import RepairCategory
from ..domain.errors import ValidationError
from ..domain.models import validate_postal_code
from ..repositories.marketplace import MarketplaceRepository


def rank_providers(
    repository: MarketplaceRepository,
    category: str,
    postal_code: str,
    limit: int = 20,
) -> list[dict]:
    """Rank currently available category specialists serving the requested postal code."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValidationError("limit must be between 1 and 100")
    normalized_category = RepairCategory(category).value
    normalized_postal = validate_postal_code(postal_code)
    candidates = repository.list_providers(
        category=normalized_category,
        postal_code=normalized_postal,
        available_only=True,
        limit=100,
        offset=0,
    )
    candidates.sort(
        key=lambda item: (
            item["provider"].verification_status.value != "verified",
            -(item["average_rating"] if item["average_rating"] is not None else 0.0),
            -item["completed_repairs"],
            item["provider"].name.casefold(),
            item["provider"].id,
        )
    )
    return [
        {
            "provider": {
                "id": item["provider"].id,
                "name": item["provider"].name,
                "category": item["provider"].primary_category.value,
                "service_area_postcodes": list(item["provider"].service_area_postcodes),
                "verification_status": item["provider"].verification_status.value,
            },
            "average_rating": item["average_rating"],
            "completed_repairs": item["completed_repairs"],
            "rank": index + 1,
        }
        for index, item in enumerate(candidates[:limit])
    ]
