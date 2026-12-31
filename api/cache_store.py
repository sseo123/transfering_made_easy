"""
cache_store.py  --  save and load ASSIST answers.

CacheStore is the swap point: files for local work, Supabase online.
FileCacheStore keeps today's layout, so copies already saved in api/.cache
still load. The key is the first 24 hex characters of SHA-256 of the
ASSIST path, stored as {digest}.json with question, saved_at, and answer.

load() returns a fresh answer, or None when the copy is missing or stale.
load_entry() returns the saved copy even when it is stale, so AssistClient
can serve it while a refresh runs.
"""

import hashlib
import json
import threading
import time
from pathlib import Path

CACHE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60


class CacheUnavailable(Exception):
    """The cache could not be read or written. Callers must not fall through to ASSIST."""


class CacheEntry:
    """One saved answer, with the time it was stored."""

    def __init__(self, answer, saved_at, max_age_seconds=CACHE_MAX_AGE_SECONDS, clock=None):
        self.answer = answer
        self.saved_at = saved_at
        self.max_age_seconds = max_age_seconds
        self._clock = clock or time.time

    def is_fresh(self, now=None):
        if self.saved_at is None:
            return True
        current = self._clock() if now is None else now
        return current - self.saved_at <= self.max_age_seconds


def cache_digest(path):
    """Stable file id for one ASSIST question."""
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:24]


class CacheStore:
    """Save and load one ASSIST answer, keyed by the ASSIST path."""

    def load(self, path, ignore_age=False):
        raise NotImplementedError

    def save(self, path, answer, saved_at=None):
        raise NotImplementedError

    def load_entry(self, path):
        """Return a CacheEntry, including a stale copy, or None on a miss."""
        answer = self.load(path, ignore_age=True)
        if answer is None:
            return None
        return CacheEntry(answer, saved_at=None)

    def saved_paths(self, paths):
        """The paths that have a saved copy, stale ones included."""
        return {path for path in paths if self.load_entry(path) is not None}

    def ping(self):
        """Raise CacheUnavailable if the store cannot be reached."""
        return None


class MemoryCacheStore(CacheStore):
    """In-memory cache for tests and sample mode. Empty again after a restart."""

    def __init__(self, max_age_seconds=CACHE_MAX_AGE_SECONDS, clock=None):
        self.max_age_seconds = max_age_seconds
        self._clock = clock or time.time
        self._rows = {}
        self._lock = threading.Lock()

    def load_entry(self, path):
        with self._lock:
            row = self._rows.get(path)
            if row is None:
                return None
            saved_at, answer = row
        return CacheEntry(answer, saved_at, self.max_age_seconds, clock=self._clock)

    def load(self, path, ignore_age=False):
        entry = self.load_entry(path)
        if entry is None:
            return None
        if not ignore_age and not entry.is_fresh():
            return None
        return entry.answer

    def save(self, path, answer, saved_at=None):
        stamp = self._clock() if saved_at is None else saved_at
        with self._lock:
            self._rows[path] = (stamp, answer)


class FileCacheStore(CacheStore):
    """The current api/.cache folder. directory=None follows assist_api.CACHE_DIR."""

    def __init__(self, directory=None, max_age_seconds=CACHE_MAX_AGE_SECONDS):
        self._directory = Path(directory) if directory is not None else None
        self.max_age_seconds = max_age_seconds
        self._lock = threading.Lock()

    @property
    def directory(self):
        if self._directory is not None:
            return self._directory
        import assist_api
        return Path(assist_api.CACHE_DIR)

    def path_for(self, path):
        return self.directory / f"{cache_digest(path)}.json"

    def load_entry(self, path):
        file = self.path_for(path)
        if not file.exists():
            return None
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if saved.get("question") != path:
            return None
        saved_at = saved.get("saved_at")
        if not isinstance(saved_at, (int, float)):
            saved_at = file.stat().st_mtime
        return CacheEntry(saved.get("answer"), saved_at, self.max_age_seconds)

    def load(self, path, ignore_age=False):
        file = self.path_for(path)
        if not file.exists():
            return None
        too_old = time.time() - file.stat().st_mtime > self.max_age_seconds
        if too_old and not ignore_age:
            return None
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if saved.get("question") != path:
            return None
        return saved.get("answer")

    def save(self, path, answer, saved_at=None):
        folder = self.directory
        folder.mkdir(exist_ok=True)
        stamp = time.time() if saved_at is None else saved_at
        saved = {"question": path, "saved_at": stamp, "answer": answer}
        target = self.path_for(path)
        tmp = target.with_suffix(".tmp")
        payload = json.dumps(saved)
        with self._lock:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(target)


class NullCacheStore(CacheStore):
    """Used when AssistClient(use_cache=False)."""

    def load(self, path, ignore_age=False):
        return None

    def save(self, path, answer, saved_at=None):
        return None

    def load_entry(self, path):
        return None


class UnavailableCacheStore(CacheStore):
    """Stand-in for tests: every read and write fails."""

    def load(self, path, ignore_age=False):
        raise CacheUnavailable("The shared agreement cache is unavailable.")

    def save(self, path, answer, saved_at=None):
        raise CacheUnavailable("The shared agreement cache is unavailable.")

    def load_entry(self, path):
        raise CacheUnavailable("The shared agreement cache is unavailable.")

    def ping(self):
        raise CacheUnavailable("The shared agreement cache is unavailable.")


def build_cache_store(environ=None):
    """File cache locally. Supabase when CACHE_BACKEND or CACHE_DATABASE_URL says so."""
    from settings import cache_backend, cache_database_url

    backend = cache_backend(environ)
    if backend == "file":
        return FileCacheStore()
    url = cache_database_url(environ)
    if not url:
        raise CacheUnavailable(
            "CACHE_BACKEND=supabase needs CACHE_DATABASE_URL. "
            "Leave CACHE_BACKEND unset to keep the local file cache."
        )
    from supabase_cache import SupabaseCacheStore
    return SupabaseCacheStore(url)
