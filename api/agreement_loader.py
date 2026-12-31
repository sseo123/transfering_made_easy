"""
agreement_loader.py  --  download agreements in the background.

The website asks for the agreements a plan needs, then asks how each one is
going. A few worker threads run PlanService.agreement, which saves every
answer through AssistClient, so the plan itself has nothing left to download.

This is the only way a visitor can start a download, so it is where their
limits are checked. A download already on its way, or saved, costs nothing.

Progress is kept in this process only. After a restart an unfinished download
reads as "not-started", and the website asks for it again.
"""

import logging
import math
import queue
import threading
from collections import OrderedDict

from assist_source import AssistBusy
from cache_store import CacheUnavailable
from plan_service import PlanProblem
from visitor_limits import AGREEMENTS, Refusal, VisitorLimits

NOT_STARTED = "not-started"
WAITING = "waiting"
DOWNLOADING = "downloading"
READY = "ready"
FAILED = "failed"

# ASSIST requests are spaced out anyway, so more workers would mostly sit in that queue.
WORKERS = 3
MAX_REMEMBERED = 1000

log = logging.getLogger(__name__)


class Download:
    """One university's agreement, and how getting it is going."""

    def __init__(self, state, message="", can_retry=False, charged_to=None):
        self.charged_to = charged_to
        self.state = state
        self.message = message
        self.can_retry = can_retry

    @property
    def active(self):
        return self.state in (WAITING, DOWNLOADING)

    @property
    def startable(self):
        return self.state == NOT_STARTED or (self.state == FAILED and self.can_retry)


class AgreementLoader:
    """Background downloads, one per college, year, university and major."""

    def __init__(self, service, limits=None, workers=WORKERS, max_remembered=MAX_REMEMBERED):
        self.service = service
        self.limits = limits or VisitorLimits()
        self.max_remembered = max_remembered
        self._downloads = OrderedDict()
        self._lock = threading.Lock()
        self._queue = queue.SimpleQueue()
        # Daemon threads, so stopping the server never waits for ASSIST.
        for number in range(workers):
            threading.Thread(target=self._work, daemon=True, name=f"agreement-loader-{number}").start()

    def start(self, college_id, year_id, targets, visitor=None):
        """
        Queue every agreement that isn't saved, on its way, or done, as far as
        the visitor's limits allow. One that failed is tried again. Returns at
        once, with the same answer as status(). visitor=None is not limited.
        """
        pairs = self.service.chosen_targets(targets)
        known = self._known(college_id, year_id, pairs)
        idle = [pair for pair in pairs if pair not in known or not known[pair].active]
        saved = self.service.saved_targets(college_id, year_id, idle)
        with self._lock:
            for pair in idle:
                key = (college_id, year_id, pair)
                current = self._downloads.get(key)
                if current is not known.get(pair):
                    continue  # another request started it a moment ago
                if pair in saved:
                    download = Download(READY)
                elif self._admit(visitor):
                    download = Download(WAITING, charged_to=visitor)
                else:
                    continue  # status() says why
                self._downloads[key] = download
                self._downloads.move_to_end(key)
                if download.active:
                    self._queue.put((key, download))
            self._forget_oldest()
        return self.status(college_id, year_id, pairs, visitor)

    def status(self, college_id, year_id, targets, visitor=None):
        """
        How each university is going, in the order asked. Never starts a
        download. One this visitor may not start yet reads as "failed", with
        the seconds until they may. Other visitors don't see that.
        """
        pairs = self.service.chosen_targets(targets)
        known = self._known(college_id, year_id, pairs)
        saved = self.service.saved_targets(college_id, year_id, [pair for pair in pairs if pair not in known])
        rows = []
        wanted = 0
        for pair in pairs:
            download = known.get(pair) or Download(READY if pair in saved else NOT_STARTED)
            refusal = None
            if download.startable:
                wanted += 1  # the third one refused has to wait until three fit
                refusal = self._refusal(visitor, wanted)
                if refusal:
                    download = Download(FAILED, refusal.message, can_retry=True)
            rows.append({
                "university_id": pair[0],
                "major_key": pair[1],
                "state": download.state,
                "message": download.message,
                "can_retry": download.can_retry,
                "retry_after": math.ceil(refusal.retry_after) if refusal else None,
            })
        return {"downloads": rows}

    def _admit(self, visitor):
        """Count one download against the visitor. False when they may not start it."""
        client = self.service.client
        if client.offline or visitor is None:
            return True  # nothing will be downloaded, or nobody to count it against
        if client.full_for():
            return False
        refusal = self.limits.take(AGREEMENTS, visitor)
        if refusal:
            log.info("Refused a new download: %s", refusal.message)
        return refusal is None

    def _refusal(self, visitor, count):
        client = self.service.client
        if client.offline or visitor is None:
            return None
        full_for = client.full_for()
        if full_for:
            return Refusal(AssistBusy.MESSAGE, full_for)
        return self.limits.refusal(AGREEMENTS, visitor, count)

    def _known(self, college_id, year_id, pairs):
        with self._lock:
            found = {pair: self._downloads.get((college_id, year_id, pair)) for pair in pairs}
        return {pair: download for pair, download in found.items() if download is not None}

    def _forget_oldest(self):
        extra = len(self._downloads) - self.max_remembered
        if extra <= 0:
            return
        finished = [key for key, download in self._downloads.items() if not download.active]
        for key in finished[:extra]:
            del self._downloads[key]

    def _work(self):
        while True:
            (college_id, year_id, pair), download = self._queue.get()
            download.state = DOWNLOADING
            try:
                self.service.agreement(college_id, year_id, pair)
            except Exception as error:
                log.warning("Could not get %r for college %s: %s", pair[1], college_id, error)
                if isinstance(error, AssistBusy) and download.charged_to:
                    # Our own cap stopped it, so it shouldn't cost the visitor anything.
                    self.limits.give_back(AGREEMENTS, download.charged_to)
                download.message, download.can_retry = self._explain(error)
                # Last, so nobody reads "failed" before the reason is there.
                download.state = FAILED
            else:
                download.state = READY
            download.charged_to = None  # a visitor is remembered only by their limits

    def _explain(self, error):
        """What to tell the student, and whether trying again could help."""
        if isinstance(error, PlanProblem):
            return error.message, False
        if isinstance(error, AssistBusy) or isinstance(error.__cause__, CacheUnavailable):
            return str(error), True
        if self.service.client.offline:
            return "It isn't saved yet, and new downloads are turned off for now.", False
        return "ASSIST didn't send it. It may be busy.", True
