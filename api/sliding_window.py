"""
sliding_window.py  --  count how often something happened lately.

RequestPacer and VisitorLimits both ask the same question: do more of these
fit in the last hour (or 15 minutes), and if not, when will they? Callers
hold their own lock.
"""

from collections import deque


class SlidingWindow:
    """At most limit.count times in any limit.seconds."""

    def __init__(self, limit):
        self.limit = limit
        self._times = deque()

    def __len__(self):
        return len(self._times)

    def wait(self, now, count=1):
        """Seconds until `count` more fit. 0 when they fit now."""
        self.forget_old(now)
        too_many = len(self._times) + min(count, self.limit.count) - self.limit.count
        if too_many <= 0:
            return 0
        return self._times[too_many - 1] + self.limit.seconds - now

    def add(self, when):
        self._times.append(when)

    def undo(self):
        """Take back the newest one."""
        if self._times:
            self._times.pop()

    def forget_old(self, now):
        while self._times and self._times[0] + self.limit.seconds <= now:
            self._times.popleft()
