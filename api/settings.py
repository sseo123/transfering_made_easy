"""
settings.py  --  the ASSIST download switch, every limit, and the shared secret.

By default, Transferly uses live mode: it checks the cache first and
downloads missing agreements from assist.org when needed.

Set ASSIST_MODE=saved-only to read only answers already stored on disk, or
ASSIST_MODE=sample to serve the checked-in test fixtures without contacting
assist.org. ASSIST_SAMPLE_DELAY=2 makes each answer take 2 seconds.
"""

import os
from typing import NamedTuple


class Limit(NamedTuple):
    """At most `count` in any `seconds`."""

    count: int
    seconds: int


MINUTE = 60
HOUR = 60 * MINUTE

MAX_UNIVERSITIES = 5

# New downloads only. Opening a saved plan never counts.
AGREEMENTS_PER_VISITOR = Limit(10, HOUR)
AGREEMENTS_PER_NETWORK = Limit(40, HOUR)

# Every request to ASSIST, whoever it is for. It began refusing after roughly 50 in a row.
ASSIST_REQUESTS = Limit(40, 15 * MINUTE)
SECONDS_BETWEEN_REQUESTS = 1.5

# General traffic. One open loading screen asks about 120 times a minute, and a campus shares a network.
REQUESTS_PER_VISITOR = Limit(300, MINUTE)
REQUESTS_PER_NETWORK = Limit(3000, MINUTE)

MIN_SECRET_LENGTH = 32

SAVED_ONLY = "saved-only"
LIVE = "live"
SAMPLE = "sample"

_SAVED_ONLY_VALUES = {SAVED_ONLY, "offline"}
_SAMPLE_VALUES = {SAMPLE, "fixtures", "fixture"}


def assist_mode(environ=None):
    """Return live, saved-only, or sample. Unknown values default to live."""
    env = os.environ if environ is None else environ
    raw = (env.get("ASSIST_MODE") or LIVE).strip().lower()
    if raw in _SAVED_ONLY_VALUES:
        return SAVED_ONLY
    if raw in _SAMPLE_VALUES:
        return SAMPLE
    return LIVE


def downloads_enabled(environ=None):
    """True only when ASSIST_MODE asks for live downloads."""
    return assist_mode(environ) == LIVE


def sample_delay_seconds(environ=None):
    """ASSIST_SAMPLE_DELAY: seconds each sample answer takes, to imitate a slow download."""
    env = os.environ if environ is None else environ
    try:
        return max(0.0, float(env.get("ASSIST_SAMPLE_DELAY") or 0))
    except ValueError:
        return 0.0


def cache_database_url(environ=None):
    """Postgres URL for the shared cache. Empty means the local file cache."""
    env = os.environ if environ is None else environ
    return (env.get("CACHE_DATABASE_URL") or env.get("SUPABASE_DATABASE_URL") or "").strip()


def cache_backend(environ=None):
    """
    file (default) or supabase.

    CACHE_BACKEND=file keeps files even if a database URL is set.
    CACHE_BACKEND=supabase, or a URL with CACHE_BACKEND unset, uses Postgres.
    """
    env = os.environ if environ is None else environ
    raw = (env.get("CACHE_BACKEND") or "").strip().lower()
    if raw in {"file", "files", "local"}:
        return "file"
    if raw in {"supabase", "postgres", "postgresql"}:
        return "supabase"
    if cache_database_url(env):
        return "supabase"
    return "file"


def api_secret(environ=None):
    """API_SHARED_SECRET: the password only the website knows. Empty for local work."""
    env = os.environ if environ is None else environ
    return (env.get("API_SHARED_SECRET") or "").strip()


def in_production(environ=None):
    """Render sets RENDER by itself. Any other host needs APP_ENV=production."""
    env = os.environ if environ is None else environ
    return (env.get("APP_ENV") or "").strip().lower() == "production" or bool(env.get("RENDER"))


def check_production(environ=None):
    """Stop the server from starting online where anyone could use it."""
    if in_production(environ) and len(api_secret(environ)) < MIN_SECRET_LENGTH:
        raise RuntimeError(
            f"Set API_SHARED_SECRET to a random value of at least {MIN_SECRET_LENGTH} characters, "
            "and give the website the same one. Without it anyone could use this API."
        )
