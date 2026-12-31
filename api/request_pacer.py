"""
request_pacer.py  --  space out and cap real ASSIST requests.

Every live call goes through one shared RequestPacer. The pacer hands out
time slots under a lock, so five students asking at once still leave at
least 1.5 seconds between requests. The old wait-then-stamp code released
those five together.

It also holds the whole-site cap. Past that it refuses instead of waiting,
because the wait could be 15 minutes.
"""

import logging
import threading
import time

from settings import ASSIST_REQUESTS, SECONDS_BETWEEN_REQUESTS
from sliding_window import SlidingWindow

log = logging.getLogger(__name__)


class RequestCapReached(Exception):
    """The whole site has asked ASSIST as often as it may for now."""

    def __init__(self, retry_after):
        super().__init__(f"No more ASSIST requests for {retry_after:.0f} seconds.")
        self.retry_after = retry_after


class RequestPacer:
    """Reserve the next ASSIST slot, then wait until that slot arrives."""

    def __init__(self, interval=SECONDS_BETWEEN_REQUESTS, clock=None, sleeper=None, cap=ASSIST_REQUESTS):
        self.interval = interval
        self._recent = SlidingWindow(cap)
        self._warn_after = 0.0
        self._clock = clock or time.monotonic
        self._sleep = sleeper or time.sleep
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self):
        """Block until this caller may send the next ASSIST request, or raise RequestCapReached."""
        with self._lock:
            now, start_at, full_for = self._next_slot()
            if full_for:
                self._warn_once(now, full_for)
                raise RequestCapReached(full_for)
            self._recent.add(start_at)
            self._next_allowed = start_at + self.interval
            delay = start_at - now
        if delay > 0:
            self._sleep(delay)
        return start_at

    def full_for(self):
        """Seconds until the cap has room again. 0 when it has room now."""
        with self._lock:
            return self._next_slot()[2]

    def usage(self):
        """For the health check."""
        with self._lock:
            full_for = self._next_slot()[2]
            limit = self._recent.limit
            return {
                "used": len(self._recent),
                "limit": limit.count,
                "window_seconds": limit.seconds,
                "full_for_seconds": round(full_for),
            }

    def _next_slot(self):
        """(now, when the next request may go, how long the cap is full for)"""
        now = self._clock()
        start_at = max(now, self._next_allowed)
        wait = self._recent.wait(start_at)
        return now, start_at, (start_at - now + wait if wait else 0)

    def _warn_once(self, now, full_for):
        if now >= self._warn_after:
            self._warn_after = now + full_for
            log.warning("Whole-site limit on ASSIST requests reached. Next one in %.0f seconds.", full_for)


_SHARED = None
_SHARED_LOCK = threading.Lock()


def shared_pacer():
    """One pacer for the whole process, so every AssistClient shares the gap."""
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is None:
            _SHARED = RequestPacer()
        return _SHARED


def reset_shared_pacer(pacer=None):
    """Replace the process pacer. Tests use this; production leaves it alone."""
    global _SHARED
    with _SHARED_LOCK:
        _SHARED = pacer
