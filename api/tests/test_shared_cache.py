"""
Shared cache: Supabase/Postgres store, stale copies, single-flight, and
the import command. None of these tests contact assist.org.
"""

import json
import os
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from helpers import load

from assist_api import AssistClient, AssistError
from cache_store import (
    FileCacheStore,
    MemoryCacheStore,
    UnavailableCacheStore,
    cache_digest,
)
from settings import LIVE, cache_backend
from supabase_cache import SupabaseCacheStore, normalize_database_url
import apply_cache_migration
import import_file_cache
import seed_saved_cache


TEST_DATABASE_URL = (
    os.environ.get("TEST_CACHE_DATABASE_URL")
    or "postgresql://transferly:transferly@127.0.0.1:5432/transferly_cache_test"
)


def postgres_available():
    try:
        import psycopg
        with psycopg.connect(TEST_DATABASE_URL, connect_timeout=2) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


POSTGRES = postgres_available()


class CacheSettings(unittest.TestCase):
    def test_file_cache_is_the_default(self):
        self.assertEqual(cache_backend({}), "file")
        self.assertEqual(cache_backend({"CACHE_BACKEND": "file", "CACHE_DATABASE_URL": "postgresql://x"}), "file")

    def test_url_selects_supabase(self):
        self.assertEqual(cache_backend({"CACHE_DATABASE_URL": "postgresql://db.example/postgres"}), "supabase")
        self.assertEqual(cache_backend({"CACHE_BACKEND": "supabase"}), "supabase")

    def test_supabase_url_gets_ssl(self):
        url = normalize_database_url(
            "postgres://postgres.abcd:secret@db.abcd.supabase.co:5432/postgres"
        )
        self.assertTrue(url.startswith("postgresql://"))
        self.assertIn("sslmode=require", url)


