"""
assist_api.py  --  STEP 1 of 4: fetch the raw data from ASSIST.

WHAT THIS FILE DOES (plain English)
-----------------------------------
When you open an agreement on assist.org, your browser quietly asks ASSIST's
server for the data and gets it back as JSON (structured text). This file asks
the server the exact same questions the website does, so we get the same data
without reading the web page itself.

It knows how to ask five questions:

    1. institutions()        "What schools exist?"            (names + id numbers)
    2. academic_years()      "What academic years exist?"     (2026-2027 = id 77)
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
* Rate limiting: it waits at least 1.5 seconds between real requests.
* Backing off: if ASSIST says "too many requests" (error 429), it waits and
  tries again a couple of times instead of hammering the server. (ASSIST
  starts refusing after roughly 50 agreements in a row; a normal run of this
  tool fetches about 10 small things.)

HOW ASSIST LETS US IN
---------------------
ASSIST gives every visitor of its home page a small "token" (in a cookie) and
expects that token to be sent back with each data request. That is all the
`_start_session` function does: visit the home page once, keep the token.
There is no login and no password involved; this is public data.
"""

import hashlib
import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://assist.org"

# How we introduce ourselves to ASSIST's server.
USER_AGENT = "assist-transfer-planner/0.1 (personal course-planning tool)"

# Saved answers live next to this file, in a folder called ".cache".
CACHE_DIR = Path(__file__).resolve().parent / ".cache"

# A saved answer older than this is fetched again.
CACHE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60

# Minimum pause between two real requests to ASSIST.
SECONDS_BETWEEN_REQUESTS = 1.5

# Give up on a request that takes longer than this.
TIMEOUT_SECONDS = 30

# If ASSIST says "too many requests", wait this long before each retry.
# Two entries = two retries, then we give up and tell the user.
RATE_LIMIT_WAITS_SECONDS = [30, 60]


class AssistError(Exception):
    """Raised when ASSIST cannot give us what we asked for."""


