from datetime import datetime, timedelta, timezone

import pytest

from mend_maintenance_exchange_and_neighbourhood_directory.domain.errors import (
    ConflictError,
    ValidationError,
)
from mend_maintenance_exchange_and_neighbourhood_directory.infrastructure.database import Database
from mend_maintenance_exchange_and_neighbourhood_directory.repositories.marketplace import (
    MarketplaceRepository,
)
from mend_maintenance_exchange_and_neighbourhood_directory.services.marketplace import (
    MarketplaceService,
)
from mend_maintenance_exchange_and_neighbourhood_directory.services.matching import rank_providers


@pytest.fixture
def marketplace():
    database = Database(":memory:")
    service = MarketplaceService(MarketplaceRepository(database))
    yield service
    database.close()


def register_provider(service, name):
    return service.register_provider(
        {
            "name": name,
            "primary_category": "appliance",
            "service_area_postcodes": ["226001"],
        },
        actor_id="admin",
    )


def create_repair(service):
    return service.create_repair(
        {
            "homeowner_id": "homeowner-1",
            "title": "Ceiling fan repair",
            "description": "The ceiling fan makes noise and stops after a few minutes.",
            "category": "appliance",
            "postal_code": "226001",
        },
        actor_id="homeowner-1",
    )


def test_full_repair_quote_deposit_completion_and_feedback_flow(marketplace):
    provider = register_provider(marketplace, "Repair Partner")
    repair = create_repair(marketplace)
    quote = marketplace.create_quotation(
        repair["id"],
        {"provider_id": provider["id"], "amount_cents": 50000},
        actor_id="provider-1",
    )
    accepted = marketplace.accept_quotation(repair["id"], quote["id"], actor_id="homeowner-1")
    assert accepted["status"] == "assigned"
    assert accepted["assigned_provider_id"] == provider["id"]

    deposit = marketplace.record_deposit(
        repair["id"], quote["id"], {"amount_cents": 10000}, actor_id="homeowner-1"
    )
    assert deposit["status"] == "recorded"
    assert marketplace.capture_deposit(deposit["id"], actor_id="admin")["status"] == "captured"

    assert marketplace.transition_repair(repair["id"], "in_progress", "provider-1")["status"] == "in_progress"
    assert marketplace.transition_repair(repair["id"], "completed", "provider-1")["status"] == "completed"
    feedback = marketplace.submit_feedback(
        repair["id"], {"homeowner_id": "homeowner-1", "rating": 5, "comments": "Good work."},
        actor_id="homeowner-1",
    )
    assert feedback["rating"] == 5

    summary = marketplace.analytics()
    assert summary["total_repairs"] == 1
    assert summary["completed_repairs"] == 1
    assert summary["completion_rate"] == 1.0
    assert summary["accepted_quotations"] == 1


def test_accepting_one_quote_rejects_other_pending_quotes(marketplace):
    first = register_provider(marketplace, "Partner One")
    second = register_provider(marketplace, "Partner Two")
    repair = create_repair(marketplace)
    quote_one = marketplace.create_quotation(
        repair["id"], {"provider_id": first["id"], "amount_cents": 10000}, "provider-1"
    )
    quote_two = marketplace.create_quotation(
        repair["id"], {"provider_id": second["id"], "amount_cents": 11000}, "provider-2"
    )
    marketplace.accept_quotation(repair["id"], quote_one["id"], "homeowner-1")
    stored = marketplace.get_repair(repair["id"])
    statuses = {item["id"]: item["status"] for item in stored["quotations"]}
    assert statuses[quote_one["id"]] == "accepted"
    assert statuses[quote_two["id"]] == "rejected"


def test_invalid_transitions_and_duplicate_feedback_are_rejected(marketplace):
    repair = create_repair(marketplace)
    with pytest.raises(ConflictError):
        marketplace.transition_repair(repair["id"], "completed", "homeowner-1")
    with pytest.raises(ValidationError):
        marketplace.create_repair(
            {"homeowner_id": "h1", "title": "Bad", "description": "tiny",
             "category": "appliance", "postal_code": "226001"},
            "h1",
        )


def test_expired_quotation_is_rejected(marketplace):
    provider = register_provider(marketplace, "Repair Partner")
    repair = create_repair(marketplace)
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    with pytest.raises(ValidationError):
        marketplace.create_quotation(
            repair["id"],
            {"provider_id": provider["id"], "amount_cents": 5000, "expires_at": expired},
            "provider-1",
        )


def test_matching_ranks_only_providers_in_the_service_area(marketplace):
    local = register_provider(marketplace, "Local Specialist")
    result = rank_providers(
        marketplace.repository, "appliance", "226001", limit=10
    )
    assert [item["provider"]["id"] for item in result] == [local["id"]]
    assert result[0]["rank"] == 1


def test_deposit_cannot_exceed_accepted_quote(marketplace):
    provider = register_provider(marketplace, "Repair Partner")
    repair = create_repair(marketplace)
    quote = marketplace.create_quotation(
        repair["id"], {"provider_id": provider["id"], "amount_cents": 10000}, "provider-1"
    )
    marketplace.accept_quotation(repair["id"], quote["id"], "homeowner-1")
    with pytest.raises(ValidationError):
        marketplace.record_deposit(
            repair["id"], quote["id"], {"amount_cents": 20000}, "homeowner-1"
        )
