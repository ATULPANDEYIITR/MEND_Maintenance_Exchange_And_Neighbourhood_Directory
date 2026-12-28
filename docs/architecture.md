# MEND architecture

## Product boundary

MEND connects households with neighbourhood maintenance professionals. The current backend foundation covers provider discovery, repair requests, quotations, repair status history, deposit bookkeeping, customer feedback, and aggregate operational metrics.

This is a Python package with a small WSGI JSON API. It is not yet a hosted multi-tenant application or a browser-based frontend.

## Runtime flow

```text
HTTP client
    |
    v
WSGI adapter (http.py)
  - bounded JSON parsing
  - bearer token check for protected routes
  - request IDs and HTTP error mapping
    |
    v
MarketplaceService
  - provider registration and discovery
  - repair lifecycle invariants
  - quotation expiry and acceptance
  - deposit state transitions
  - feedback eligibility
    |
    +--------------------+
    |                    |
    v                    v
MarketplaceRepository  Matching / Analytics
    |
    v
Database
  - SQLite connection and serialized transactions
  - ordered SQL migrations
  - foreign keys, indexes, CHECK constraints
    |
    v
Marketplace tables and append-only ledger
```

## Package responsibilities

| Package | Responsibility |
|---|---|
| `domain/` | Immutable domain entities, enums, input invariants, expected domain errors |
| `services/` | Use cases, lifecycle validation, deterministic provider ranking, reporting |
| `repositories/` | SQL persistence and mapping between rows and domain entities |
| `infrastructure/` | SQLite lifecycle, transactions, migrations |
| `http.py` | WSGI adapter, request parsing, authentication gate, response envelopes |
| `server.py` | Configured local/single-process server entry point |
| `api.py` | Public application factory plus backward-compatible generic scaffold API |
| `migrations/` | Versioned schema definition and indexes |

The original `app/` modules remain as scaffold extension points for backward compatibility. The functioning marketplace implementation lives under `src/mend_maintenance_exchange_and_neighbourhood_directory/`.

## Persistence and consistency

SQLite is the initial durable adapter. Each service operation that changes more than one aggregate writes within a single `BEGIN IMMEDIATE` transaction. Database foreign keys, CHECK constraints, unique constraints, and append-only ledger triggers provide a second line of defence below service validation.

The migration runner uses SQLite's `user_version`. Existing applied migration files must be treated as immutable; schema changes require a new sequential migration.

The initial database is appropriate for a local development environment and a single-process deployment. Move to PostgreSQL and a migration process coordinated across instances before horizontal scaling.

## API boundaries

Provider listing and provider matching are public discovery operations. Writes and repair/analytics reads require a configured shared bearer token. This is a deployment guard, not user-scoped authorization: it does not implement individual accounts, roles, tenant isolation, or owner-level record access. Those are launch blockers for a public multi-user deployment.

## External integrations

No payment gateway, identity provider, email/SMS provider, geocoder, or external verification service is wired in. Deposit and payment-ledger records are internal bookkeeping and must not be interpreted as money received or refunded.

## Reliability and operations

- `/healthz` checks process responsiveness.
- `/readyz` checks database access.
- API errors carry request IDs; unexpected errors are logged server-side without returning exception details.
- SQLite backups and restore checks are described in [operations.md](operations.md).
- CI runs metadata/dependency checks, Python compilation, linting, tests, and coverage on Python 3.10–3.12.

## Architecture evolution

1. Add managed identity and policy-enforced user/role authorization.
2. Normalize service-area and availability data as scheduling/geospatial requirements grow.
3. Migrate to PostgreSQL for concurrent multi-worker operation.
4. Integrate a payment provider only with webhook signature verification, idempotency, refund reconciliation, and compliance review.
5. Add notifications and frontend clients against the stable versioned API contract.
