"""SQLite repository for the MEND marketplace domain."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Iterator
from uuid import uuid4

from ..domain.enums import (
    DepositStatus,
    ProviderVerification,
    QuoteStatus,
    RepairCategory,
    RepairStatus,
)
from ..domain.models import (\n    Deposit, Feedback, Provider, Quotation, RepairEvent, RepairRequest,\n    validate_postal_code,\n)
from ..infrastructure.database import Database


def _provider(row: sqlite3.Row) -> Provider:
    return Provider(
        id=row["id"],
        name=row["name"],
        primary_category=RepairCategory(row["primary_category"]),
        service_area_postcodes=tuple(json.loads(row["service_area_postcodes"])),
        contact_email=row["contact_email"],
        phone=row["phone"],
        is_available=bool(row["is_available"]),
        verification_status=ProviderVerification(row["verification_status"]),
        created_at=row["created_at"],
    )


def _repair(row: sqlite3.Row) -> RepairRequest:
    return RepairRequest(
        id=row["id"],
        homeowner_id=row["homeowner_id"],
        title=row["title"],
        description=row["description"],
        category=RepairCategory(row["category"]),
        postal_code=row["postal_code"],
        status=RepairStatus(row["status"]),
        assigned_provider_id=row["assigned_provider_id"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        completed_at=row["completed_at"],
    )


def _quotation(row: sqlite3.Row) -> Quotation:
    return Quotation(
        id=row["id"],
        repair_request_id=row["repair_request_id"],
        provider_id=row["provider_id"],
        amount_cents=row["amount_cents"],
        currency=row["currency"],
        status=QuoteStatus(row["status"]),
        expires_at=row["expires_at"],
        created_at=row["created_at"],
        notes=row["notes"],
    )


def _deposit(row: sqlite3.Row) -> Deposit:
    return Deposit(
        id=row["id"],
        repair_request_id=row["repair_request_id"],
        quotation_id=row["quotation_id"],
        amount_cents=row["amount_cents"],
        currency=row["currency"],
        status=DepositStatus(row["status"]),
        created_at=row["created_at"],
        external_reference=row["external_reference"],
    )


class MarketplaceRepository:
    """Persistence operations; callers can group multiple writes in one transaction."""

    def __init__(self, database: Database) -> None:
        self.database = database

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.database.transaction() as connection:
            yield connection

    def _one(self, sql: str, parameters: tuple = (), connection=None):
        if connection is not None:
            return connection.execute(sql, parameters).fetchone()
        return self.database.fetch_one(sql, parameters)

    def _all(self, sql: str, parameters: tuple = (), connection=None):
        if connection is not None:
            return list(connection.execute(sql, parameters).fetchall())
        return self.database.fetch_all(sql, parameters)

    def create_provider(self, provider: Provider, connection=None) -> Provider:
        statement = """
            INSERT INTO providers
            (id, name, primary_category, service_area_postcodes, contact_email, phone,
             is_available, verification_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        values = (
            provider.id, provider.name, provider.primary_category.value,
            json.dumps(provider.service_area_postcodes), provider.contact_email, provider.phone,
            int(provider.is_available), provider.verification_status.value, provider.created_at,
        )
        if connection is not None:
            connection.execute(statement, values)
        else:
            with self.database.transaction() as conn:
                conn.execute(statement, values)
        return provider

    def get_provider(self, provider_id: str, connection=None) -> Provider | None:
        row = self._one("SELECT * FROM providers WHERE id = ?", (provider_id,), connection)
        return _provider(row) if row else None

    def list_providers(
        self, category: str | None = None, postal_code: str | None = None,
        available_only: bool = True, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("limit must be 1-100 and offset must be non-negative")
        clauses = []
        params: list = []
        if category:
            clauses.append("p.primary_category = ?")
            params.append(RepairCategory(category).value)
        if available_only:
            clauses.append("p.is_available = 1")
        if postal_code:
            clauses.append(
                "EXISTS (SELECT 1 FROM json_each(p.service_area_postcodes) "
                "AS service_area WHERE service_area.value = ?)"
            )
            params.append(validate_postal_code(postal_code))
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self._all(
            f"""
            SELECT p.*,
                (SELECT AVG(f.rating) FROM feedback f WHERE f.provider_id = p.id) AS average_rating,
                (SELECT COUNT(*) FROM repair_requests r
                    WHERE r.assigned_provider_id = p.id AND r.status = 'completed') AS completed_repairs
            FROM providers p
            {where}
            ORDER BY p.verification_status = 'verified' DESC, p.name COLLATE NOCASE, p.id
            LIMIT ? OFFSET ?
            """,
            tuple(params + [limit, offset]),
        )
        result = []
        for row in rows:
            provider = _provider(row)
            result.append({
                "provider": provider,
                "average_rating": (
                    float(row["average_rating"]) if row["average_rating"] is not None else None
                ),
                "completed_repairs": int(row["completed_repairs"]),
            })
        return result

    def create_repair(self, repair: RepairRequest, connection=None) -> RepairRequest:
        statement = """
            INSERT INTO repair_requests
            (id, homeowner_id, title, description, category, postal_code, status,
             assigned_provider_id, created_at, updated_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        values = (
            repair.id, repair.homeowner_id, repair.title, repair.description,
            repair.category.value, repair.postal_code, repair.status.value,
            repair.assigned_provider_id, repair.created_at, repair.updated_at, repair.completed_at,
        )
        if connection is not None:
            connection.execute(statement, values)
        else:
            with self.database.transaction() as conn:
                conn.execute(statement, values)
        return repair

    def get_repair(self, repair_id: str, connection=None) -> RepairRequest | None:
        row = self._one("SELECT * FROM repair_requests WHERE id = ?", (repair_id,), connection)
        return _repair(row) if row else None

    def list_repairs(
        self, status: str | None = None, homeowner_id: str | None = None,
        limit: int = 50, offset: int = 0
    ) -> list[RepairRequest]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("limit must be 1-100 and offset must be non-negative")
        clauses, params = [], []
        if status:
            clauses.append("status = ?")
            params.append(RepairStatus(status).value)
        if homeowner_id:
            clauses.append("homeowner_id = ?")
            params.append(homeowner_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self._all(
            f"SELECT * FROM repair_requests {where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
            tuple(params + [limit, offset]),
        )
        return [_repair(row) for row in rows]

    def update_repair(self, repair: RepairRequest, connection) -> None:
        cursor = connection.execute(
            """
            UPDATE repair_requests SET status=?, assigned_provider_id=?, updated_at=?, completed_at=?
            WHERE id=?
            """,
            (
                repair.status.value, repair.assigned_provider_id, repair.updated_at,
                repair.completed_at, repair.id,
            ),
        )
        if cursor.rowcount != 1:
            raise KeyError(f"Repair request not found: {repair.id}")

    def create_quotation(self, quotation: Quotation, connection=None) -> Quotation:
        statement = """
            INSERT INTO quotations
            (id, repair_request_id, provider_id, amount_cents, currency, status,
             expires_at, created_at, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        values = (
            quotation.id, quotation.repair_request_id, quotation.provider_id,
            quotation.amount_cents, quotation.currency, quotation.status.value,
            quotation.expires_at, quotation.created_at, quotation.notes,
        )
        if connection is not None:
            connection.execute(statement, values)
        else:
            with self.database.transaction() as conn:
                conn.execute(statement, values)
        return quotation

    def get_quotation(self, quotation_id: str, connection=None) -> Quotation | None:
        row = self._one("SELECT * FROM quotations WHERE id = ?", (quotation_id,), connection)
        return _quotation(row) if row else None

    def list_quotations(self, repair_id: str) -> list[Quotation]:
        rows = self._all(
            "SELECT * FROM quotations WHERE repair_request_id=? ORDER BY created_at, id",
            (repair_id,),
        )
        return [_quotation(row) for row in rows]

    def set_quotation_status(self, quotation_id: str, status: QuoteStatus, connection) -> None:
        cursor = connection.execute(
            "UPDATE quotations SET status=? WHERE id=?",
            (status.value, quotation_id),
        )
        if cursor.rowcount != 1:
            raise KeyError(f"Quotation not found: {quotation_id}")

    def reject_other_quotations(self, repair_id: str, accepted_id: str, connection) -> None:
        connection.execute(
            """
            UPDATE quotations SET status='rejected'
            WHERE repair_request_id=? AND id!=? AND status='pending'
            """,
            (repair_id, accepted_id),
        )

    def create_deposit(self, deposit: Deposit, connection=None) -> Deposit:
        statement = """
            INSERT INTO deposits
            (id, repair_request_id, quotation_id, amount_cents, currency, status,
             created_at, external_reference)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        values = (
            deposit.id, deposit.repair_request_id, deposit.quotation_id,
            deposit.amount_cents, deposit.currency, deposit.status.value,
            deposit.created_at, deposit.external_reference,
        )
        if connection is not None:
            connection.execute(statement, values)
        else:
            with self.database.transaction() as conn:
                conn.execute(statement, values)
        return deposit

    def get_deposit(self, deposit_id: str, connection=None) -> Deposit | None:
        row = self._one("SELECT * FROM deposits WHERE id=?", (deposit_id,), connection)
        return _deposit(row) if row else None

    def set_deposit_status(self, deposit_id: str, status: DepositStatus, connection) -> None:
        cursor = connection.execute(
            "UPDATE deposits SET status=? WHERE id=?",
            (status.value, deposit_id),
        )
        if cursor.rowcount != 1:
            raise KeyError(f"Deposit not found: {deposit_id}")

    def add_ledger_entry(
        self, deposit: Deposit, entry_type: str, connection, created_at: str | None = None
    ) -> None:
        connection.execute(
            """
            INSERT INTO payment_ledger
            (id, deposit_id, entry_type, amount_cents, currency, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()), deposit.id, entry_type, deposit.amount_cents,
                deposit.currency, created_at or deposit.created_at,
            ),
        )

    def create_feedback(self, feedback: Feedback, connection=None) -> Feedback:
        statement = """
            INSERT INTO feedback
            (id, repair_request_id, provider_id, homeowner_id, rating, comments, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        values = (
            feedback.id, feedback.repair_request_id, feedback.provider_id,
            feedback.homeowner_id, feedback.rating, feedback.comments, feedback.created_at,
        )
        if connection is not None:
            connection.execute(statement, values)
        else:
            with self.database.transaction() as conn:
                conn.execute(statement, values)
        return feedback

    def add_repair_event(self, event: RepairEvent, connection=None) -> RepairEvent:
        statement = """
            INSERT INTO repair_events
            (id, repair_request_id, event_type, actor_id, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        values = (
            event.id, event.repair_request_id, event.event_type, event.actor_id,
            json.dumps(event.details, sort_keys=True), event.created_at,
        )
        if connection is not None:
            connection.execute(statement, values)
        else:
            with self.database.transaction() as conn:
                conn.execute(statement, values)
        return event

    def list_repair_events(self, repair_id: str) -> list[dict]:
        rows = self._all(
            "SELECT * FROM repair_events WHERE repair_request_id=? ORDER BY created_at, id",
            (repair_id,),
        )
        return [
            {
                "id": row["id"], "repair_request_id": row["repair_request_id"],
                "event_type": row["event_type"], "actor_id": row["actor_id"],
                "details": json.loads(row["details_json"]), "created_at": row["created_at"],
            }
            for row in rows
        ]

    def add_audit_event(
        self, actor_id: str, action: str, target_type: str, target_id: str,
        metadata: dict, created_at: str, connection
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events
            (id, actor_id, action, target_type, target_id, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()), actor_id, action, target_type, target_id,
                json.dumps(metadata, sort_keys=True), created_at,
            ),
        )

    def analytics_summary(self) -> dict:
        row = self._one(
            """
            SELECT
              (SELECT COUNT(*) FROM repair_requests) AS total_repairs,
              (SELECT COUNT(*) FROM repair_requests WHERE status='completed') AS completed_repairs,
              (SELECT COUNT(*) FROM quotations) AS total_quotations,
              (SELECT COUNT(*) FROM quotations WHERE status='accepted') AS accepted_quotations,
              (SELECT AVG((julianday(completed_at)-julianday(created_at))*24)
                 FROM repair_requests WHERE completed_at IS NOT NULL) AS average_resolution_hours,
              (SELECT COUNT(*) FROM providers) AS total_providers,
              (SELECT COUNT(*) FROM providers WHERE verification_status='verified') AS verified_providers
            """
        )
        total_repairs = int(row["total_repairs"])
        total_quotes = int(row["total_quotations"])
        return {
            "total_repairs": total_repairs,
            "completed_repairs": int(row["completed_repairs"]),
            "completion_rate": (
                round(int(row["completed_repairs"]) / total_repairs, 4) if total_repairs else 0.0
            ),
            "total_quotations": total_quotes,
            "accepted_quotations": int(row["accepted_quotations"]),
            "quote_acceptance_rate": (
                round(int(row["accepted_quotations"]) / total_quotes, 4) if total_quotes else 0.0
            ),
            "average_resolution_hours": (
                round(float(row["average_resolution_hours"]), 2)
                if row["average_resolution_hours"] is not None else None
            ),
            "total_providers": int(row["total_providers"]),
            "verified_providers": int(row["verified_providers"]),
        }
