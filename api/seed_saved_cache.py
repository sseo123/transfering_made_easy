#!/usr/bin/env python3
"""
Copy the checked-in DVC fixtures into api/.cache.

Saved-only mode reads that folder and never contacts assist.org. This
script uses the same file layout as a real download, so the API and the
command line tool can run locally with the four saved computing agreements.

    python3 seed_saved_cache.py

Shawn's full cache, if you have it, can be copied into api/.cache instead.
This script does not delete files that are already there.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from assist_api import CACHE_DIR, AssistClient  # noqa: E402
from assist_source import sample_answers  # noqa: E402
from cache_store import FileCacheStore  # noqa: E402


def seed(directory=None):
    folder = Path(directory) if directory is not None else CACHE_DIR
    store = FileCacheStore(directory=folder)
    answers = sample_answers()
    for path, answer in answers.items():
        store.save(path, answer)
    return len(answers), folder


def main():
    count, folder = seed()
    # Prove the seeded files load in saved-only mode, still with no network.
    client = AssistClient(offline=True, cache=FileCacheStore(directory=folder))
    schools = client.institutions()
    years = client.academic_years()
    print(f"Wrote {count} saved answers to {folder}")
    print(f"Saved-only check: {len(schools)} schools, {len(years)} academic years.")
    print("The API and CLI can now run without contacting assist.org.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
