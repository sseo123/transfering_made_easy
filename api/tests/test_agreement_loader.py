"""
Background downloads: AgreementLoader, its routes, and the sample settings
used to try them. None of these tests contact assist.org.
"""

import threading
import time
import unittest
from unittest import mock

import helpers  # noqa: F401  (puts the api folder on the path)

import server
from agreement_loader import AgreementLoader
from assist_api import AssistClient, AssistError
from assist_source import SampleAssistSource, agreement_path, sample_answers, source_for_mode
from cache_store import FileCacheStore, MemoryCacheStore, UnavailableCacheStore
from plan_service import PlanProblem, PlanService
from request_pacer import RequestPacer
from settings import SAMPLE, sample_delay_seconds

DVC, YEAR = 114, 77
UCB = (79, "77/114/to/79/Major/3c5d668a-ee5e-43b8-3f71-08dec89fcc4a")
UCSD = (7, "77/114/to/7/Major/d4c1e269-d2d0-4521-480c-08def1776a55")
UCLA = (117, "77/114/to/117/Major/f13f8917-da0d-4c54-5741-08dec02198ed")


class HeldSource(SampleAssistSource):
    """Sample answers. Agreements wait for `release`, and fail while in `broken`."""

    def __init__(self, held=False):
        super().__init__()
        self.release = threading.Event()
        self.broken = set()
        self.asked = []
        if not held:
            self.release.set()

    def fetch(self, path):
        self.asked.append(path)
        if path.startswith("articulation"):
            self.release.wait(5)
        if path in self.broken:
            raise AssistError(f"ASSIST answered with error 500 for: {path}")
        return super().fetch(path)


def make_loader(source=None, cache=None, offline=False, **options):
    client = AssistClient(
        mode=SAMPLE, offline=offline, source=source or HeldSource(),
        cache=cache or MemoryCacheStore(), pacer=RequestPacer(interval=0),
    )
    return AgreementLoader(PlanService(client), **options)


def states(answer):
    return [row["state"] for row in answer["downloads"]]


class LoaderCase(unittest.TestCase):
    def wait_for(self, loader, pairs, expected):
        deadline = time.monotonic() + 5
        while states(loader.status(DVC, YEAR, pairs)) != expected:
            if time.monotonic() > deadline:
                self.fail(f"Never reached {expected}: {loader.status(DVC, YEAR, pairs)}")
            time.sleep(0.005)
        return loader.status(DVC, YEAR, pairs)["downloads"]


class BackgroundDownloads(LoaderCase):
    def test_start_returns_at_once_and_each_school_moves_on_its_own(self):
        source = HeldSource(held=True)
        loader = make_loader(source, workers=1)
        self.assertEqual(states(loader.status(DVC, YEAR, [UCB, UCLA])), ["not-started", "not-started"])
        self.assertEqual(source.asked, [], "asking for the status never downloads")

        loader.start(DVC, YEAR, [UCB, UCLA])
        self.wait_for(loader, [UCB, UCLA], ["downloading", "waiting"])
        source.release.set()
        self.wait_for(loader, [UCB, UCLA], ["ready", "ready"])

    def test_the_plan_has_nothing_left_to_download(self):
        source = HeldSource()
        loader = make_loader(source)
        loader.start(DVC, YEAR, [UCB, UCLA])
        self.wait_for(loader, [UCB, UCLA], ["ready", "ready"])
        asked = list(source.asked)
        plan = loader.service.build(DVC, YEAR, [UCB, UCLA])
        self.assertEqual([target["tag"] for target in plan["targets"]], ["UCB", "UCLA"])
        self.assertEqual(source.asked, asked)

    def test_asking_twice_downloads_once(self):
        source = HeldSource(held=True)
        loader = make_loader(source)
        for _ in range(5):
            loader.start(DVC, YEAR, [UCB])
        source.release.set()
        self.wait_for(loader, [UCB], ["ready"])
        loader.start(DVC, YEAR, [UCB])
        self.assertEqual(source.asked.count(agreement_path(UCB[1])), 1)

    def test_saved_agreements_are_ready_without_a_download(self):
        cache = MemoryCacheStore()
        for path, answer in sample_answers().items():
            cache.save(path, answer)
        source = HeldSource()
        for loader in (make_loader(source, cache), make_loader(source, cache, offline=True)):
            self.assertEqual(states(loader.status(DVC, YEAR, [UCB])), ["ready"])
            self.assertEqual(states(loader.start(DVC, YEAR, [UCB, UCLA])), ["ready", "ready"])
        self.assertEqual(source.asked, [])

    def test_a_restart_reads_as_not_started(self):
        source = HeldSource(held=True)
        cache = MemoryCacheStore()
        make_loader(source, cache).start(DVC, YEAR, [UCB])
        self.assertEqual(states(make_loader(source, cache).status(DVC, YEAR, [UCB])), ["not-started"])
        source.release.set()

    def test_old_results_are_forgotten_but_never_active_ones(self):
        source = HeldSource(held=True)
        loader = make_loader(source, workers=1, max_remembered=1)
        loader.start(DVC, YEAR, [UCB, UCLA])
        self.assertEqual(len(loader._downloads), 2)
        source.release.set()
        self.wait_for(loader, [UCB, UCLA], ["ready", "ready"])
        loader.start(DVC, YEAR, [UCSD])
        self.assertEqual(len(loader._downloads), 1)
        self.assertEqual(states(loader.status(DVC, YEAR, [UCB])), ["ready"], "the cache still knows")


