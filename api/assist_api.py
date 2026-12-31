"""
assist_api.py  --  STEP 1 of 4: fetch the raw data from ASSIST.

WHAT THIS FILE DOES (plain English)
-----------------------------------
When you open an agreement on assist.org, your browser quietly asks ASSIST's
server for the data and gets it back as JSON (structured text). This file
asks the same questions, through replaceable parts:

    AssistSource   fetch one answer (website, saved-only, sample, later the official API)
    CacheStore     save and load answers (files now, Supabase later)
    RequestPacer   space out live ASSIST requests

AssistClient combines those three and keeps today's methods:

    1. institutions()        "What schools exist?"
    2. academic_years()      "What academic years exist?"
    3. partner_years(...)    "For which years does DVC have agreements with
                              each university?"
    4. list_majors(...)      "What majors does Berkeley have agreements for
                              with DVC this year?"
    5. get_agreement(key)    "Give me the full agreement for this one major."

THREE THINGS IT DOES TO BE A POLITE GUEST
-----------------------------------------
* Caching: every answer is saved in the `.cache` folder. Asking the same
  question again reads the saved copy instead of contacting ASSIST. Saved
  copies are considered fresh for 7 days (agreements rarely change).
* Rate limiting: live requests wait at least 1.5 seconds, even when several
  students ask at the same time, and the whole site stops at the cap in
  settings.py.
* Backing off: if ASSIST says "too many requests" (error 429), it waits and
  tries again a couple of times instead of hammering the server.

Saved-only is the default. AssistClient() never contacts assist.org unless
ASSIST_MODE=live.
"""

import sys
import threading
from pathlib import Path

from assist_source import (
    AssistBusy,
    AssistError,
    BASE_URL,
    RATE_LIMIT_WAITS_SECONDS,
    SavedOnlyAssistSource,
    TIMEOUT_SECONDS,
    USER_AGENT,
    WebsiteAssistSource,
    agreement_path,
    majors_path,
    partner_years_path,
    source_for_mode,
)
from cache_store import (
    CACHE_MAX_AGE_SECONDS,
    CacheUnavailable,
    FileCacheStore,
    MemoryCacheStore,
    NullCacheStore,
    build_cache_store,
)
from request_pacer import SECONDS_BETWEEN_REQUESTS, RequestPacer, shared_pacer
from settings import LIVE, SAMPLE, assist_mode

# Saved answers live next to this file, in a folder called ".cache".
CACHE_DIR = Path(__file__).resolve().parent / ".cache"


