"""
Limits and the shared secret: VisitorLimits, the whole-site cap, FrontDoor,
and the routes behind them over real HTTP. None of these contact assist.org.
"""

import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

import uvicorn

import helpers  # noqa: F401  (puts the api folder on the path)

import server
import settings
from agreement_loader import AgreementLoader
from assist_api import AssistBusy, AssistClient
from assist_source import SampleAssistSource, agreement_path, majors_path, partner_years_path, sample_answers
from cache_store import MemoryCacheStore
from front_door import ADDRESS_HEADER, SECRET_HEADER, VISITOR_HEADER
from plan_service import PlanProblem, PlanService
from request_pacer import RequestCapReached, RequestPacer
from settings import SAMPLE, Limit
from visitor_limits import AGREEMENTS, REQUESTS, Rule, Visitor, VisitorLimits, network_of

DVC, YEAR = 114, 77
UCB = (79, "77/114/to/79/Major/3c5d668a-ee5e-43b8-3f71-08dec89fcc4a")
UCLA = (117, "77/114/to/117/Major/f13f8917-da0d-4c54-5741-08dec02198ed")
LISTS = {"institutions", "AcademicYears", partner_years_path(DVC)}
SECRET = "only-for-these-tests-0123456789abcdef"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def rules(per_visitor=(2, 60), per_network=(3, 60)):
    pair = Visitor(Rule(Limit(*per_visitor), "Visitor limit."), Rule(Limit(*per_network), "Network limit."))
    return {AGREEMENTS: pair, REQUESTS: pair}


def many_majors(count):
    """Sample answers where Berkeley offers `count` more majors, all copies of EECS."""
    answers = sample_answers()
    listed = majors_path(YEAR, DVC, UCB[0])
    keys = [f"77/114/to/79/Major/copy-{number}" for number in range(count)]
    answers[listed] = {
        **answers[listed],
        "reports": answers[listed]["reports"] + [{"label": key, "key": key} for key in keys],
    }
    for key in keys:
        answers[agreement_path(key)] = answers[agreement_path(UCB[1])]
    return answers, [(UCB[0], key) for key in keys]


def make_loader(answers=None, saved=LISTS, limits=None, cap=Limit(100, 60), clock=None, delay=0):
    answers = answers or sample_answers()
    cache = MemoryCacheStore()
    for path in saved:
        cache.save(path, answers[path])
    pacer = RequestPacer(interval=0, cap=cap, clock=clock)
    source = SampleAssistSource(answers=answers, pacer=pacer, delay_seconds=delay)
    client = AssistClient(mode=SAMPLE, source=source, cache=cache, pacer=pacer)
    return AgreementLoader(PlanService(client), limits or VisitorLimits())


def finish(loader, pairs, visitor=None):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        rows = loader.status(DVC, YEAR, pairs, visitor)["downloads"]
        if all(row["state"] in ("ready", "failed", "not-started") for row in rows):
            return rows
        time.sleep(0.005)
    raise AssertionError(rows)


