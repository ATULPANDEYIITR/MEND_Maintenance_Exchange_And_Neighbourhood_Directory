from datetime import datetime, timedelta, timezone

import pytest

from mend_maintenance_exchange_and_neighbourhood_directory.domain import (
    Provider,
    RepairCategory,
    RepairRequest,
    RepairStatus,
    ValidationError,
)


def test_provider_normalizes_postcodes_and_email():
    provider = Provider(
        name="Neighbourhood Repairs",
        primary_category=RepairCategory.APPLIANCE,
        service_area_postcodes=("226001", "226002", "226001"),
        contact_email="HELP@EXAMPLE.COM",
    )
    assert provider.service_area_postcodes == ("226001", "226002")
    assert provider.contact_email == "help@example.com"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "", "primary_category": "appliance", "service_area_postcodes": ("226001",)},
        {"name": "A", "primary_category": "unknown", "service_area_postcodes": ("226001",)},
        {"name": "A", "primary_category": "appliance", "service_area_postcodes": ()},
        {"name": "A", "primary_category": "appliance", "service_area_postcodes": ("x",)},
    ],
)
def test_provider_rejects_invalid_fields(kwargs):
    with pytest.raises(ValidationError):
        Provider(**kwargs)


def test_repair_requires_description_and_timezone_aware_timestamps():
    with pytest.raises(ValidationError):
        RepairRequest(
            homeowner_id="homeowner-1",
            title="Fan repair",
            description="too short",
            category="appliance",
            postal_code="226001",
        )
    with pytest.raises(ValidationError):
        RepairRequest(
            homeowner_id="homeowner-1",
            title="Fan repair",
            description="Ceiling fan has stopped rotating.",
            category="appliance",
            postal_code="226001",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        )


def test_completed_repair_requires_completion_timestamp():
    with pytest.raises(ValidationError):
        RepairRequest(
            homeowner_id="homeowner-1",
            title="Fan repair",
            description="Ceiling fan has stopped rotating.",
            category="appliance",
            postal_code="226001",
            status=RepairStatus.COMPLETED,
        )
