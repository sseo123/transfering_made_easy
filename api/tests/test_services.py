"""
Tests for the replaceable API parts: pacer, cache, sources, saved-only
mode, and PlanService. None of them contact assist.org.
"""

import threading
import time
import unittest
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from helpers import load

from assist_api import AssistClient, AssistError
from assist_source import (
    SampleAssistSource,
    SavedOnlyAssistSource,
    agreement_path,
    sample_answers,
)
from cache_store import FileCacheStore, MemoryCacheStore
from plan_service import PlanProblem, PlanService
from request_pacer import RequestPacer
from settings import LIVE, SAMPLE, SAVED_ONLY, assist_mode
import seed_saved_cache


UCB_EECS = "77/114/to/79/Major/3c5d668a-ee5e-43b8-3f71-08dec89fcc4a"
UCLA_CS = "77/114/to/117/Major/f13f8917-da0d-4c54-5741-08dec02198ed"


def sample_client(delay_seconds=0):
    return AssistClient(
        offline=False,
        mode=SAMPLE,
        cache=MemoryCacheStore(),
        source=SampleAssistSource(delay_seconds=delay_seconds),
        pacer=RequestPacer(interval=0),
    )


class Settings(unittest.TestCase):
    def test_live_is_the_default(self):
        self.assertEqual(assist_mode({}), LIVE)
        self.assertEqual(assist_mode({"ASSIST_MODE": ""}), LIVE)
        self.assertEqual(assist_mode({"ASSIST_MODE": "live"}), LIVE)
        self.assertEqual(assist_mode({"ASSIST_MODE": "nope"}), LIVE)

    def test_saved_only_and_sample_modes(self):
        self.assertEqual(assist_mode({"ASSIST_MODE": "saved-only"}), SAVED_ONLY)
        self.assertEqual(assist_mode({"ASSIST_MODE": "offline"}), SAVED_ONLY)
        self.assertEqual(assist_mode({"ASSIST_MODE": "SAMPLE"}), SAMPLE)


class PacerSpacing(unittest.TestCase):
    def test_five_simultaneous_waits_are_spaced(self):
        interval = 0.05
        pacer = RequestPacer(interval=interval)
        starts = []
        ready = threading.Barrier(5)

        def worker():
            ready.wait()
            pacer.wait()
            starts.append(time.monotonic())

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        ordered = sorted(starts)
        gaps = [later - earlier for earlier, later in zip(ordered, ordered[1:])]
        self.assertEqual(len(ordered), 5)
        for gap in gaps:
            self.assertGreaterEqual(gap, interval * 0.8, gaps)


class LiveDefault(unittest.TestCase):
    def test_saved_only_mode_never_opens_the_network(self):
        with mock.patch.dict("os.environ", {"ASSIST_MODE": "saved-only"}, clear=False), \
                mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("network")), \
                mock.patch("urllib.request.build_opener", side_effect=AssertionError("network")):
            client = AssistClient(cache=MemoryCacheStore())
            self.assertTrue(client.offline)
            self.assertIsInstance(client.source, SavedOnlyAssistSource)
            with self.assertRaises(AssistError) as raised:
                client.institutions()
            self.assertIn("Saved-only mode", str(raised.exception))

    def test_default_client_uses_live_mode(self):
        with mock.patch.dict("os.environ", {}, clear=False):
            client = AssistClient(cache=MemoryCacheStore())
            self.assertFalse(client.offline)

    def test_saved_copy_is_served_without_a_source_fetch(self):
        cache = MemoryCacheStore()
        cache.save("institutions", [{"id": 1}])
        source = mock.Mock()
        source.fetch.side_effect = AssertionError("should not fetch")
        client = AssistClient(offline=True, cache=cache, source=source)
        self.assertEqual(client.institutions(), [{"id": 1}])
        source.fetch.assert_not_called()


class FileCache(unittest.TestCase):
    def test_seeded_fixture_files_use_the_existing_layout(self):
        with TemporaryDirectory() as folder:
            count, written = seed_saved_cache.seed(folder)
            self.assertGreaterEqual(count, 8)
            files = list(Path(written).glob("*.json"))
            self.assertEqual(len(files), count)
            saved = files[0].read_text(encoding="utf-8")
            self.assertIn('"question"', saved)
            self.assertIn('"answer"', saved)
            client = AssistClient(offline=True, cache=FileCacheStore(directory=folder))
            self.assertTrue(client.institutions())
            agreement = client.get_agreement(UCB_EECS)
            self.assertTrue(agreement)


class SampleSourceAndPlan(unittest.TestCase):
    def test_sample_source_can_delay(self):
        source = SampleAssistSource(delay_seconds=0.01)
        started = time.monotonic()
        answer = source.fetch("institutions")
        self.assertGreaterEqual(time.monotonic() - started, 0.01)
        self.assertEqual(answer[0]["id"], load("institutions.json")[0]["id"])

    def test_plan_service_builds_the_saved_dvc_plan(self):
        service = PlanService(sample_client())
        years = service.years()
        self.assertEqual(years["default_year_id"] in {row["id"] for row in years["years"]}, True)
        colleges = service.colleges()["colleges"]
        self.assertTrue(any(row["id"] == 114 for row in colleges))
        universities = service.universities(114, 77)["universities"]
        self.assertTrue(any(row["id"] == 79 for row in universities))
        majors = service.majors(114, 79, 77)["majors"]
        self.assertTrue(any(row["key"] == UCB_EECS for row in majors))

        plan = service.build(114, 77, [
            {"university_id": 79, "major_key": UCB_EECS},
            {"university_id": 117, "major_key": UCLA_CS},
        ])
        self.assertEqual(plan["college_id"], 114)
        self.assertEqual(plan["year_id"], 77)
        self.assertEqual([target["tag"] for target in plan["targets"]], ["UCB", "UCLA"])
        self.assertTrue(plan["cards"])

    def test_duplicate_university_is_rejected(self):
        service = PlanService(sample_client())
        with self.assertRaises(PlanProblem) as raised:
            service.build(114, 77, [
                {"university_id": 79, "major_key": UCB_EECS},
                {"university_id": 79, "major_key": UCB_EECS},
            ])
        self.assertIn("only once", raised.exception.message)

    def test_sample_answers_cover_the_agreement_path(self):
        answers = sample_answers()
        self.assertIn(agreement_path(UCB_EECS), answers)
        self.assertTrue(answers[agreement_path(UCB_EECS)]["isSuccessful"])


if __name__ == "__main__":
    unittest.main()
