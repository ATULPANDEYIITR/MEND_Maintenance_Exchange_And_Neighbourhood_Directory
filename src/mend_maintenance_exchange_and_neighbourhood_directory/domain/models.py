"""Immutable, validated domain entities for the MEND marketplace."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from .enums import DepositStatus, ProviderVerification, QuoteStatus, RepairCategory, RepairStatus
from .errors import ValidationError

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}$")
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_POSTAL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 -]{1,11}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_after(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def validate_timestamp(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{field_name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValidationError(f"{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def validate_id(value: str, field_name: str = "id") -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise ValidationError(f"{field_name} must be 1-100 safe identifier characters")
    return value


def validate_postal_code(value: str) -> str:
    if not isinstance(value, str) or not _POSTAL_RE.fullmatch(value.strip()):
        raise ValidationError("postal code must contain 2-12 letters, digits, spaces, or hyphens")
    return value.strip().upper()


def validate_amount(amount_cents: int, field_name: str = "amount_cents") -> int:
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int) or amount_cents <= 0:
        raise ValidationError(f"{field_name} must be a positive integer number of minor units")
    if amount_cents > 100_000_000_000:
        raise ValidationError(f"{field_name} exceeds the supported maximum")
    return amount_cents


def validate_currency(value: str) -> str:
    if not isinstance(value, str) or not _CURRENCY_RE.fullmatch(value):
        raise ValidationError("currency must be a three-letter uppercase ISO-style code")
    return value


def _text(value: str, field_name: str, maximum: int, minimum: int = 1) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be text")
    normalized = value.strip()
    if not minimum <= len(normalized) <= maximum:
        raise ValidationError(f"{field_name} must contain {minimum}-{maximum} characters")
    return normalized


@dataclass(frozen=True, slots=True)
class Provider:
    name: str
    primary_category: RepairCategory
    service_area_postcodes: tuple[str, ...]
    contact_email: str | None = None
    phone: str | None = None
    is_available: bool = True
    verification_status: ProviderVerification = ProviderVerification.PENDING
    id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", validate_id(self.id))
        object.__setattr__(self, "name", _text(self.name, "provider name", 120))
        try:
            object.__setattr__(self, "primary_category", RepairCategory(self.primary_category))
            object.__setattr__(
                self, "verification_status", ProviderVerification(self.verification_status)
            )
        except ValueError as exc:
            raise ValidationError("provider category or verification status is invalid") from exc
        if not isinstance(self.service_area_postcodes, (tuple, list)):
            raise ValidationError("service_area_postcodes must be a list or tuple")
        areas = tuple(sorted({validate_postal_code(code) for code in self.service_area_postcodes}))
        if not areas or len(areas) > 200:
            raise ValidationError("provider must serve between 1 and 200 postal codes")
        object.__setattr__(self, "service_area_postcodes", areas)
        if self.contact_email is not None:
            email = _text(self.contact_email, "contact email", 254)
            if not _EMAIL_RE.fullmatch(email):
                raise ValidationError("contact email is invalid")
            object.__setattr__(self, "contact_email", email.lower())
        if self.phone is not None:
            object.__setattr__(self, "phone", _text(self.phone, "phone", 32))
        if not isinstance(self.is_available, bool):
            raise ValidationError("is_available must be a boolean")
        object.__setattr__(self, "created_at", validate_timestamp(self.created_at, "created_at"))


@dataclass(frozen=True, slots=True)
class RepairRequest:
    homeowner_id: str
    title: str
    description: str
    category: RepairCategory
    postal_code: str
    id: str = field(default_factory=lambda: str(uuid4()))
    status: RepairStatus = RepairStatus.OPEN
    assigned_provider_id: str | None = None
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    completed_at: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", validate_id(self.id))
        object.__setattr__(self, "homeowner_id", validate_id(self.homeowner_id, "homeowner_id"))
        object.__setattr__(self, "title", _text(self.title, "title", 160))
        object.__setattr__(self, "description", _text(self.description, "description", 5000, 10))
        try:
            object.__setattr__(self, "category", RepairCategory(self.category))
            object.__setattr__(self, "status", RepairStatus(self.status))
        except ValueError as exc:
            raise ValidationError("repair category or status is invalid") from exc
        object.__setattr__(self, "postal_code", validate_postal_code(self.postal_code))
        if self.assigned_provider_id is not None:
            object.__setattr__(
                self, "assigned_provider_id",
                validate_id(self.assigned_provider_id, "assigned_provider_id"),
            )
        object.__setattr__(self, "created_at", validate_timestamp(self.created_at, "created_at"))
        object.__setattr__(self, "updated_at", validate_timestamp(self.updated_at, "updated_at"))
        if self.completed_at is not None:
            object.__setattr__(
                self, "completed_at", validate_timestamp(self.completed_at, "completed_at")
            )
        if self.status == RepairStatus.COMPLETED and self.completed_at is None:
            raise ValidationError("completed repairs must have completed_at")
        if self.status == RepairStatus.ASSIGNED and self.assigned_provider_id is None:
            raise ValidationError("assigned repairs must identify an assigned provider")


@dataclass(frozen=True, slots=True)
class Quotation:
    repair_request_id: str
    provider_id: str
    amount_cents: int
    currency: str = "INR"
    id: str = field(default_factory=lambda: str(uuid4()))
    status: QuoteStatus = QuoteStatus.PENDING
    expires_at: str = field(default_factory=lambda: utc_after(7))
    created_at: str = field(default_factory=utc_now)
    notes: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", validate_id(self.id))
        object.__setattr__(
            self, "repair_request_id", validate_id(self.repair_request_id, "repair_request_id")
        )
        object.__setattr__(self, "provider_id", validate_id(self.provider_id, "provider_id"))
        object.__setattr__(self, "amount_cents", validate_amount(self.amount_cents))
        object.__setattr__(self, "currency", validate_currency(self.currency))
        try:
            object.__setattr__(self, "status", QuoteStatus(self.status))
        except ValueError as exc:
            raise ValidationError("quotation status is invalid") from exc
        object.__setattr__(self, "expires_at", validate_timestamp(self.expires_at, "expires_at"))
        object.__setattr__(self, "created_at", validate_timestamp(self.created_at, "created_at"))
        if self.notes is not None:
            object.__setattr__(self, "notes", _text(self.notes, "notes", 2000))


@dataclass(frozen=True, slots=True)
class Deposit:
    repair_request_id: str
    quotation_id: str
    amount_cents: int
    currency: str = "INR"
    id: str = field(default_factory=lambda: str(uuid4()))
    status: DepositStatus = DepositStatus.RECORDED
    created_at: str = field(default_factory=utc_now)
    external_reference: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", validate_id(self.id))
        object.__setattr__(
            self, "repair_request_id", validate_id(self.repair_request_id, "repair_request_id")
        )
        object.__setattr__(self, "quotation_id", validate_id(self.quotation_id, "quotation_id"))
        object.__setattr__(self, "amount_cents", validate_amount(self.amount_cents))
        object.__setattr__(self, "currency", validate_currency(self.currency))
        try:
            object.__setattr__(self, "status", DepositStatus(self.status))
        except ValueError as exc:
            raise ValidationError("deposit status is invalid") from exc
        object.__setattr__(self, "created_at", validate_timestamp(self.created_at, "created_at"))
        if self.external_reference is not None:
            object.__setattr__(
                self, "external_reference",
                _text(self.external_reference, "external_reference", 160),
            )


@dataclass(frozen=True, slots=True)
class Feedback:
    repair_request_id: str
    provider_id: str
    homeowner_id: str
    rating: int
    comments: str | None = None
    id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", validate_id(self.id))
        object.__setattr__(
            self, "repair_request_id", validate_id(self.repair_request_id, "repair_request_id")
        )
        object.__setattr__(self, "provider_id", validate_id(self.provider_id, "provider_id"))
        object.__setattr__(self, "homeowner_id", validate_id(self.homeowner_id, "homeowner_id"))
        if isinstance(self.rating, bool) or not isinstance(self.rating, int) or not 1 <= self.rating <= 5:
            raise ValidationError("rating must be an integer between 1 and 5")
        if self.comments is not None:
            object.__setattr__(self, "comments", _text(self.comments, "comments", 2000))
        object.__setattr__(self, "created_at", validate_timestamp(self.created_at, "created_at"))


@dataclass(frozen=True, slots=True)
class RepairEvent:
    repair_request_id: str
    event_type: str
    actor_id: str
    details: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "repair_request_id", validate_id(self.repair_request_id, "repair_request_id")
        )
        object.__setattr__(self, "actor_id", validate_id(self.actor_id, "actor_id"))
        object.__setattr__(self, "event_type", _text(self.event_type, "event_type", 80))
        if not isinstance(self.details, dict):
            raise ValidationError("event details must be an object")
        object.__setattr__(self, "created_at", validate_timestamp(self.created_at, "created_at"))
