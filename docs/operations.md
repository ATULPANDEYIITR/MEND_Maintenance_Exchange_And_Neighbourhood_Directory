# Operations and deployment guide

## Runtime

MEND currently uses the Python standard library, SQLite, and WSGI. The default listener is `127.0.0.1:8000`. The API process uses one shared SQLite connection protected by a process-local lock, which is appropriate for the first single-process deployment but not a horizontally scaled service.

Configuration:

- `MEND_DATABASE_PATH`: SQLite file path, default `mend.sqlite3`.
- `MEND_API_TOKEN`: shared bearer token; protected routes fail closed if unset.
- `MEND_HOST`: bind host, default `127.0.0.1`.
- `MEND_PORT`: port, default `8000`.
- `MEND_LOG_LEVEL`: log level, default `INFO`.

## Database migrations

Migrations are packaged in the Python distribution under `infrastructure/migrations`. On application startup, the migration runner checks SQLite `user_version` and applies sequential numbered SQL scripts. A database newer than the application is rejected.

Take a backup before deploying a new migration. Never delete or edit an already-applied migration in a deployed environment; add the next numbered migration.

## Backup and recovery

For a live SQLite database, use SQLite's online backup API or stop the process before copying the database. A simple offline backup is:

```bash
sqlite3 "$MEND_DATABASE_PATH" ".backup 'mend-backup.sqlite3'"
```

Validate backups by restoring into a separate file and checking `PRAGMA integrity_check;` and the schema version. Store encrypted backups outside the application host and define retention according to the data policy.

## Docker

Build and run:

```bash
docker build -t mend:local .
export MEND_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker compose up --build -d
docker compose ps
docker compose logs -f mend
```

The Compose service stores SQLite data in the named `mend-data` volume. Bind the service only to a trusted network and put TLS termination, access controls, and rate limiting at a reverse proxy.

## Operational checks

- `GET /healthz` checks process responsiveness.
- `GET /readyz` executes a database query and checks readiness.
- Logs include timestamps, levels, logger names, and request IDs for unexpected errors.
- Monitor disk capacity, database file growth, backup success, restore tests, process restarts, and failed authentication at the reverse proxy.
- Keep secrets in a secret manager, not in Compose files, source control, shell history, or image layers.

## Scale-out decision

Move to PostgreSQL and a production WSGI/ASGI deployment before running multiple API workers or multiple hosts. Implement connection pooling, schema migrations managed centrally, user-scoped authorization, rate limiting, and distributed observability before horizontal scaling.
