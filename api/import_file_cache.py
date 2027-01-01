#!/usr/bin/env python3
"""
Copy saved ASSIST answers from a .cache folder into the shared store.

Shawn's Mac keeps those files in api/.cache. After the Supabase table
exists:

    CACHE_DATABASE_URL='postgresql://...' python3 import_file_cache.py \\
        --from /path/to/api/.cache

Each file is {digest}.json with question, saved_at, and answer. The
original saved_at is kept, so a copy older than 7 days stays marked stale.
This command never contacts assist.org.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from assist_api import CACHE_DIR  # noqa: E402
from cache_store import CacheUnavailable, FileCacheStore, build_cache_store, cache_digest  # noqa: E402


def read_cache_file(path):
    """Return (question, answer, saved_at) or None if the file is not a cache row."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    question = saved.get("question")
    if not question or "answer" not in saved:
        return None
    if path.stem != cache_digest(question):
        return None
    saved_at = saved.get("saved_at")
    if not isinstance(saved_at, (int, float)):
        saved_at = path.stat().st_mtime
    return question, saved["answer"], saved_at


def import_folder(folder, store, dry_run=False):
    folder = Path(folder)
    if not folder.is_dir():
        raise SystemExit(f"No cache folder at {folder}")
    copied = 0
    skipped = 0
    for file in sorted(folder.glob("*.json")):
        row = read_cache_file(file)
        if row is None:
            skipped += 1
            continue
        question, answer, saved_at = row
        if not dry_run:
            store.save(question, answer, saved_at=saved_at)
        copied += 1
    return copied, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Copy api/.cache files into the shared ASSIST cache. Never contacts ASSIST."
    )
    parser.add_argument(
        "--from",
        dest="folder",
        default=str(CACHE_DIR),
        help="folder of saved {digest}.json files (default: api/.cache)",
    )
    parser.add_argument("--dry-run", action="store_true", help="count files without writing")
    args = parser.parse_args(argv)

    try:
        store = build_cache_store()
    except CacheUnavailable as error:
        raise SystemExit(str(error)) from error

    if isinstance(store, FileCacheStore) and Path(args.folder).resolve() == store.directory.resolve():
        raise SystemExit(
            "The destination is the local file cache. Set CACHE_DATABASE_URL "
            "so this command writes to the shared Postgres table."
        )

    try:
        copied, skipped = import_folder(args.folder, store, dry_run=args.dry_run)
    except CacheUnavailable as error:
        raise SystemExit(
            "The shared agreement cache is unavailable. Apply the migration and check CACHE_DATABASE_URL."
        ) from error

    action = "Would copy" if args.dry_run else "Copied"
    print(f"{action} {copied} saved answers from {args.folder}. Skipped {skipped}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