class StaleAndSingleFlight(unittest.TestCase):
    def live_client(self, cache, source):
        return AssistClient(
            offline=False,
            mode=LIVE,
            cache=cache,
            source=source,
            pacer=mock.Mock(wait=lambda: None),
        )

    def test_stale_copy_is_served_while_refreshing(self):
        cache = MemoryCacheStore(max_age_seconds=10, clock=lambda: 100)
        cache.save("institutions", [{"id": "old"}], saved_at=0)
        started = threading.Event()
        release = threading.Event()

        class SlowSource:
            def fetch(self, path):
                started.set()
                release.wait(2)
                return [{"id": "new"}]

        client = self.live_client(cache, SlowSource())
        answer = client.institutions()
        self.assertEqual(answer, [{"id": "old"}])
        self.assertTrue(started.wait(2))
        release.set()
        deadline = time.time() + 2
        while time.time() < deadline:
            if cache.load("institutions", ignore_age=True) == [{"id": "new"}]:
                break
            time.sleep(0.02)
        self.assertEqual(cache.load("institutions", ignore_age=True), [{"id": "new"}])

    def test_stale_copy_is_kept_when_assist_fails(self):
        cache = MemoryCacheStore(max_age_seconds=10, clock=lambda: 100)
        cache.save("institutions", [{"id": "old"}], saved_at=0)
        source = mock.Mock()
        source.fetch.side_effect = AssistError("ASSIST is down")
        client = self.live_client(cache, source)
        self.assertEqual(client.institutions(), [{"id": "old"}])
        deadline = time.time() + 2
        while time.time() < deadline and source.fetch.call_count == 0:
            time.sleep(0.02)
        self.assertGreaterEqual(source.fetch.call_count, 1)
        self.assertEqual(client.institutions(), [{"id": "old"}])

    def test_ten_misses_cause_one_download(self):
        cache = MemoryCacheStore()
        calls = []
        ready = threading.Barrier(10)

        class CountingSource:
            def fetch(self, path):
                calls.append(path)
                time.sleep(0.05)
                return [{"id": 1}]

        client = self.live_client(cache, CountingSource())
        results = []

        def worker():
            ready.wait()
            results.append(client.institutions())

        threads = [threading.Thread(target=worker) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(results, [[{"id": 1}]] * 10)

    def test_database_down_does_not_call_assist(self):
        source = mock.Mock()
        source.fetch.side_effect = AssertionError("should not fetch")
        client = self.live_client(UnavailableCacheStore(), source)
        with self.assertRaises(AssistError) as raised:
            client.institutions()
        self.assertIn("shared agreement cache is unavailable", str(raised.exception))
        source.fetch.assert_not_called()

    def test_saved_only_still_serves_a_stale_file(self):
        with TemporaryDirectory() as folder:
            store = FileCacheStore(directory=folder, max_age_seconds=1)
            store.save("institutions", [{"id": 1}], saved_at=time.time() - 100)
            path = store.path_for("institutions")
            old = time.time() - 100
            os.utime(path, (old, old))
            source = mock.Mock()
            source.fetch.side_effect = AssertionError("should not fetch")
            client = AssistClient(offline=True, cache=store, source=source)
            self.assertEqual(client.institutions(), [{"id": 1}])
            source.fetch.assert_not_called()


@unittest.skipUnless(POSTGRES, "local Postgres is not available")
class PostgresCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        apply_cache_migration.apply(TEST_DATABASE_URL)
        cls.store = SupabaseCacheStore(TEST_DATABASE_URL)

    def setUp(self):
        import psycopg
        with psycopg.connect(TEST_DATABASE_URL) as conn:
            conn.execute("DELETE FROM public.assist_cache")
            conn.commit()

    def test_save_and_load_round_trip(self):
        self.store.save("institutions", [{"id": 114, "name": "DVC"}])
        self.assertEqual(self.store.load("institutions"), [{"id": 114, "name": "DVC"}])
        entry = self.store.load_entry("institutions")
        self.assertTrue(entry.is_fresh())

    def test_saved_paths_finds_stale_rows_too(self):
        self.store.save("institutions", [{"id": 1}])
        self.store.save("AcademicYears", [{"id": 77}], saved_at=0)
        self.assertEqual(
            self.store.saved_paths(["institutions", "AcademicYears", "missing"]),
            {"institutions", "AcademicYears"},
        )

    def test_stale_row_is_hidden_unless_asked(self):
        self.store.save("institutions", [{"id": 1}], saved_at=time.time() - 8 * 24 * 60 * 60)
        self.assertIsNone(self.store.load("institutions"))
        self.assertEqual(self.store.load("institutions", ignore_age=True), [{"id": 1}])
        self.assertFalse(self.store.load_entry("institutions").is_fresh())

    def test_anon_and_authenticated_cannot_read_or_write(self):
        import psycopg
        self.store.save("institutions", [{"id": 1}])
        with psycopg.connect(TEST_DATABASE_URL) as conn:
            for role in ("anon", "authenticated"):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    with conn.cursor() as cur:
                        cur.execute(f"SET ROLE {role}")
                        cur.execute("SELECT question FROM public.assist_cache")
                conn.rollback()
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    with conn.cursor() as cur:
                        cur.execute(f"SET ROLE {role}")
                        cur.execute(
                            "INSERT INTO public.assist_cache (question, digest, answer) "
                            "VALUES ('x', 'y', '{}'::jsonb)"
                        )
                conn.rollback()

    def test_grant_without_policy_still_hides_rows(self):
        import psycopg
        self.store.save("institutions", [{"id": 1}])
        with psycopg.connect(TEST_DATABASE_URL) as conn:
            conn.execute("GRANT SELECT ON TABLE public.assist_cache TO anon")
            conn.commit()
            try:
                with conn.cursor() as cur:
                    cur.execute("SET ROLE anon")
                    cur.execute("SELECT question FROM public.assist_cache")
                    rows = cur.fetchall()
                self.assertEqual(rows, [])
            finally:
                conn.rollback()
                conn.execute("REVOKE ALL ON TABLE public.assist_cache FROM anon")
                conn.commit()

    def test_import_copies_seeded_files_and_keeps_saved_at(self):
        with TemporaryDirectory() as folder:
            seed_saved_cache.seed(folder)
            copied, skipped = import_file_cache.import_folder(folder, self.store)
            self.assertGreaterEqual(copied, 8)
            self.assertEqual(skipped, 0)
            client = AssistClient(offline=True, cache=self.store)
            self.assertTrue(client.institutions())
            files = list(Path(folder).glob("*.json"))
            saved = json.loads(files[0].read_text(encoding="utf-8"))
            entry = self.store.load_entry(saved["question"])
            self.assertAlmostEqual(entry.saved_at, saved["saved_at"], delta=1)

    def test_unavailable_url_raises_without_leaking_the_secret(self):
        store = SupabaseCacheStore("postgresql://transferly:secret-password@127.0.0.1:1/none")
        with self.assertRaises(Exception) as raised:
            store.load_entry("institutions")
        self.assertNotIn("secret-password", str(raised.exception))

    def test_digest_matches_the_file_cache(self):
        self.store.save("AcademicYears", load("academic_years.json"))
        import psycopg
        with psycopg.connect(TEST_DATABASE_URL) as conn:
            row = conn.execute(
                "SELECT digest FROM public.assist_cache WHERE question = %s",
                ("AcademicYears",),
            ).fetchone()
        self.assertEqual(row[0], cache_digest("AcademicYears"))


if __name__ == "__main__":
    unittest.main()
