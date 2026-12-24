"""Connection pools. Every user-scoped transaction sets `app.user_id` (RLS key) with SET LOCAL semantics."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

log = logging.getLogger("db")


class DatabaseUnavailable(RuntimeError):
    pass


class Database:
    def __init__(self, url: str, name: str) -> None:
        self._url = url
        self._name = name
        self._pool: ConnectionPool[psycopg.Connection[DictRow]] | None = None
        self._lock = threading.Lock()

    def _get_pool(self) -> ConnectionPool[psycopg.Connection[DictRow]]:
        if not self._url:
            raise DatabaseUnavailable(f"{self._name}: database URL not configured")
        with self._lock:
            if self._pool is None:
                self._pool = ConnectionPool(
                    self._url, min_size=1, max_size=10, open=True, timeout=5,
                    connection_class=psycopg.Connection[DictRow],
                    kwargs={"row_factory": dict_row, "autocommit": False},
                )
        return self._pool

    def ping(self) -> bool:
        try:
            with self._get_pool().connection() as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:
            return False

    @contextmanager
    def tx(self, user_id: UUID | str | None) -> Iterator[psycopg.Connection[DictRow]]:
        """A transaction scoped to `user_id` (RLS). `None` = no user (only SECURITY DEFINER lookups work)."""
        try:
            pool = self._get_pool()
        except psycopg.OperationalError as exc:
            raise DatabaseUnavailable(str(exc)) from exc
        with pool.connection() as conn:
            with conn.transaction():
                conn.execute(
                    "SELECT set_config('app.user_id', %s, true)", (str(user_id) if user_id else "",)
                )
                yield conn

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool = None
