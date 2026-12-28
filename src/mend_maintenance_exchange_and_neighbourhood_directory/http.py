"""Small WSGI JSON API with explicit write authentication and bounded requests."""

from __future__ import annotations

import hmac
import json
import logging
import os
import sqlite3
import uuid
from http import HTTPStatus
from urllib.parse import parse_qs

from .domain.errors import AuthenticationError, ConflictError, NotFoundError, ValidationError
from .infrastructure.database import Database
from .repositories.marketplace import MarketplaceRepository
from .services.marketplace import MarketplaceService
from .services.matching import rank_providers

LOGGER = logging.getLogger("mend.api")
MAX_BODY_BYTES = 1_048_576


class MarketplaceWSGI:
    """WSGI application; provider discovery and health checks are public."""

    def __init__(self, service: MarketplaceService, database: Database, api_token: str | None):
        self.service = service
        self.database = database
        self.api_token = api_token

    def _authorized(self, environ) -> bool:
        if not self.api_token:
            raise AuthenticationError("write API is disabled until MEND_API_TOKEN is configured")
        supplied = environ.get("HTTP_AUTHORIZATION", "")
        if not supplied.startswith("Bearer "):
            return False
        return hmac.compare_digest(supplied[7:].encode(), self.api_token.encode())

    @staticmethod
    def _json_body(environ) -> dict:
        content_type = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValidationError("Content-Type must be application/json")
        try:
            length = int(environ.get("CONTENT_LENGTH") or "0")
        except ValueError as exc:
            raise ValidationError("Content-Length is invalid") from exc
        if length <= 0:
            raise ValidationError("request body is required")
        if length > MAX_BODY_BYTES:
            raise ValidationError("request body exceeds the 1 MiB limit")
        raw = environ["wsgi.input"].read(length)
        if len(raw) != length:
            raise ValidationError("request body is incomplete")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("request body must be valid UTF-8 JSON") from exc
        if not isinstance(payload, dict):
            raise ValidationError("request body must be a JSON object")
        return payload

    @staticmethod
    def _query(environ) -> dict[str, str]:
        parsed = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=False)
        return {key: values[-1] for key, values in parsed.items()}

    @staticmethod
    def _pagination(query: dict[str, str]) -> tuple[int, int]:
        try:
            limit, offset = int(query.get("limit", "50")), int(query.get("offset", "0"))
        except ValueError as exc:
            raise ValidationError("limit and offset must be integers") from exc
        if not 1 <= limit <= 100 or offset < 0:
            raise ValidationError("limit must be 1-100 and offset must be non-negative")
        return limit, offset

    def _dispatch(self, method: str, path: str, query: dict, environ) -> tuple[int, dict]:
        if method == "GET" and path == "/healthz":
            return 200, {"status": "ok"}
        if method == "GET" and path == "/readyz":
            self.database.fetch_one("SELECT 1")
            return 200, {"status": "ready", "database": "ok"}

        if method == "GET" and path in {"/v1/providers", "/v1/matching/providers"}:
            limit, offset = self._pagination(query)
            if path == "/v1/matching/providers":
                category, postal_code = query.get("category"), query.get("postal_code")
                if not category or not postal_code:
                    raise ValidationError("category and postal_code query parameters are required")
                return 200, {
                    "items": rank_providers(
                        self.service.repository, category, postal_code, limit=limit
                    )
                }
            items = self.service.list_providers(
                category=query.get("category"), postal_code=query.get("postal_code"),
                limit=limit, offset=offset,
            )
            for item in items:
                item.pop("contact_email", None)
                item.pop("phone", None)
            return 200, {"items": items, "limit": limit, "offset": offset}

        protected = path.startswith("/v1/repairs") or path.startswith("/v1/analytics")
        if method != "GET" or protected:
            if not self._authorized(environ):
                raise AuthenticationError("valid bearer token is required")

        if method == "GET" and path == "/v1/repairs":
            limit, offset = self._pagination(query)
            return 200, {
                "items": self.service.list_repairs(
                    status=query.get("status"), homeowner_id=query.get("homeowner_id"),
                    limit=limit, offset=offset,
                ),
                "limit": limit, "offset": offset,
            }
        if method == "GET" and path.startswith("/v1/repairs/"):
            repair_id = path.removeprefix("/v1/repairs/")
            if "/" in repair_id or not repair_id:
                raise NotFoundError("route not found")
            return 200, self.service.get_repair(repair_id)
        if method == "GET" and path == "/v1/analytics":
            return 200, self.service.analytics()
        if method != "POST":
            raise NotFoundError("route not found")

        parts = [part for part in path.split("/") if part]
        bodyless_action = (
            len(parts) == 6
            and parts[:2] == ["v1", "repairs"]
            and parts[3] == "quotes"
            and parts[5] == "accept"
        ) or (
            len(parts) == 4
            and parts[:2] == ["v1", "deposits"]
            and parts[3] in {"capture", "refund"}
        )
        has_body = (environ.get("CONTENT_LENGTH") or "0").strip() != "0"
        payload = self._json_body(environ) if has_body or not bodyless_action else {}
        actor_id = "api-client"
        if path == "/v1/providers":
            return 201, self.service.register_provider(payload, actor_id)
        if path == "/v1/repairs":
            return 201, self.service.create_repair(payload, actor_id)

        if len(parts) == 4 and parts[:2] == ["v1", "repairs"] and parts[3] == "quotes":
            return 201, self.service.create_quotation(parts[2], payload, actor_id)
        if (
            len(parts) == 6 and parts[:2] == ["v1", "repairs"]
            and parts[3] == "quotes" and parts[5] == "accept"
        ):
            return 200, self.service.accept_quotation(parts[2], parts[4], actor_id)
        if (
            len(parts) == 4 and parts[:2] == ["v1", "repairs"] and parts[3] == "status"
        ):
            status = payload.get("status")
            if not isinstance(status, str):
                raise ValidationError("status is required")
            return 200, self.service.transition_repair(parts[2], status, actor_id)
        if len(parts) == 5 and parts[:2] == ["v1", "repairs"] and parts[3] == "deposits":
            return 201, self.service.record_deposit(parts[2], parts[4], payload, actor_id)
        if len(parts) == 4 and parts[:2] == ["v1", "repairs"] and parts[3] == "feedback":
            return 201, self.service.submit_feedback(parts[2], payload, actor_id)
        if len(parts) == 4 and parts[:2] == ["v1", "deposits"]:
            if parts[3] == "capture":
                return 200, self.service.capture_deposit(parts[2], actor_id)
            if parts[3] == "refund":
                return 200, self.service.refund_deposit(parts[2], actor_id)
        raise NotFoundError("route not found")

    def __call__(self, environ, start_response):
        request_id = str(uuid.uuid4())
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/")
        try:
            status, result = self._dispatch(method, path, self._query(environ), environ)
            body = {"data": result, "request_id": request_id}
        except AuthenticationError as exc:
            status = 503 if not self.api_token else 401
            code = "service_unavailable" if status == 503 else "unauthorized"
            body = {"error": {"code": code, "message": str(exc)}, "request_id": request_id}
        except NotFoundError as exc:
            status = 404
            body = {"error": {"code": "not_found", "message": str(exc)}, "request_id": request_id}
        except (ValidationError, ValueError, TypeError) as exc:
            status = 400
            body = {"error": {"code": "invalid_request", "message": str(exc)}, "request_id": request_id}
        except ConflictError as exc:
            status = 409
            body = {"error": {"code": "conflict", "message": str(exc)}, "request_id": request_id}
        except sqlite3.IntegrityError:
            status = 409
            body = {
                "error": {"code": "conflict", "message": "request conflicts with stored data"},
                "request_id": request_id,
            }
        except Exception:
            LOGGER.exception("Unhandled API error request_id=%s", request_id)
            status = 500
            body = {
                "error": {"code": "internal_error", "message": "an internal error occurred"},
                "request_id": request_id,
            }
        encoded = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(encoded))),
            ("Cache-Control", "no-store"),
            ("X-Request-ID", request_id),
            ("X-Content-Type-Options", "nosniff"),
        ]
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [encoded]


def create_app(
    database_path: str | None = None, api_token: str | None = None
) -> MarketplaceWSGI:
    """Build an application from explicit arguments or environment configuration."""
    path = database_path or os.environ.get("MEND_DATABASE_PATH", "mend.sqlite3")
    token = api_token if api_token is not None else os.environ.get("MEND_API_TOKEN")
    database = Database(path)
    repository = MarketplaceRepository(database)
    return MarketplaceWSGI(MarketplaceService(repository), database, token)