class Counting(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.limits = VisitorLimits(rules(), clock=self.clock)
        self.anna = self.limits.visitor("anna", "203.0.113.5")

    def test_visitor_limit_says_when_there_is_room_again(self):
        self.assertIsNone(self.limits.take(AGREEMENTS, self.anna))
        self.clock.now += 20
        self.assertIsNone(self.limits.take(AGREEMENTS, self.anna))
        refused = self.limits.take(AGREEMENTS, self.anna)
        self.assertEqual(refused, ("Visitor limit.", 40))
        self.assertEqual(self.limits.refusal(AGREEMENTS, self.anna, count=2).retry_after, 60)
        self.clock.now += 40
        self.assertIsNone(self.limits.take(AGREEMENTS, self.anna))

    def test_new_cookies_do_not_reset_the_network(self):
        for number in range(3):
            fresh = self.limits.visitor(f"cookie-{number}", "203.0.113.5")
            self.assertIsNone(self.limits.take(AGREEMENTS, fresh))
        self.assertEqual(self.limits.take(AGREEMENTS, self.anna).message, "Network limit.")
        elsewhere = self.limits.visitor("cookie-0", "198.51.100.7")
        self.assertIsNone(self.limits.take(AGREEMENTS, elsewhere))

    def test_a_refusal_uses_nothing_up(self):
        for _ in range(9):
            self.limits.take(AGREEMENTS, self.anna)
        other = self.limits.visitor("ben", "203.0.113.5")
        self.assertIsNone(self.limits.take(AGREEMENTS, other), "refusals left the network's third one")

    def test_kinds_are_counted_apart(self):
        for _ in range(3):
            self.limits.take(REQUESTS, self.anna)
        self.assertIsNone(self.limits.take(AGREEMENTS, self.anna))

    def test_simultaneous_requests_cannot_slip_past(self):
        limits = VisitorLimits(rules((10, 60), (1000, 60)))
        visitor = limits.visitor("anna", "203.0.113.5")
        ready = threading.Barrier(50)
        allowed = []

        def ask():
            ready.wait()
            if limits.take(AGREEMENTS, visitor) is None:
                allowed.append(1)

        threads = [threading.Thread(target=ask) for _ in range(50)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(allowed), 10)

    def test_nothing_readable_is_kept_and_it_goes_when_its_time_is_up(self):
        self.limits.take(AGREEMENTS, self.anna)
        kept = repr(self.limits._windows) + repr(self.anna)
        self.assertNotIn("anna", kept)
        self.assertNotIn("203.0.113", kept)
        self.assertNotEqual(self.anna, VisitorLimits().visitor("anna", "203.0.113.5"), "each process has its own key")
        self.clock.now += 60
        self.limits.forget_old()
        self.assertEqual(self.limits._windows, {})

    def test_networks(self):
        self.assertEqual(network_of("2001:db8:1:2::1"), network_of("2001:db8:1:2:ffff::9"))
        self.assertNotEqual(network_of("2001:db8:1:2::1"), network_of("2001:db8:1:3::1"))
        self.assertEqual(network_of("::ffff:203.0.113.5"), network_of(" 203.0.113.5 "))
        for unusable in (None, "", "203.0.113.5, 10.0.0.1", "nonsense"):
            self.assertEqual(network_of(unusable), "unknown")


class WholeSiteCap(unittest.TestCase):
    def test_pacer_refuses_past_the_cap_then_recovers(self):
        clock = Clock()
        pacer = RequestPacer(interval=1, clock=clock, sleeper=lambda _: None, cap=Limit(3, 60))
        for _ in range(3):
            pacer.wait()
        with self.assertLogs("request_pacer", "WARNING") as logs:
            for _ in range(5):
                with self.assertRaises(RequestCapReached) as raised:
                    pacer.wait()
        self.assertEqual(len(logs.output), 1, "one line, however many are refused")
        self.assertEqual(raised.exception.retry_after, 60)
        self.assertEqual(pacer.usage()["used"], 3)
        clock.now += 60
        self.assertEqual(pacer.full_for(), 0)
        pacer.wait()

    def test_simultaneous_requests_stay_under_the_cap(self):
        pacer = RequestPacer(interval=0, cap=Limit(40, 60))
        outcomes = []

        def ask():
            try:
                pacer.wait()
                outcomes.append("sent")
            except RequestCapReached:
                outcomes.append("refused")

        threads = [threading.Thread(target=ask) for _ in range(100)]
        with self.assertLogs("request_pacer", "WARNING"):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(outcomes.count("sent"), 40)

    def test_an_old_copy_is_still_served_at_the_cap(self):
        clock = Clock()
        cache = MemoryCacheStore(max_age_seconds=10, clock=clock)
        cache.save("institutions", ["old"])
        clock.now += 100
        source = mock.Mock()
        source.fetch.side_effect = AssistBusy(60)
        client = AssistClient(mode=settings.LIVE, source=source, cache=cache)
        self.assertEqual(client.institutions(), ["old"])


class LimitedDownloads(unittest.TestCase):
    def start(self, loader, pairs, visitor):
        loader.start(DVC, YEAR, pairs, visitor)
        return finish(loader, pairs, visitor)

    def test_only_new_downloads_count(self):
        answers, copies = many_majors(3)
        limits = VisitorLimits(rules())
        loader = make_loader(answers, limits=limits)
        anna = limits.visitor("anna", "203.0.113.5")
        ben = limits.visitor("ben", "198.51.100.7")
        for pair in copies[:2]:
            for _ in range(4):
                self.assertEqual(self.start(loader, [pair], anna)[0]["state"], "ready")

        (refused,) = self.start(loader, copies[2:], anna)
        self.assertEqual((refused["state"], refused["message"]), ("failed", "Visitor limit."))
        self.assertTrue(refused["can_retry"])
        self.assertTrue(0 < refused["retry_after"] <= 60)

        self.assertEqual(self.start(loader, [copies[0]], anna)[0]["state"], "ready", "saved ones still open")
        (seen_by_ben,) = loader.status(DVC, YEAR, copies[2:], ben)["downloads"]
        self.assertEqual(seen_by_ben["state"], "not-started", "one visitor's limit isn't another's")
        self.start(loader, copies[2:], ben)
        self.assertEqual(self.start(loader, copies[2:], anna)[0]["state"], "ready", "Ben's download is shared")

    def test_a_finished_download_forgets_who_asked(self):
        limits = VisitorLimits()
        loader = make_loader(limits=limits)
        self.start(loader, [UCB], limits.visitor("anna", "203.0.113.5"))
        deadline = time.monotonic() + 5
        while any(download.charged_to for download in loader._downloads.values()):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.005)

    def test_a_saved_copy_that_disappears_is_downloaded_again(self):
        loader = make_loader()
        anna = loader.limits.visitor("anna", "203.0.113.5")
        self.start(loader, [UCB], anna)
        del loader.service.client.cache._rows[agreement_path(UCB[1])]
        self.start(loader, [UCB], anna)
        loader.service.require_saved(DVC, YEAR, [UCB])

    def test_part_of_a_plan_goes_ahead(self):
        limits = VisitorLimits(rules(per_visitor=(1, 60)))
        loader = make_loader(limits=limits)
        rows = self.start(loader, [UCB, UCLA], limits.visitor("anna", "203.0.113.5"))
        self.assertEqual([row["state"] for row in rows], ["ready", "failed"])

    def test_the_same_download_asked_for_twice_at_once_counts_once(self):
        limits = VisitorLimits(rules())
        loader = make_loader(limits=limits, delay=0.02)
        anna = limits.visitor("anna", "203.0.113.5")
        threads = [threading.Thread(target=loader.start, args=(DVC, YEAR, [UCB], anna)) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        finish(loader, [UCB], anna)
        self.assertIsNone(limits.refusal(AGREEMENTS, anna), "one of two used")

    def test_the_site_cap_costs_the_visitor_nothing(self):
        clock = Clock()
        limits = VisitorLimits(rules(per_visitor=(1, 60)), clock=clock)
        loader = make_loader(limits=limits, cap=Limit(1, 60), clock=clock)
        anna = limits.visitor("anna", "203.0.113.5")
        with self.assertLogs(level="WARNING"):
            (row,) = self.start(loader, [UCB], anna)  # the major list fits, the agreement doesn't
        self.assertEqual((row["state"], row["message"]), ("failed", AssistBusy.MESSAGE))
        self.assertEqual(row["retry_after"], 60)
        self.assertIsNone(limits.refusal(AGREEMENTS, anna))
        self.start(loader, [UCB], anna)
        self.assertIsNone(limits.refusal(AGREEMENTS, anna), "nor does asking again while it is full")
        clock.now += 60
        self.assertEqual(self.start(loader, [UCB], anna)[0]["state"], "ready")

    def test_saved_only_mode_counts_nothing(self):
        limits = VisitorLimits(rules())
        client = AssistClient(mode=SAMPLE, offline=True, cache=make_loader().service.client.cache)
        loader = AgreementLoader(PlanService(client), limits)
        anna = limits.visitor("anna", "203.0.113.5")
        with self.assertLogs("agreement_loader", "WARNING"):
            for _ in range(5):
                (row,) = self.start(loader, [UCB], anna)
        self.assertIn("turned off", row["message"])
        self.assertEqual(limits._windows, {})

    def test_five_universities_at_most(self):
        loader = make_loader()
        six = [(number, "key") for number in range(1, settings.MAX_UNIVERSITIES + 2)]
        for ask in (loader.start, loader.status, loader.service.build, loader.service.require_saved):
            with self.assertRaises(PlanProblem) as raised:
                ask(DVC, YEAR, six)
            self.assertEqual(raised.exception.message, "Choose up to 5 universities.")

    def test_unknown_years_are_refused(self):
        with self.assertRaises(PlanProblem) as raised:
            make_loader().service.majors(DVC, UCB[0], 9999)
        self.assertEqual(raised.exception.status, 404)


class Production(unittest.TestCase):
    def test_refuses_to_start_online_without_a_good_secret(self):
        for online in ({"RENDER": "true"}, {"APP_ENV": "production"}):
            for secret in ("", "   ", "short"):
                with self.assertRaises(RuntimeError) as raised:
                    settings.check_production({**online, "API_SHARED_SECRET": secret})
                self.assertNotIn("short", str(raised.exception))
            settings.check_production({**online, "API_SHARED_SECRET": SECRET})
        settings.check_production({})

    def test_the_server_itself_stops(self):
        with mock.patch.dict("os.environ", {"APP_ENV": "production", "API_SHARED_SECRET": ""}):
            running = uvicorn.Server(uvicorn.Config(server.app, port=0, log_level="critical"))
            with self.assertRaises(SystemExit):
                running.run()
            self.assertFalse(running.started)


class OverHttp(unittest.TestCase):
    """The real app on a real port."""

    def setUp(self):
        self.answers, self.copies = many_majors(3)
        self.limits = VisitorLimits({**rules(), REQUESTS: rules((40, 60), (60, 60))[REQUESTS]})
        self.loader = make_loader(self.answers, limits=self.limits)
        self.use({"API_SHARED_SECRET": SECRET})
        for name, part in (
            ("client", self.loader.service.client), ("service", self.loader.service), ("loader", self.loader),
        ):
            self.patch(mock.patch.object(server, name, return_value=part))
        (door,) = [layer.kwargs["dispatch"] for layer in server.app.user_middleware if "dispatch" in layer.kwargs]
        self.patch(mock.patch.object(door, "limits", self.limits))
        self.patch(mock.patch.object(server.logging, "basicConfig"))

        running = uvicorn.Server(uvicorn.Config(server.app, port=0, log_level="critical"))
        thread = threading.Thread(target=running.run, daemon=True)
        thread.start()
        while not running.started:
            time.sleep(0.005)
        self.address = "http://127.0.0.1:%d" % running.servers[0].sockets[0].getsockname()[1]
        self.addCleanup(thread.join)
        self.addCleanup(setattr, running, "should_exit", True)

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def use(self, environ):
        self.patch(mock.patch.dict("os.environ", environ))

    def ask(self, path, body=None, secret=SECRET, cookie="anna", network="203.0.113.5", **headers):
        sent = {"Content-Type": "application/json", VISITOR_HEADER: cookie, ADDRESS_HEADER: network}
        sent.update({name.replace("_", "-"): value for name, value in headers.items()})
        if secret is not None:
            sent[SECRET_HEADER] = secret
        data = json.dumps(body).encode() if body is not None else None
        try:
            with urllib.request.urlopen(urllib.request.Request(self.address + path, data, sent)) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, {**json.load(error)["detail"], "header": error.headers.get("Retry-After")}

    def body(self, *pairs):
        return {
            "college_id": DVC, "year_id": YEAR,
            "targets": [{"university_id": number, "major_key": key} for number, key in pairs],
        }

    def download(self, *pairs, **who):
        status, answer = self.ask("/downloads", self.body(*pairs), **who)
        self.assertEqual(status, 200)
        finish(self.loader, pairs)
        return answer["downloads"]

    def test_nothing_but_health_answers_without_the_secret(self):
        with self.assertLogs("front_door", "WARNING") as logs:
            for secret in (None, "", "wrong", SECRET + "x", SECRET.upper(), "s\u00e9cret"):
                for path in ("/years", "/limits", "/docs", "/openapi.json", "/nothing"):
                    self.assertEqual(self.ask(path, secret=secret)[0], 401, (secret, path))
                self.assertEqual(self.ask("/plan", self.body(UCB), secret=secret)[0], 401)
                self.assertEqual(self.ask("/health", secret=secret), (200, {"ok": True}))
        self.assertNotIn(SECRET, "".join(logs.output))
        self.assertEqual(self.ask("/years")[0], 200)
        self.assertEqual(self.ask("/health")[1]["assist_requests"]["limit"], 100)
        self.assertEqual(self.ask("/limits"), (200, {"max_universities": 5}))

    def test_without_a_secret_only_this_machine_is_answered(self):
        self.use({"API_SHARED_SECRET": ""})
        self.assertEqual(self.ask("/years", secret=None)[0], 200)
        with self.assertLogs("front_door", "WARNING"):
            for forwarded in ("198.51.100.7", "127.0.0.1"):
                self.assertEqual(self.ask("/years", secret=None, X_Forwarded_For=forwarded)[0], 401)

    def test_a_plan_cannot_skip_the_download_limit(self):
        status, answer = self.ask("/plan", self.body(self.copies[0]))
        self.assertEqual((status, answer["message"]), (409, "Some of these agreements haven't been downloaded yet."))
        self.assertEqual(len(self.loader.service.client.pacer._recent), 0, "and asked ASSIST nothing")

    def test_at_the_limit_saved_plans_still_open(self):
        for pair in self.copies[:2]:
            self.download(pair)
        (refused,) = self.download(self.copies[2])
        self.assertEqual((refused["state"], refused["message"]), ("failed", "Visitor limit."))
        status, plan = self.ask("/plan", self.body(self.copies[0]))
        self.assertEqual(status, 200)
        self.assertTrue(plan["cards"])

    def test_forwarding_headers_change_nothing(self):
        for pair in self.copies[:2]:
            self.download(pair)
        for name in ("X_Forwarded_For", "X_Real_IP", "Forwarded", "X_Vercel_Forwarded_For"):
            (refused,) = self.download(self.copies[2], **{name: "8.8.8.8"})
            self.assertEqual(refused["message"], "Visitor limit.")

    def test_general_limit(self):
        for _ in range(40):
            self.assertEqual(self.ask("/limits")[0], 200)
        with self.assertLogs("front_door", "WARNING") as logs:
            status, answer = self.ask("/limits")
        self.assertEqual((status, answer["message"]), (429, "Visitor limit."))
        self.assertEqual(answer["header"], str(answer["retry_after"]))
        self.assertNotIn("203.0.113", "".join(logs.output))

    def test_lists_at_the_site_cap_say_when(self):
        with mock.patch.object(self.loader.service, "years", side_effect=AssistBusy(61.2)):
            status, answer = self.ask("/years")
        self.assertEqual((status, answer["retry_after"], answer["message"]), (503, 62, AssistBusy.MESSAGE))


if __name__ == "__main__":
    unittest.main()
