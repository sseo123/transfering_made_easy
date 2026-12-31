"""
assist_source.py  --  fetch one ASSIST answer.

AssistSource is the swap point:

* WebsiteAssistSource  talks to assist.org, the way the site itself does
* SavedOnlyAssistSource never contacts ASSIST; a cache miss is an error
* SampleAssistSource    serves the test fixtures, with an optional delay
* OfficialApiAssistSource  reserved for a later official API key
"""

import http.cookiejar
import json
import logging
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from request_pacer import RequestCapReached, shared_pacer
from settings import sample_delay_seconds

BASE_URL = "https://assist.org"
USER_AGENT = "assist-transfer-planner/0.1 (personal course-planning tool)"
TIMEOUT_SECONDS = 30
RATE_LIMIT_WAITS_SECONDS = [30, 60]

FIXTURES_DIR = Path(__file__).resolve().parent / "tests" / "fixtures"

# DVC on ASSIST. The checked-in fixtures are DVC 2026-2027 agreements.
DVC_SENDING_ID = 114
FIXTURE_YEAR_ID = 77
FIXTURE_MAJORS = {79: "ucb", 117: "ucla", 7: "ucsd", 89: "ucd"}
FIXTURE_AGREEMENTS = (
    "dvc_to_ucb_eecs",
    "dvc_to_ucla_cs",
    "dvc_to_ucsd_cs",
    "dvc_to_ucd_cse",
)


log = logging.getLogger(__name__)


class AssistError(Exception):
    """Raised when ASSIST cannot give us what we asked for."""


class AssistBusy(AssistError):
    """We chose not to ask: the whole site has used up its ASSIST requests for now."""

    MESSAGE = "We can only ask ASSIST for so much at a time, and we've reached that limit for now."

    def __init__(self, retry_after):
        super().__init__(self.MESSAGE)
        self.retry_after = retry_after


def majors_path(year_id, sending_id, receiving_id):
    """ASSIST path for the major list. Order matches AssistClient.list_majors."""
    query = urllib.parse.urlencode({
        "receivingInstitutionId": receiving_id,
        "sendingInstitutionId": sending_id,
        "academicYearId": year_id,
        "categoryCode": "major",
    })
    return "agreements?" + query


def agreement_path(key):
    return "articulation/Agreements?Key=" + key


def partner_years_path(sending_id):
    return f"institutions/{sending_id}/agreements"


class AssistSource:
    """Fetch one ASSIST answer for this API path."""

    pacer = None

    def fetch(self, path):
        raise NotImplementedError

    def _take_turn(self):
        """Every request goes through here first, so none can miss the spacing or the cap."""
        if self.pacer is None:
            return
        try:
            self.pacer.wait()
        except RequestCapReached as error:
            raise AssistBusy(error.retry_after) from error


class SavedOnlyAssistSource(AssistSource):
    """Never contacts ASSIST. AssistClient should already have tried the cache."""

    def fetch(self, path):
        raise AssistError(
            "Saved-only mode: there is no saved copy of this ASSIST data. "
            "The API does not contact assist.org until downloads are turned on. "
            f"({path})"
        )


class OfficialApiAssistSource(AssistSource):
    """Placeholder for the official ASSIST API. Only this class should change later."""

    def fetch(self, path):
        raise AssistError(
            "The official ASSIST API is not wired up yet. "
            "Keep saved-only mode, or use the website source after permission."
        )


class SampleAssistSource(AssistSource):
    """
    Serve the checked-in fixtures. delay_seconds imitates a slow download,
    and a pacer makes them count against the whole-site cap like real ones.
    """

    def __init__(self, fixtures_dir=None, delay_seconds=0, answers=None, pacer=None):
        self.pacer = pacer
        self.fixtures_dir = Path(fixtures_dir) if fixtures_dir else FIXTURES_DIR
        self.delay_seconds = delay_seconds
        self._answers = answers if answers is not None else sample_answers(self.fixtures_dir)

    def fetch(self, path):
        self._take_turn()
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        if path not in self._answers:
            raise AssistError(f"Sample data has no saved answer for: {path}")
        return self._answers[path]


