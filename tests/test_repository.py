import sqlite3

import pytest

from mend_maintenance_exchange_and_neighbourhood_directory.domain import (
    Deposit, Provider, Quotation, RepairRequest,
)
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
    provider = Provider(
        name="Local Appliance Repair",
        primary_category="appliance",
        service_area_postcodes=("226001",),
    )
    repository.create_provider(provider)
    repair = RepairRequest(
        homeowner_id="homeowner-1",
        title="Fan repair",
        description="Ceiling fan makes an unusual noise when switched on.",
        category="appliance",
        postal_code="226001",
    )
    repository.create_repair(repair)
    quote = Quotation(
        repair_request_id=repair.id,
        provider_id=provider.id,
        amount_cents=20000,
    )
    repository.create_quotation(quote)
    deposit = Deposit(
        repair_request_id=repair.id,
        quotation_id=quote.id,
        amount_cents=5000,
    )
    repository.create_deposit(deposit)
    with database.transaction() as connection:
        repository.add_ledger_entry(deposit, "deposit_recorded", connection)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with database.transaction() as connection:
            connection.execute(
                "UPDATE payment_ledger SET entry_type='deposit_refunded' WHERE deposit_id=?",
                (deposit.id,),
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

def test_provider_postcode_filter_is_applied_before_pagination():
    database = Database(":memory:")
    repository = MarketplaceRepository(database)
    for index in range(3):
        repository.create_provider(
            Provider(
                name=f"A Nonlocal Provider {index}",
                primary_category="appliance",
                service_area_postcodes=("226099",),
            )
        )
    local = Provider(
        name="Z Local Provider",
        primary_category="appliance",
        service_area_postcodes=("226001",),
    )
    repository.create_provider(local)

    page = repository.list_providers(
        category="appliance", postal_code="226001", limit=1, offset=0
    )
    assert len(page) == 1
    assert page[0]["provider"].id == local.id
    database.close()