class AssistClient:
    """Talks to ASSIST. Create one and reuse it for all questions."""

    def __init__(
        self,
        use_cache=True,
        refresh=False,
        offline=None,
        verbose=False,
        source=None,
        cache=None,
        pacer=None,
        mode=None,
    ):
        """
        use_cache: read/write saved answers in the .cache folder.
        refresh:   ignore saved answers and ask ASSIST again (still saves).
        offline:   True never contacts ASSIST. None or False follows
                   ASSIST_MODE (saved-only unless ASSIST_MODE=live).
        verbose:   print a line for every question asked.
        source, cache, pacer: replaceable parts. Tests pass these in.
        mode:      override ASSIST_MODE for this client.
        """
        self.mode = mode or assist_mode()
        if offline is True:
            self.offline = True
        elif self.mode == SAMPLE:
            self.offline = False
        else:
            self.offline = self.mode != LIVE
        self.use_cache = use_cache
        self.refresh = refresh and not self.offline
        self.verbose = verbose
        if pacer is None:
            # Sample answers count against the cap but needn't be spaced out.
            pacer = RequestPacer(interval=0) if self.mode == SAMPLE else shared_pacer()
        self.pacer = pacer
        if cache is not None:
            self.cache = cache
        elif self.mode == SAMPLE and not self.offline:
            # Sample answers must never reach .cache or the shared table.
            self.cache = MemoryCacheStore()
        elif use_cache:
            self.cache = build_cache_store()
        else:
            self.cache = NullCacheStore()
        self._flights = {}
        self._flight_lock = threading.Lock()
        if source is not None:
            self.source = source
        elif self.offline:
            self.source = SavedOnlyAssistSource()
        elif self.mode == SAMPLE:
            self.source = source_for_mode(SAMPLE, verbose=verbose, pacer=self.pacer)
        else:
            self.source = WebsiteAssistSource(pacer=self.pacer, verbose=verbose)
        # Kept so older tests and helpers that inspect the client still work.
        self._opener = None
        self._token = None
        self._last_request_time = 0

    def institutions(self):
        """Every school ASSIST knows about (community colleges, UCs, CSUs)."""
        return self._get("institutions")

    def academic_years(self):
        """List like [{"id": 77, "fallYear": 2026}, ...]."""
        return self._get("AcademicYears")

    def partner_years(self, sending_id):
        """
        Which years have agreements between this community college and each
        university. Returns {university_id: [year_id, year_id, ...]}.
        """
        answer = self._get(partner_years_path(sending_id))
        years = {}
        for entry in answer:
            partner = entry.get("institutionParentId")
            years.setdefault(partner, set()).update(entry.get("receivingYearIds") or [])
        return {partner: sorted(ids) for partner, ids in years.items()}

    def list_majors(self, year_id, sending_id, receiving_id):
        """
        All major agreements between one community college (sending) and one
        university (receiving) for one year.

        Returns a list like:
            [{"label": "Electrical Engineering & Computer Sciences, B.S.",
              "key": "77/114/to/79/Major/3c5d668a-..."}, ...]
        """
        answer = self._get(majors_path(year_id, sending_id, receiving_id))
        return answer.get("reports", [])

    def get_agreement(self, key):
        """
        The full agreement for one major. `key` comes from list_majors().

        Returns the "result" part of ASSIST's answer. Note: several fields
        inside it (templateAssets, articulations, ...) are JSON *stored as
        text*; agreement_parser.py unpacks them.
        """
        answer = self._get(agreement_path(key))
        if not answer.get("isSuccessful") or not answer.get("result"):
            raise AssistError(f"ASSIST has no agreement for key {key}")
        return answer["result"]

    def saved_paths(self, paths):
        """Which of these questions already have a saved answer. Never contacts ASSIST."""
        if not self.use_cache or self.refresh:
            return set()
        try:
            return self.cache.saved_paths(paths)
        except CacheUnavailable as error:
            self._cache_unavailable(error)

    def full_for(self):
        """Seconds until ASSIST may be asked again. 0 when it may be now, or never is."""
        return 0 if self.offline else self.pacer.full_for()

    def _cache_path(self, path):
        """Where the saved answer for this question lives."""
        store = self.cache if isinstance(self.cache, FileCacheStore) else FileCacheStore()
        return store.path_for(path)

    def _cache_unavailable(self, error):
        raise AssistError(
            "The shared agreement cache is unavailable. Try again in a moment."
        ) from error

    def _load_entry(self, path):
        if not self.use_cache:
            return None
        try:
            return self.cache.load_entry(path)
        except CacheUnavailable as error:
            self._cache_unavailable(error)

    def _read_cache(self, path):
        if not self.use_cache or self.refresh:
            return None
        entry = self._load_entry(path)
        if entry is None:
            return None
        ignore_age = self.offline or self.mode == SAMPLE
        if ignore_age or entry.is_fresh():
            return entry.answer
        return None

    def _write_cache(self, path, answer):
        if not self.use_cache:
            return
        try:
            self.cache.save(path, answer)
        except CacheUnavailable as error:
            self._cache_unavailable(error)

    def _wait_politely(self):
        self.pacer.wait()
        self._last_request_time = __import__("time").time()

    @staticmethod
    def _seconds_to_wait(error, attempt):
        return WebsiteAssistSource._seconds_to_wait(error, attempt)

    def _start_session(self):
        if isinstance(self.source, WebsiteAssistSource):
            self.source._start_session()
            self._opener = self.source._opener
            self._token = self.source._token
            return
        raise AssistError("Saved-only mode never starts an ASSIST session.")

    def _get(self, path, _new_token_tried=False, _rate_limit_tries=0):
        """Ask ASSIST one question (or read the saved answer)."""
        if self.refresh:
            if self.offline:
                raise AssistError(
                    "Offline mode: there is no saved copy of this ASSIST data yet. "
                    f"Saved-only mode never contacts assist.org. ({path})"
                )
            return self._fetch_singleflight(path)

        entry = self._load_entry(path)
        ignore_age = self.offline or self.mode == SAMPLE
        if entry is not None and (ignore_age or entry.is_fresh()):
            if self.verbose:
                print(f"  [saved copy] {path}", file=sys.stderr)
            return entry.answer

        stale = entry.answer if entry is not None else None
        if stale is not None:
            if self.verbose:
                print(f"  [saved copy, refreshing] {path}", file=sys.stderr)
            if not self.offline:
                self._start_background_refresh(path)
            return stale

        if self.offline:
            raise AssistError(
                "Offline mode: there is no saved copy of this ASSIST data yet. "
                f"Saved-only mode never contacts assist.org. ({path})"
            )

        return self._fetch_singleflight(path)

    def _start_background_refresh(self, path):
        with self._flight_lock:
            if path in self._flights:
                return
        thread = threading.Thread(
            target=self._refresh_quietly,
            args=(path,),
            daemon=True,
            name=f"assist-refresh-{path[:24]}",
        )
        thread.start()

    def _refresh_quietly(self, path):
        try:
            self._fetch_singleflight(path, serve_stale_on_error=True)
        except Exception:
            return

    def _fetch_singleflight(self, path, serve_stale_on_error=False):
        """One fetch fills the row. Other waiters for the same path share it."""
        with self._flight_lock:
            flight = self._flights.get(path)
            leader = flight is None
            if leader:
                flight = _Flight()
                self._flights[path] = flight

        if not leader:
            flight.event.wait()
            if flight.error is not None:
                if serve_stale_on_error:
                    entry = self._load_entry(path)
                    if entry is not None:
                        return entry.answer
                raise flight.error
            return flight.answer

        try:
            stale = None
            if not self.refresh:
                entry = self._load_entry(path)
                ignore_age = self.offline or self.mode == SAMPLE
                if entry is not None and (ignore_age or entry.is_fresh()):
                    flight.answer = entry.answer
                    return entry.answer
                if entry is not None:
                    stale = entry.answer

            if self.verbose and not isinstance(self.source, WebsiteAssistSource):
                print(f"  [asking source] {path}", file=sys.stderr)
            try:
                answer = self.source.fetch(path)
            except AssistError:
                if stale is not None:
                    flight.answer = stale
                    return stale
                raise
            self._write_cache(path, answer)
            flight.answer = answer
            return answer
        except Exception as error:
            flight.error = error
            raise
        finally:
            flight.event.set()
            with self._flight_lock:
                if self._flights.get(path) is flight:
                    del self._flights[path]


class _Flight:
    """Waiters block on event until the leader stores answer or error."""

    def __init__(self):
        self.event = threading.Event()
        self.answer = None
        self.error = None


def institution_names(institution):
    """All names a school has gone by (schools get renamed over the years)."""
    return [n.get("name", "") for n in institution.get("names", [])]


def current_name(institution):
    """The school's most recent name."""
    names = institution.get("names", [])
    if not names:
        return f"Institution {institution.get('id')}"
    return max(names, key=lambda n: n.get("fromYear") or 0).get("name", "")


# Re-export names that older code imported from this module.
__all__ = [
    "AssistBusy",
    "AssistClient",
    "AssistError",
    "BASE_URL",
    "CACHE_DIR",
    "CACHE_MAX_AGE_SECONDS",
    "RATE_LIMIT_WAITS_SECONDS",
    "RequestPacer",
    "SECONDS_BETWEEN_REQUESTS",
    "TIMEOUT_SECONDS",
    "USER_AGENT",
    "current_name",
    "institution_names",
    "majors_path",
]
