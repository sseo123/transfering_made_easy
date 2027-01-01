"""
request_pacer.py  --  space out real ASSIST requests.

Every live call goes through one shared RequestPacer. The pacer hands out
time slots under a lock, so five students asking at once still leave at
least 1.5 seconds between requests. The old wait-then-stamp code released
those five together.
"""

import threading
import time

SECONDS_BETWEEN_REQUESTS = 1.5


class RequestPacer:
    """Reserve the next ASSIST slot, then wait until that slot arrives."""

    def __init__(self, interval=SECONDS_BETWEEN_REQUESTS, clock=None, sleeper=None):
        self.interval = interval
        self._clock = clock or time.monotonic
        self._sleep = sleeper or time.sleep
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self):
        """Block until this caller may send the next ASSIST request."""
        with self._lock:
            now = self._clock()
            start_at = now if now >= self._next_allowed else self._next_allowed
            self._next_allowed = start_at + self.interval
            delay = start_at - now
        if delay > 0:
            self._sleep(delay)
        return start_at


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
