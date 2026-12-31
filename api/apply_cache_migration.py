#!/usr/bin/env python3
"""
Apply the shared-cache SQL migrations to Postgres.

    CACHE_DATABASE_URL='postgresql://...' python3 apply_cache_migration.py

Runs every file in supabase/migrations in name order. Safe to run again:
the SQL uses IF NOT EXISTS and repeats the grants and RLS settings.
Does not contact ASSIST.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
MIGRATIONS = REPO / "supabase" / "migrations"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cache_store import CacheUnavailable  # noqa: E402
from settings import cache_database_url  # noqa: E402
from supabase_cache import normalize_database_url  # noqa: E402


def migration_files():
    if not MIGRATIONS.is_dir():
        raise SystemExit(f"No migrations folder at {MIGRATIONS}")
    files = sorted(MIGRATIONS.glob("*.sql"))
    if not files:
        raise SystemExit(f"No .sql files in {MIGRATIONS}")
    return files


def apply(database_url=None):
    url = database_url or cache_database_url()
    if not url:
        raise SystemExit(
            "Set CACHE_DATABASE_URL to the Postgres connection string, then run again."
        )
    try:
        import psycopg
    except ImportError as error:
        raise SystemExit("Install api/requirements.txt first.") from error

    applied = []
    try:
        with psycopg.connect(normalize_database_url(url)) as conn:
            with conn.cursor() as cur:
                for path in migration_files():
                    cur.execute(path.read_text(encoding="utf-8"))
                    applied.append(path.name)
            conn.commit()
    except CacheUnavailable:
        raise
    except Exception as error:
        raise SystemExit(
            "Could not apply migrations. Check CACHE_DATABASE_URL and that Postgres is reachable."
        ) from error
    return applied


def main():
    applied = apply()
    print("Applied:")
    for name in applied:
        print(f"  {name}")
    print("assist_cache is ready. anon and authenticated cannot read or write it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
