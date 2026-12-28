"""Canonical domain enumerations used by storage, services, and the API."""

from enum import Enum


class StrEnum(str, Enum):
    """String enum compatible with the project's Python 3.10 minimum."""


class RepairCategory(StrEnum):
    APPLIANCE = "appliance"
    CLOTHING = "clothing"
    FURNITURE = "furniture"
    BICYCLE = "bicycle"
    ELECTRICAL = "electrical"
    PLUMBING = "plumbing"
    PAINTING = "painting"
    OTHER = "other"


class RepairStatus(StrEnum):
    OPEN = "open"
    QUOTED = "quoted"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class QuoteStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"


class DepositStatus(StrEnum):
    RECORDED = "recorded"
    CAPTURED = "captured"
    REFUNDED = "refunded"


class ProviderVerification(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    SUSPENDED = "suspended"
