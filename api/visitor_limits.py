"""
visitor_limits.py  --  decide whether a visitor may start a download.

A visitor is a random cookie plus the network they are on. Both must have
room left, so clearing cookies doesn't bring back the allowance. The numbers
are in settings.py.

Cookies and addresses are scrambled with a key that exists only in this
process, kept in memory until their limit's time is up, and never logged or
saved. Counts are lost in a restart, and hold only while there is one server.
"""

import hashlib
import hmac
import ipaddress
import secrets
import threading
import time
from typing import NamedTuple

import settings
from sliding_window import SlidingWindow

AGREEMENTS = "new agreements"
REQUESTS = "requests"


class Rule(NamedTuple):
    limit: settings.Limit
    message: str


class Visitor(NamedTuple):
    """Who is asking, already scrambled. The names match the rules below."""

    cookie: str
    network: str


class Refusal(NamedTuple):
    message: str
    retry_after: float


RULES = {
    AGREEMENTS: Visitor(
        cookie=Rule(settings.AGREEMENTS_PER_VISITOR, "You've reached the limit on new agreements for now."),
        network=Rule(settings.AGREEMENTS_PER_NETWORK, "Your network has reached the limit on new agreements for now."),
    ),
    REQUESTS: Visitor(
        cookie=Rule(settings.REQUESTS_PER_VISITOR, "That's a lot of requests in a short time."),
        network=Rule(settings.REQUESTS_PER_NETWORK, "Your network is sending a lot of requests."),
    ),
}


def network_of(address):
    """
    The part of an address that one household or campus shares. IPv6 gives
    every home a whole /64, so counting single addresses would limit nobody.
    """
    try:
        found = ipaddress.ip_address((address or "").strip())
    except ValueError:
        return "unknown"
    if found.version == 6:
        if found.ipv4_mapped:
            return str(found.ipv4_mapped)
        return str(ipaddress.ip_network((int(found), 64), strict=False))
    return str(found)


class VisitorLimits:
    """In-memory allowances, one sliding window per rule and visitor."""

    def __init__(self, rules=RULES, clock=time.monotonic):
        self._rules = rules
        self._clock = clock
        self._key = secrets.token_bytes(32)
        self._windows = {}
        self._lock = threading.Lock()

    def visitor(self, cookie, address):
        return Visitor(self._scramble(cookie or ""), self._scramble(network_of(address)))

    def take(self, kind, visitor):
        """Use up one, and return None. When there is no room, use nothing and return the Refusal."""
        with self._lock:
            now = self._clock()
            refusal = self._refusal(kind, visitor, 1, now)
            if refusal is None:
                for _, window in self._each(kind, visitor):
                    window.add(now)
            return refusal

    def refusal(self, kind, visitor, count=1):
        """Why `count` more would be refused now, or None. Uses nothing up."""
        with self._lock:
            return self._refusal(kind, visitor, count, self._clock())

    def give_back(self, kind, visitor):
        """Undo one take()."""
        with self._lock:
            for _, window in self._each(kind, visitor):
                window.undo()

    def forget_old(self):
        """Drop everyone whose time is up, including those who never came back."""
        with self._lock:
            now = self._clock()
            for window in self._windows.values():
                window.forget_old(now)
            self._windows = {key: window for key, window in self._windows.items() if len(window)}

    def _scramble(self, value):
        return hmac.new(self._key, value.encode("utf-8", "replace"), hashlib.sha256).hexdigest()

    def _each(self, kind, visitor):
        for field, rule in self._rules[kind]._asdict().items():
            key = (kind, field, getattr(visitor, field))
            yield rule, self._windows.setdefault(key, SlidingWindow(rule.limit))

    def _refusal(self, kind, visitor, count, now):
        waits = [(window.wait(now, count), rule.message) for rule, window in self._each(kind, visitor)]
        longest, message = max(waits)
        return Refusal(message, longest) if longest > 0 else None