class AssistClient:
    """Talks to ASSIST. Create one and reuse it for all questions."""

    def __init__(self, use_cache=True, refresh=False, offline=False, verbose=False):
        """
        use_cache: read/write saved answers in the .cache folder.
        refresh:   ignore saved answers and ask ASSIST again (still saves).
        offline:   never contact ASSIST; only use saved answers (any age).
        verbose:   print a line for every question asked.
        """
        self.use_cache = use_cache
        self.refresh = refresh and not offline
        self.offline = offline
        self.verbose = verbose
        self._opener = None          # the "browser tab" we keep open
        self._token = None           # the visitor token ASSIST gave us
        self._last_request_time = 0  # used for rate limiting

    # ------------------------------------------------------------------
    # The four questions
    # ------------------------------------------------------------------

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
        answer = self._get(f"institutions/{sending_id}/agreements")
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
        query = urllib.parse.urlencode({
            "receivingInstitutionId": receiving_id,
            "sendingInstitutionId": sending_id,
            "academicYearId": year_id,
            "categoryCode": "major",
        })
        answer = self._get("agreements?" + query)
        return answer.get("reports", [])

    def get_agreement(self, key):
        """
        The full agreement for one major. `key` comes from list_majors().

        Returns the "result" part of ASSIST's answer. Note: several fields
        inside it (templateAssets, articulations, ...) are JSON *stored as
        text*; agreement_parser.py unpacks them.
        """
        answer = self._get("articulation/Agreements?Key=" + key)
        if not answer.get("isSuccessful") or not answer.get("result"):
            raise AssistError(f"ASSIST has no agreement for key {key}")
        return answer["result"]

    # ------------------------------------------------------------------
    # Plumbing: cache, rate limit, session token
    # ------------------------------------------------------------------

    def _cache_path(self, path):
        """Where the saved answer for this question lives."""
        digest = hashlib.sha256(path.encode("utf-8")).hexdigest()[:24]
        return CACHE_DIR / f"{digest}.json"

    def _read_cache(self, path):
        if not self.use_cache or self.refresh:
            return None
        file = self._cache_path(path)
        if not file.exists():
            return None
        too_old = time.time() - file.stat().st_mtime > CACHE_MAX_AGE_SECONDS
        if too_old and not self.offline:
            return None
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None  # unreadable saved copy: just fetch again
        # Guard against the (tiny) chance two questions share a file name.
        if saved.get("question") != path:
            return None
        return saved.get("answer")

    def _write_cache(self, path, answer):
        if not self.use_cache:
            return
        CACHE_DIR.mkdir(exist_ok=True)
        saved = {"question": path, "saved_at": time.time(), "answer": answer}
        self._cache_path(path).write_text(json.dumps(saved), encoding="utf-8")

    def _wait_politely(self):
        elapsed = time.time() - self._last_request_time
        if elapsed < SECONDS_BETWEEN_REQUESTS:
            time.sleep(SECONDS_BETWEEN_REQUESTS - elapsed)
        self._last_request_time = time.time()

    @staticmethod
    def _seconds_to_wait(error, attempt):
        """How long to pause after a 'too many requests' answer."""
        ours = RATE_LIMIT_WAITS_SECONDS[attempt]
        try:
            # ASSIST may say how long to wait; never wait less than our own
            # default, and never more than 5 minutes.
            theirs = int(error.headers.get("Retry-After", ""))
        except (TypeError, ValueError):
            return ours
        return max(ours, min(theirs, 300))

    def _start_session(self):
        """Visit the home page once to receive the visitor token."""
        jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )
        self._opener.addheaders = [("User-Agent", USER_AGENT)]
        self._wait_politely()
        try:
            with self._opener.open(BASE_URL + "/", timeout=TIMEOUT_SECONDS) as r:
                r.read()
        except (urllib.error.URLError, OSError) as error:
            raise AssistError(f"Could not reach assist.org: {error}") from error
        cookies = {cookie.name: cookie.value for cookie in jar}
        self._token = cookies.get("X-XSRF-TOKEN")
        if not self._token:
            raise AssistError(
                "ASSIST did not hand out its usual visitor token. "
                "The website may have changed how it works."
            )

    def _get(self, path, _new_token_tried=False, _rate_limit_tries=0):
        """Ask ASSIST one question (or read the saved answer)."""
        cached = self._read_cache(path)
        if cached is not None:
            if self.verbose:
                print(f"  [saved copy] {path}", file=sys.stderr)
            return cached

        if self.offline:
            raise AssistError(
                "Offline mode: there is no saved copy of this ASSIST data yet. "
                f"Run once without --offline to download it. ({path})"
            )

        if self._opener is None:
            self._start_session()

        request = urllib.request.Request(
            f"{BASE_URL}/api/{path}",
            headers={"X-XSRF-TOKEN": self._token, "Accept": "application/json"},
        )
        self._wait_politely()
        if self.verbose:
            print(f"  [asking ASSIST] {path}", file=sys.stderr)
        try:
            with self._opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            # 400 usually means our visitor token expired: get a new one and
            # try exactly once more.
            if error.code == 400 and not _new_token_tried:
                self._opener = None
                self._start_session()
                return self._get(path, True, _rate_limit_tries)
            # 429 means "too many requests": wait, then try again (twice max).
            if error.code == 429:
                if _rate_limit_tries < len(RATE_LIMIT_WAITS_SECONDS):
                    wait = self._seconds_to_wait(error, _rate_limit_tries)
                    print(
                        f"ASSIST asked us to slow down. Waiting {wait} seconds...",
                        file=sys.stderr,
                    )
                    time.sleep(wait)
                    return self._get(path, _new_token_tried, _rate_limit_tries + 1)
                raise AssistError(
                    "ASSIST is temporarily refusing requests (too many in a "
                    "short time). Wait a few minutes and run again; everything "
                    "downloaded so far is saved and will not be fetched twice."
                ) from error
            raise AssistError(
                f"ASSIST answered with error {error.code} for: {path}"
            ) from error
        except (urllib.error.URLError, OSError) as error:
            raise AssistError(f"Could not reach assist.org: {error}") from error

        try:
            answer = json.loads(body)
        except ValueError as error:
            raise AssistError(f"ASSIST sent something unreadable for: {path}") from error

        self._write_cache(path, answer)
        return answer


# ----------------------------------------------------------------------
# Small helpers for looking things up by name
# ----------------------------------------------------------------------

def institution_names(institution):
    """All names a school has gone by (schools get renamed over the years)."""
    return [n.get("name", "") for n in institution.get("names", [])]


def current_name(institution):
    """The school's most recent name."""
    names = institution.get("names", [])
    if not names:
        return f"Institution {institution.get('id')}"
    return max(names, key=lambda n: n.get("fromYear") or 0).get("name", "")
