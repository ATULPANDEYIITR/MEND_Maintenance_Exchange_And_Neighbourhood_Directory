"""SQLite connection lifecycle and ordered SQL migration runner."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Iterator


class Database:
    """Thread-safe SQLite database shared by repository instances in one process."""

    def __init__(self, path: str | Path = "mend.sqlite3") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._connection = sqlite3.connect(
            self.path, timeout=10, isolation_level=None, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 10000")
        if self.path != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
            self._connection.execute("PRAGMA synchronous = NORMAL")
        self.migrate()

    def migrate(self) -> int:
        """Apply each sequential SQL migration exactly once."""
        migration_dir = Path(__file__).resolve().parent / "migrations"
        migrations = sorted(migration_dir.glob("[0-9][0-9][0-9]_*.sql"))
        with self._lock:
            current = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
            if migrations and current > int(migrations[-1].name[:3]):
                raise RuntimeError("database schema is newer than this application")
            for migration in migrations:
                version = int(migration.name[:3])
                if version <= current:
                    continue
                if version != current + 1:
                    raise RuntimeError(f"missing database migration after version {current}")
                try:
                    self._connection.executescript(migration.read_text(encoding="utf-8"))
                except sqlite3.Error:
                    if self._connection.in_transaction:
                        self._connection.rollback()
                    raise
                current = version
            return current

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Serialize writes and roll back the complete unit of work on failure."""
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except Exception:
                self._connection.rollback()
                raise
            else:
                self._connection.commit()

    def fetch_one(self, sql: str, parameters: tuple = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._connection.execute(sql, parameters).fetchone()

    def fetch_all(self, sql: str, parameters: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._connection.execute(sql, parameters).fetchall())

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
