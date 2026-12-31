"""
supabase_cache.py  --  CacheStore backed by the Supabase Postgres table.

The Python API is the only reader and writer. The website and browsers never
receive CACHE_DATABASE_URL. A missing or unreachable database raises
CacheUnavailable so AssistClient does not send the miss to ASSIST.
"""

from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from cache_store import (
    CACHE_MAX_AGE_SECONDS,
    CacheEntry,
    CacheStore,
    CacheUnavailable,
    cache_digest,
)

UNAVAILABLE_MESSAGE = "The shared agreement cache is unavailable."


def normalize_database_url(url):
    """Accept postgres:// and require SSL when the host is Supabase."""
    if not url:
        raise CacheUnavailable("CACHE_DATABASE_URL is empty.")
    parsed = urlparse(url)
    scheme = parsed.scheme
    if scheme == "postgres":
        scheme = "postgresql"
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    host = (parsed.hostname or "").lower()
    if "supabase.co" in host or "supabase.com" in host:
        query.setdefault("sslmode", "require")
    return urlunparse((scheme, parsed.netloc, parsed.path, parsed.params, urlencode(query), parsed.fragment))


def _psycopg():
    try:
        import psycopg
        from psycopg.types.json import Jsonb
    except ImportError as error:
        raise CacheUnavailable(
            "Install api/requirements.txt to use the shared Supabase cache."
        ) from error
    return psycopg, Jsonb


class SupabaseCacheStore(CacheStore):
    """One Postgres row per ASSIST path. Same CacheStore methods as the files."""

    def __init__(self, database_url, max_age_seconds=CACHE_MAX_AGE_SECONDS, connect=None):
        self.database_url = normalize_database_url(database_url)
        self.max_age_seconds = max_age_seconds
        self._connect_impl = connect

    def _connect(self):
        try:
            if self._connect_impl is not None:
                return self._connect_impl(self.database_url)
            psycopg, _jsonb = _psycopg()
            return psycopg.connect(self.database_url)
        except CacheUnavailable:
            raise
        except Exception as error:
            raise CacheUnavailable(UNAVAILABLE_MESSAGE) from error

    def ping(self):
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM public.assist_cache LIMIT 1")
                    cur.fetchone()
        except CacheUnavailable:
            raise
        except Exception as error:
            raise CacheUnavailable(UNAVAILABLE_MESSAGE) from error

    def load_entry(self, path):
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT answer, EXTRACT(EPOCH FROM saved_at) "
                        "FROM public.assist_cache WHERE question = %s",
                        (path,),
                    )
                    row = cur.fetchone()
        except CacheUnavailable:
            raise
        except Exception as error:
            raise CacheUnavailable(UNAVAILABLE_MESSAGE) from error
        if row is None:
            return None
        answer, saved_at = row
        return CacheEntry(answer, float(saved_at), self.max_age_seconds)

    def saved_paths(self, paths):
        """One query that leaves the large answers in the database."""
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT question FROM public.assist_cache WHERE question = ANY(%s)",
                        (list(paths),),
                    )
                    return {question for (question,) in cur.fetchall()}
        except CacheUnavailable:
            raise
        except Exception as error:
            raise CacheUnavailable(UNAVAILABLE_MESSAGE) from error

    def load(self, path, ignore_age=False):
        entry = self.load_entry(path)
        if entry is None:
            return None
        if not ignore_age and not entry.is_fresh():
            return None
        return entry.answer

    def save(self, path, answer, saved_at=None):
        stamp = datetime.now(timezone.utc) if saved_at is None else datetime.fromtimestamp(
            float(saved_at), tz=timezone.utc
        )
        _psycopg_mod, Jsonb = _psycopg()
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO public.assist_cache (question, digest, answer, saved_at)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (question) DO UPDATE SET
                          digest = EXCLUDED.digest,
                          answer = EXCLUDED.answer,
                          saved_at = EXCLUDED.saved_at
                        """,
                        (path, cache_digest(path), Jsonb(answer), stamp),
                    )
                conn.commit()
        except CacheUnavailable:
            raise
        except Exception as error:
            raise CacheUnavailable(UNAVAILABLE_MESSAGE) from error
