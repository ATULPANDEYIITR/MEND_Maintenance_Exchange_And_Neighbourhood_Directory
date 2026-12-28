"""Transactional use cases for providers, repairs, quotations, deposits, and feedback."""

from __future__ import annotations

from datetime import datetime, timezone

from ..domain.enums import (
    DepositStatus,
    QuoteStatus,
    RepairStatus,
)
from ..domain.errors import ConflictError, NotFoundError, ValidationError
from ..domain.models import (
    Deposit,
    Feedback,
    Provider,
    Quotation,
    RepairEvent,
    RepairRequest,
    utc_now,
    validate_id,
)
from ..repositories.marketplace import MarketplaceRepository

_ALLOWED_TRANSITIONS = {
    RepairStatus.OPEN: {RepairStatus.CANCELLED},
    RepairStatus.QUOTED: {RepairStatus.CANCELLED},
    RepairStatus.ASSIGNED: {RepairStatus.IN_PROGRESS, RepairStatus.CANCELLED},
    RepairStatus.IN_PROGRESS: {RepairStatus.COMPLETED, RepairStatus.CANCELLED},
    RepairStatus.COMPLETED: set(),
    RepairStatus.CANCELLED: set(),
}


def provider_dict(provider: Provider) -> dict:
    return {
        "id": provider.id,
        "name": provider.name,
        "primary_category": provider.primary_category.value,
        "service_area_postcodes": list(provider.service_area_postcodes),
        "contact_email": provider.contact_email,
        "phone": provider.phone,
        "is_available": provider.is_available,
        "verification_status": provider.verification_status.value,
        "created_at": provider.created_at,
    }


def repair_dict(repair: RepairRequest) -> dict:
    return {
        "id": repair.id,
        "homeowner_id": repair.homeowner_id,
        "title": repair.title,
        "description": repair.description,
        "category": repair.category.value,
        "postal_code": repair.postal_code,
        "status": repair.status.value,
        "assigned_provider_id": repair.assigned_provider_id,
        "created_at": repair.created_at,
        "updated_at": repair.updated_at,
        "completed_at": repair.completed_at,
    }


def quotation_dict(quotation: Quotation) -> dict:
    return {
        "id": quotation.id,
        "repair_request_id": quotation.repair_request_id,
        "provider_id": quotation.provider_id,
        "amount_cents": quotation.amount_cents,
        "currency": quotation.currency,
        "status": quotation.status.value,
        "expires_at": quotation.expires_at,
        "created_at": quotation.created_at,
        "notes": quotation.notes,
    }


def deposit_dict(deposit: Deposit) -> dict:
    return {
        "id": deposit.id,
        "repair_request_id": deposit.repair_request_id,
        "quotation_id": deposit.quotation_id,
        "amount_cents": deposit.amount_cents,
        "currency": deposit.currency,
        "status": deposit.status.value,
        "created_at": deposit.created_at,
        "external_reference": deposit.external_reference,
    }


