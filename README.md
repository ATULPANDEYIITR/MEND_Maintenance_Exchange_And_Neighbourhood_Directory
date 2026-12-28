# MEND - Maintenance Exchange and Neighbourhood Directory

MEND is a Python neighbourhood repair marketplace foundation. It connects households with local maintenance professionals and supports provider discovery, repair requests, quotations, repair lifecycle tracking, deposit records, service history, feedback, and aggregate operational reporting.

> Current delivery: a tested Python domain/API foundation using SQLite. It is not yet a multi-user hosted service, and the deposit ledger does not move money or integrate with a payment gateway.

## Capabilities

- Typed provider, repair, quotation, deposit, and feedback domain records with validation.
- SQLite persistence with versioned SQL migrations, indexes, foreign keys, and transaction boundaries.
- Provider discovery by primary repair category and service postcode.
- Deterministic provider ranking by verification status, average feedback, completed repairs, and stable name order.
- Repair lifecycle controls: open, quoted, assigned, in progress, completed, and cancelled.
- Quotation expiry, acceptance, and automatic rejection of competing pending quotations.
- Deposit recording and state tracking with an append-only ledger table. These records are operational bookkeeping only; external payment settlement is not performed.
- Repair event history and audit events for domain mutations.
- Aggregate reporting for completion, quotation conversion, provider count, and average resolution time.
- JSON WSGI API, bearer-token protection for writes and repair/analytics reads, bounded request bodies, request IDs, and safe internal error responses.

## Architecture

```text
HTTP / WSGI
    |
    v
MarketplaceService ---- Provider matching / Analytics
    |
    v
MarketplaceRepository
    |
    v
Database + versioned SQLite migrations
    |
    v
Providers / Repairs / Quotations / Deposits / Events / Feedback / Audit / Ledger
```

The core business layer depends on a repository abstraction rather than a web framework. SQLite is suitable for local development and a single-process initial deployment. Use PostgreSQL before running multiple API instances or requiring sustained concurrent write throughput.

## Requirements

- Python 3.10 or newer.
- SQLite (included with standard Python builds).
- Docker Compose is optional.

## Local setup

### PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
$env:MEND_DATABASE_PATH = "data\mend.sqlite3"
$env:MEND_API_TOKEN = "use-a-long-random-secret-from-your-secret-manager"
python -m mend_maintenance_exchange_and_neighbourhood_directory
```

### Linux / macOS

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
export MEND_DATABASE_PATH="./data/mend.sqlite3"
export MEND_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python -m mend_maintenance_exchange_and_neighbourhood_directory
```

The server listens on `127.0.0.1:8000` by default. Set `MEND_HOST=0.0.0.0` only when running behind a trusted network boundary or reverse proxy. See [API documentation](docs/api.md) and the [operations guide](docs/operations.md).

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `MEND_DATABASE_PATH` | `mend.sqlite3` | SQLite database file |
| `MEND_API_TOKEN` | unset | Shared bearer token; protected routes are disabled until configured |
| `MEND_HOST` | `127.0.0.1` | Bind address |
| `MEND_PORT` | `8000` | HTTP port |
| `MEND_LOG_LEVEL` | `INFO` | Python logging threshold |

Do not store the token in source control. Use a secret manager in any hosted deployment.

## API overview

Public:
- `GET /healthz`
- `GET /readyz`
- `GET /v1/providers`
- `GET /v1/matching/providers?category=appliance&postal_code=226001`

Bearer token required:
- `POST /v1/providers`
- `POST /v1/repairs`
- `GET /v1/repairs` and `GET /v1/repairs/{repair_id}`
- `POST /v1/repairs/{repair_id}/quotes`
- `POST /v1/repairs/{repair_id}/quotes/{quote_id}/accept`
- `POST /v1/repairs/{repair_id}/status`
- `POST /v1/repairs/{repair_id}/deposits/{quote_id}`
- `POST /v1/deposits/{deposit_id}/capture` or `/refund`
- `POST /v1/repairs/{repair_id}/feedback`
- `GET /v1/analytics`

The API is a first deployable contract, not a complete public multi-tenant identity platform. One shared bearer token does not provide per-user roles or homeowner-level record isolation. See [security notes](docs/security.md).

## Quality checks

```bash
python -m pip check
python -m compileall -q src app tests
python -m ruff check src app tests
python -m pytest --cov=mend_maintenance_exchange_and_neighbourhood_directory --cov-report=term-missing
```

CI runs these checks for Python 3.10, 3.11, and 3.12.

## Project documentation

- [Initial repository assessment](docs/assessment/initial-assessment.md)
- [Development roadmap](docs/roadmap.md)
- [Architecture](docs/architecture.md)
- [API contract and examples](docs/api.md)
- [Security boundaries](docs/security.md)
- [Operations, backups, and deployment](docs/operations.md)

## License

MIT. See [LICENSE](LICENSE).