def _read_fixture(folder, name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def sample_answers(fixtures_dir=None):
    """Map each fixture onto the ASSIST path AssistClient would ask for."""
    folder = Path(fixtures_dir) if fixtures_dir else FIXTURES_DIR
    answers = {
        "institutions": _read_fixture(folder, "institutions.json"),
        "AcademicYears": _read_fixture(folder, "academic_years.json"),
        partner_years_path(DVC_SENDING_ID): _read_fixture(folder, "dvc_partner_years.json"),
    }
    for receiving_id, short in FIXTURE_MAJORS.items():
        answers[majors_path(FIXTURE_YEAR_ID, DVC_SENDING_ID, receiving_id)] = _read_fixture(
            folder, f"dvc_majors_{short}.json"
        )
    for name in FIXTURE_AGREEMENTS:
        saved = _read_fixture(folder, f"{name}.json")
        answers[agreement_path(saved["key"])] = {
            "isSuccessful": True,
            "result": saved["result"],
        }
    return answers


class WebsiteAssistSource(AssistSource):
    """Ask assist.org. Session token, 1.5s pacing, and 429 backoff live here."""

    def __init__(self, pacer=None, verbose=False, opener=None):
        self.pacer = pacer or shared_pacer()
        self.verbose = verbose
        self._opener = opener
        self._token = None
        self._lock = threading.Lock()

    def fetch(self, path):
        return self._fetch(path, new_token_tried=False, rate_limit_tries=0)

    def _fetch(self, path, new_token_tried, rate_limit_tries):
        with self._lock:
            if self._opener is None or not self._token:
                self._start_session()
            token = self._token
            opener = self._opener

        request = urllib.request.Request(
            f"{BASE_URL}/api/{path}",
            headers={"X-XSRF-TOKEN": token, "Accept": "application/json"},
        )
        self._take_turn()
        if self.verbose:
            print(f"  [asking ASSIST] {path}", file=sys.stderr)
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            if error.code == 400 and not new_token_tried:
                with self._lock:
                    self._opener = None
                    self._token = None
                return self._fetch(path, True, rate_limit_tries)
            if error.code == 429:
                if rate_limit_tries < len(RATE_LIMIT_WAITS_SECONDS):
                    wait = self._seconds_to_wait(error, rate_limit_tries)
                    log.warning("ASSIST asked us to slow down (429). Waiting %s seconds...", wait)
                    time.sleep(wait)
                    return self._fetch(path, new_token_tried, rate_limit_tries + 1)
                log.error("ASSIST kept refusing (429), so we gave up on: %s", path)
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
            return json.loads(body)
        except ValueError as error:
            raise AssistError(f"ASSIST sent something unreadable for: {path}") from error

    def _start_session(self):
        """Visit the home page once to receive the visitor token."""
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar)
        )
        opener.addheaders = [("User-Agent", USER_AGENT)]
        self._take_turn()
        try:
            with opener.open(BASE_URL + "/", timeout=TIMEOUT_SECONDS) as response:
                response.read()
        except (urllib.error.URLError, OSError) as error:
            raise AssistError(f"Could not reach assist.org: {error}") from error
        cookies = {cookie.name: cookie.value for cookie in jar}
        token = cookies.get("X-XSRF-TOKEN")
        if not token:
            raise AssistError(
                "ASSIST did not hand out its usual visitor token. "
                "The website may have changed how it works."
            )
        self._opener = opener
        self._token = token

    @staticmethod
    def _seconds_to_wait(error, attempt):
        ours = RATE_LIMIT_WAITS_SECONDS[attempt]
        try:
            theirs = int(error.headers.get("Retry-After", ""))
        except (TypeError, ValueError):
            return ours
        return max(ours, min(theirs, 300))


def source_for_mode(mode, verbose=False, pacer=None):
    """Build the AssistSource that matches ASSIST_MODE, or saved-only."""
    if mode == "live":
        return WebsiteAssistSource(pacer=pacer or shared_pacer(), verbose=verbose)
    if mode == "sample":
        return SampleAssistSource(delay_seconds=sample_delay_seconds(), pacer=pacer)
    return SavedOnlyAssistSource()