class Failures(LoaderCase):
    def test_one_failure_leaves_the_others_and_can_be_retried(self):
        source = HeldSource()
        source.broken.add(agreement_path(UCB[1]))
        loader = make_loader(source)
        with self.assertLogs("agreement_loader", "WARNING"):
            loader.start(DVC, YEAR, [UCB, UCLA])
            failed, _ = self.wait_for(loader, [UCB, UCLA], ["failed", "ready"])
        self.assertTrue(failed["can_retry"])
        self.assertNotIn("Agreements?Key", failed["message"])

        source.broken.clear()
        loader.start(DVC, YEAR, [UCB])
        (fixed,) = self.wait_for(loader, [UCB], ["ready"])
        self.assertEqual(fixed["message"], "")

    def test_reasons_that_a_retry_cannot_fix(self):
        wrong_major = (79, "77/114/to/79/Major/not-a-major")
        for loader, pair, expected in (
            (make_loader(), wrong_major, "not on the 2026-2027 agreement"),
            (make_loader(offline=True), UCB, "new downloads are turned off"),
        ):
            with self.assertLogs("agreement_loader", "WARNING"):
                loader.start(DVC, YEAR, [pair])
                (failed,) = self.wait_for(loader, [pair], ["failed"])
            self.assertIn(expected, failed["message"])
            self.assertFalse(failed["can_retry"])

    def test_cache_down_is_an_error_and_starts_nothing(self):
        source = HeldSource()
        loader = make_loader(source, UnavailableCacheStore())
        with self.assertRaises(AssistError):
            loader.start(DVC, YEAR, [UCB])
        self.assertEqual(source.asked, [])


class Routes(LoaderCase):
    def test_start_then_status(self):
        loader = make_loader()
        body = server.PlanIn(
            college_id=DVC, year_id=YEAR, targets=[{"university_id": UCB[0], "major_key": UCB[1]}]
        )
        request = mock.Mock()
        request.state.visitor = loader.limits.visitor("cookie", "203.0.113.5")
        with mock.patch.object(server, "loader", return_value=loader):
            self.assertEqual(server.start_downloads(body, request)["downloads"][0]["university_id"], 79)
            self.wait_for(loader, [UCB], ["ready"])
            answer = server.downloads(request, DVC, YEAR, [f"{UCB[0]}:{UCB[1]}"])
        self.assertEqual(answer["downloads"], [
            {
                "university_id": 79, "major_key": UCB[1], "state": "ready",
                "message": "", "can_retry": False, "retry_after": None,
            },
        ])

    def test_badly_written_targets_are_refused(self):
        for value in ("79", ":key", "seven:key", "79:"):
            with self.assertRaises(PlanProblem):
                server.read_target(value)


class SampleSettings(unittest.TestCase):
    def test_delay_setting(self):
        self.assertEqual(sample_delay_seconds({}), 0)
        self.assertEqual(sample_delay_seconds({"ASSIST_SAMPLE_DELAY": "1.5"}), 1.5)
        self.assertEqual(sample_delay_seconds({"ASSIST_SAMPLE_DELAY": "soon"}), 0)
        with mock.patch.dict("os.environ", {"ASSIST_SAMPLE_DELAY": "2"}):
            self.assertEqual(source_for_mode(SAMPLE).delay_seconds, 2)

    def test_sample_answers_stay_out_of_the_real_cache(self):
        self.assertIsInstance(AssistClient(mode=SAMPLE).cache, MemoryCacheStore)
        self.assertIsInstance(AssistClient(mode=SAMPLE, offline=True).cache, FileCacheStore)


if __name__ == "__main__":
    unittest.main()
