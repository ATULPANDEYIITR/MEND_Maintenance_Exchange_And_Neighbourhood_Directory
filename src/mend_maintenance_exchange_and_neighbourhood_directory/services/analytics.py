"""Reporting facade over privacy-conscious aggregate marketplace metrics."""

from ..repositories.marketplace import MarketplaceRepository


class AnalyticsService:
    """Expose aggregate operational indicators without customer-level records."""

    def __init__(self, repository: MarketplaceRepository) -> None:
        self.repository = repository

    def summary(self) -> dict:
        return self.repository.analytics_summary()
