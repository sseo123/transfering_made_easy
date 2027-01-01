"""
cache_store.py  --  save and load ASSIST answers.

CacheStore is the swap point: files for local work now, Supabase later.
FileCacheStore keeps today's layout, so copies already saved in api/.cache
still load. The key is the first 24 hex characters of SHA-256 of the
ASSIST path, stored as {digest}.json with question, saved_at, and answer.
"""

import hashlib
import json
import threading
import time
from pathlib import Path

CACHE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60


def cache_digest(path):
    """Stable file id for one ASSIST question."""
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:24]


class CacheStore:
    """Save and load one ASSIST answer, keyed by the ASSIST path."""

    def load(self, path, ignore_age=False):
        raise NotImplementedError

    def save(self, path, answer):
        raise NotImplementedError


class MemoryCacheStore(CacheStore):
    """In-memory cache for tests."""

    def __init__(self, max_age_seconds=CACHE_MAX_AGE_SECONDS, clock=None):
        self.max_age_seconds = max_age_seconds
        self._clock = clock or time.time
        self._rows = {}
        self._lock = threading.Lock()

    def load(self, path, ignore_age=False):
        with self._lock:
            row = self._rows.get(path)
            if row is None:
                return None
            saved_at, answer = row
        if not ignore_age and self._clock() - saved_at > self.max_age_seconds:
            return None
        return answer

    def save(self, path, answer):
        with self._lock:
            self._rows[path] = (self._clock(), answer)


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

    def save(self, path, answer):
        folder = self.directory
        folder.mkdir(exist_ok=True)
        saved = {"question": path, "saved_at": time.time(), "answer": answer}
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

    def save(self, path, answer):
        return None
