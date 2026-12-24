"""Apply SQL migrations in order as the owner role (DATABASE_ADMIN_URL). Idempotent."""

from __future__ import annotations

import sys
from pathlib import Path

import psycopg

from common.settings import get_settings

MIGRATIONS = Path(__file__).parent / "migrations"


def main() -> int:
    url = get_settings().database_admin_url
    if not url:
        print("DATABASE_ADMIN_URL not set (run scripts/db_setup.sh first)", file=sys.stderr)
        return 2
    with psycopg.connect(url, autocommit=False) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz DEFAULT now())"
        )
        conn.execute("REVOKE ALL ON schema_migrations FROM PUBLIC")
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations").fetchall()}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name in done:
                continue
            print(f"applying {f.name}")
            conn.execute(f.read_text(encoding="utf-8"))  # type: ignore[arg-type]
            conn.execute("INSERT INTO schema_migrations(name) VALUES (%s)", (f.name,))
        conn.commit()
    print("migrations up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
