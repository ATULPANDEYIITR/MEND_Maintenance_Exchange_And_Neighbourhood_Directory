import sqlite3

import pytest

from mend_maintenance_exchange_and_neighbourhood_directory.domain import Provider
from mend_maintenance_exchange_and_neighbourhood_directory.infrastructure.database import Database
from mend_maintenance_exchange_and_neighbourhood_directory.repositories.marketplace import (
    MarketplaceRepository,
)


def test_migrations_are_applied_once_and_database_is_durable(tmp_path):
    path = tmp_path / "mend.sqlite3"
    database = Database(path)
    assert database.migrate() == 1
    repository = MarketplaceRepository(database)
    provider = Provider(
        name="Local Electrician",
        primary_category="electrical",
        service_area_postcodes=("226001",),
    )
    repository.create_provider(provider)
    database.close()

    reopened = Database(path)
    stored = MarketplaceRepository(reopened).get_provider(provider.id)
    assert stored is not None
    assert stored.name == "Local Electrician"
    reopened.close()


def test_payment_ledger_is_append_only():
    database = Database(":memory:")
    repository = MarketplaceRepository(database)
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as connection:
            connection.execute(
                "UPDATE payment_ledger SET entry_type='deposit_refunded' WHERE id='missing'"
            )
    database.close()


def test_provider_discovery_filters_by_category_and_postcode():
    database = Database(":memory:")
    repository = MarketplaceRepository(database)
    provider = Provider(
        name="Appliance Specialist",
        primary_category="appliance",
        service_area_postcodes=("226001",),
    )
    repository.create_provider(provider)
    assert len(repository.list_providers(category="appliance", postal_code="226001")) == 1
    assert repository.list_providers(category="plumbing", postal_code="226001") == []
    database.close()