class MarketplaceService:
    """Coordinates domain rules and atomic persistence operations."""

    def __init__(self, repository: MarketplaceRepository) -> None:
        self.repository = repository

    @staticmethod
    def _actor(actor_id: str) -> str:
        return validate_id(actor_id, "actor_id")

    def _event(
        self, connection, repair_id: str, actor_id: str, event_type: str, details: dict
    ) -> None:
        now = utc_now()
        self.repository.add_repair_event(
            RepairEvent(
                repair_request_id=repair_id,
                event_type=event_type,
                actor_id=actor_id,
                details=details,
                created_at=now,
            ),
            connection=connection,
        )
        self.repository.add_audit_event(
            actor_id, event_type, "repair_request", repair_id, details, now, connection
        )

    def register_provider(self, payload: dict, actor_id: str = "system") -> dict:
        allowed = {
            "name", "primary_category", "service_area_postcodes", "contact_email", "phone"
        }
        if set(payload) - allowed:
            raise ValidationError("provider payload contains unsupported fields")
        provider = Provider(
            name=payload.get("name"),
            primary_category=payload.get("primary_category"),
            service_area_postcodes=tuple(payload.get("service_area_postcodes", ())),
            contact_email=payload.get("contact_email"),
            phone=payload.get("phone"),
        )
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            self.repository.create_provider(provider, connection)
            self.repository.add_audit_event(
                actor_id, "provider_registered", "provider", provider.id,
                {"verification_status": provider.verification_status.value},
                provider.created_at, connection,
            )
        return provider_dict(provider)

    def list_providers(
        self, category: str | None = None, postal_code: str | None = None,
        limit: int = 50, offset: int = 0
    ) -> list[dict]:
        candidates = self.repository.list_providers(
            category=category, postal_code=postal_code, limit=limit, offset=offset
        )
        return [
            {
                **provider_dict(item["provider"]),
                "average_rating": item["average_rating"],
                "completed_repairs": item["completed_repairs"],
            }
            for item in candidates
        ]

    def create_repair(self, payload: dict, actor_id: str) -> dict:
        allowed = {"homeowner_id", "title", "description", "category", "postal_code"}
        if set(payload) - allowed:
            raise ValidationError("repair payload contains unsupported fields")
        repair = RepairRequest(
            homeowner_id=payload.get("homeowner_id"),
            title=payload.get("title"),
            description=payload.get("description"),
            category=payload.get("category"),
            postal_code=payload.get("postal_code"),
        )
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            self.repository.create_repair(repair, connection)
            self._event(connection, repair.id, actor_id, "repair_created", {
                "category": repair.category.value, "postal_code": repair.postal_code
            })
        return repair_dict(repair)

    def get_repair(self, repair_id: str) -> dict:
        repair = self.repository.get_repair(repair_id)
        if repair is None:
            raise NotFoundError(f"Repair request not found: {repair_id}")
        return {
            **repair_dict(repair),
            "quotations": [
                quotation_dict(item) for item in self.repository.list_quotations(repair_id)
            ],
            "events": self.repository.list_repair_events(repair_id),
        }

    def list_repairs(
        self, status: str | None = None, homeowner_id: str | None = None,
        limit: int = 50, offset: int = 0
    ) -> list[dict]:
        return [
            repair_dict(item)
            for item in self.repository.list_repairs(status, homeowner_id, limit, offset)
        ]

    def create_quotation(
        self, repair_id: str, payload: dict, actor_id: str
    ) -> dict:
        allowed = {"provider_id", "amount_cents", "currency", "expires_at", "notes"}
        if set(payload) - allowed:
            raise ValidationError("quotation payload contains unsupported fields")
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            repair = self.repository.get_repair(repair_id, connection)
            if repair is None:
                raise NotFoundError(f"Repair request not found: {repair_id}")
            if repair.status not in {RepairStatus.OPEN, RepairStatus.QUOTED}:
                raise ConflictError("quotations can only be added to open or quoted requests")
            provider_id = payload.get("provider_id")
            provider = self.repository.get_provider(provider_id, connection)
            if provider is None:
                raise NotFoundError(f"Provider not found: {provider_id}")
            if not provider.is_available:
                raise ConflictError("provider is not currently available")
            if provider.primary_category != repair.category:
                raise ConflictError("provider does not offer this repair category")
            if repair.postal_code not in provider.service_area_postcodes:
                raise ConflictError("provider does not serve the repair postal code")
            quote = Quotation(
                repair_request_id=repair.id,
                provider_id=provider.id,
                amount_cents=payload.get("amount_cents"),
                currency=payload.get("currency", "INR"),
                expires_at=payload.get("expires_at") or Quotation(
                    repair_request_id=repair.id,
                    provider_id=provider.id,
                    amount_cents=1,
                ).expires_at,
                notes=payload.get("notes"),
            )
            expiry = datetime.fromisoformat(quote.expires_at)
            if expiry <= datetime.now(timezone.utc):
                raise ValidationError("quotation expiry must be in the future")
            self.repository.create_quotation(quote, connection)
            if repair.status == RepairStatus.OPEN:
                quoted = RepairRequest(
                    **{
                        **repair.__dict__,
                        "status": RepairStatus.QUOTED,
                        "updated_at": utc_now(),
                    }
                )
                self.repository.update_repair(quoted, connection)
            self._event(connection, repair.id, actor_id, "quotation_created", {
                "quotation_id": quote.id, "provider_id": provider.id,
                "amount_cents": quote.amount_cents, "currency": quote.currency,
            })
        return quotation_dict(quote)

    def accept_quotation(self, repair_id: str, quotation_id: str, actor_id: str) -> dict:
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            repair = self.repository.get_repair(repair_id, connection)
            quote = self.repository.get_quotation(quotation_id, connection)
            if repair is None:
                raise NotFoundError(f"Repair request not found: {repair_id}")
            if quote is None or quote.repair_request_id != repair_id:
                raise NotFoundError(f"Quotation not found for repair: {quotation_id}")
            if repair.status != RepairStatus.QUOTED or quote.status != QuoteStatus.PENDING:
                raise ConflictError("repair or quotation is no longer available for acceptance")
            expiry = datetime.fromisoformat(quote.expires_at)
            if expiry <= datetime.now(timezone.utc):
                raise ConflictError("quotation has expired")
            self.repository.set_quotation_status(quote.id, QuoteStatus.ACCEPTED, connection)
            self.repository.reject_other_quotations(repair.id, quote.id, connection)
            updated = RepairRequest(
                **{
                    **repair.__dict__,
                    "status": RepairStatus.ASSIGNED,
                    "assigned_provider_id": quote.provider_id,
                    "updated_at": utc_now(),
                }
            )
            self.repository.update_repair(updated, connection)
            self._event(connection, repair.id, actor_id, "quotation_accepted", {
                "quotation_id": quote.id, "provider_id": quote.provider_id
            })
        return {
            **repair_dict(updated),
            "accepted_quotation": quotation_dict(
                Quotation(
                    repair_request_id=quote.repair_request_id,
                    provider_id=quote.provider_id,
                    amount_cents=quote.amount_cents,
                    currency=quote.currency,
                    id=quote.id,
                    status=QuoteStatus.ACCEPTED,
                    expires_at=quote.expires_at,
                    created_at=quote.created_at,
                    notes=quote.notes,
                )
            ),
        }

    def transition_repair(
        self, repair_id: str, target_status: str, actor_id: str
    ) -> dict:
        try:
            target = RepairStatus(target_status)
        except ValueError as exc:
            raise ValidationError("unknown repair status") from exc
        if target == RepairStatus.ASSIGNED:
            raise ValidationError("repairs become assigned only when a quotation is accepted")
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            repair = self.repository.get_repair(repair_id, connection)
            if repair is None:
                raise NotFoundError(f"Repair request not found: {repair_id}")
            if target not in _ALLOWED_TRANSITIONS[repair.status]:
                raise ConflictError(
                    f"cannot move repair from {repair.status.value} to {target.value}"
                )
            now = utc_now()
            updated = RepairRequest(
                **{
                    **repair.__dict__,
                    "status": target,
                    "updated_at": now,
                    "completed_at": now if target == RepairStatus.COMPLETED else None,
                }
            )
            self.repository.update_repair(updated, connection)
            self._event(connection, repair.id, actor_id, "repair_status_changed", {
                "from": repair.status.value, "to": target.value
            })
        return repair_dict(updated)

    def record_deposit(self, repair_id: str, quotation_id: str, payload: dict, actor_id: str) -> dict:
        if set(payload) - {"amount_cents", "currency", "external_reference"}:
            raise ValidationError("deposit payload contains unsupported fields")
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            repair = self.repository.get_repair(repair_id, connection)
            quote = self.repository.get_quotation(quotation_id, connection)
            if repair is None:
                raise NotFoundError(f"Repair request not found: {repair_id}")
            if quote is None or quote.repair_request_id != repair_id:
                raise NotFoundError(f"Quotation not found: {quotation_id}")
            if quote.status != QuoteStatus.ACCEPTED or repair.status not in {
                RepairStatus.ASSIGNED, RepairStatus.IN_PROGRESS
            }:
                raise ConflictError("a deposit can only be recorded against an accepted quotation")
            deposit = Deposit(
                repair_request_id=repair_id,
                quotation_id=quotation_id,
                amount_cents=payload.get("amount_cents"),
                currency=payload.get("currency", quote.currency),
                external_reference=payload.get("external_reference"),
            )
            if deposit.currency != quote.currency or deposit.amount_cents > quote.amount_cents:
                raise ValidationError("deposit must use the quotation currency and not exceed its value")
            self.repository.create_deposit(deposit, connection)
            self.repository.add_ledger_entry(deposit, "deposit_recorded", connection)
            self._event(connection, repair.id, actor_id, "deposit_recorded", {
                "deposit_id": deposit.id, "amount_cents": deposit.amount_cents,
                "currency": deposit.currency,
            })
        return deposit_dict(deposit)

    def _change_deposit_status(
        self, deposit_id: str, target: DepositStatus, actor_id: str
    ) -> dict:
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            deposit = self.repository.get_deposit(deposit_id, connection)
            if deposit is None:
                raise NotFoundError(f"Deposit not found: {deposit_id}")
            allowed = {
                DepositStatus.RECORDED: {DepositStatus.CAPTURED, DepositStatus.REFUNDED},
                DepositStatus.CAPTURED: {DepositStatus.REFUNDED},
                DepositStatus.REFUNDED: set(),
            }
            if target not in allowed[deposit.status]:
                raise ConflictError(f"cannot move deposit from {deposit.status.value} to {target.value}")
            self.repository.set_deposit_status(deposit.id, target, connection)
            updated = Deposit(
                repair_request_id=deposit.repair_request_id,
                quotation_id=deposit.quotation_id,
                amount_cents=deposit.amount_cents,
                currency=deposit.currency,
                id=deposit.id,
                status=target,
                created_at=deposit.created_at,
                external_reference=deposit.external_reference,
            )
            self.repository.add_ledger_entry(updated, f"deposit_{target.value}", connection)
            self.repository.add_audit_event(
                actor_id, f"deposit_{target.value}", "deposit", deposit.id, {},
                utc_now(), connection,
            )
        return deposit_dict(updated)

    def capture_deposit(self, deposit_id: str, actor_id: str) -> dict:
        return self._change_deposit_status(deposit_id, DepositStatus.CAPTURED, actor_id)

    def refund_deposit(self, deposit_id: str, actor_id: str) -> dict:
        return self._change_deposit_status(deposit_id, DepositStatus.REFUNDED, actor_id)

    def submit_feedback(self, repair_id: str, payload: dict, actor_id: str) -> dict:
        if set(payload) - {"homeowner_id", "rating", "comments"}:
            raise ValidationError("feedback payload contains unsupported fields")
        actor_id = self._actor(actor_id)
        with self.repository.transaction() as connection:
            repair = self.repository.get_repair(repair_id, connection)
            if repair is None:
                raise NotFoundError(f"Repair request not found: {repair_id}")
            if repair.status != RepairStatus.COMPLETED or not repair.assigned_provider_id:
                raise ConflictError("feedback is available only after a completed assigned repair")
            homeowner_id = validate_id(payload.get("homeowner_id"), "homeowner_id")
            if homeowner_id != repair.homeowner_id:
                raise ConflictError("only the homeowner who created the request can leave feedback")
            feedback = Feedback(
                repair_request_id=repair.id,
                provider_id=repair.assigned_provider_id,
                homeowner_id=homeowner_id,
                rating=payload.get("rating"),
                comments=payload.get("comments"),
            )
            try:
                self.repository.create_feedback(feedback, connection)
            except Exception as exc:
                if "UNIQUE constraint failed" in str(exc):
                    raise ConflictError("feedback has already been submitted for this repair") from exc
                raise
            self.repository.add_audit_event(
                actor_id, "feedback_submitted", "repair_request", repair.id,
                {"rating": feedback.rating}, feedback.created_at, connection,
            )
        return {
            "id": feedback.id,
            "repair_request_id": feedback.repair_request_id,
            "provider_id": feedback.provider_id,
            "homeowner_id": feedback.homeowner_id,
            "rating": feedback.rating,
            "comments": feedback.comments,
            "created_at": feedback.created_at,
        }

    def analytics(self) -> dict:
        return self.repository.analytics_summary()
