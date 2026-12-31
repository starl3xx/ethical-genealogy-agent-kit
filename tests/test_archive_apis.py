#!/usr/bin/env python3
"""Offline unit tests for tools/archive_apis.py (mocked HTTP, zero live calls)."""
from __future__ import annotations

import io
import json
import os
import calendar
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent / "tools"))
import archive_apis as aa  # noqa: E402


class ArchiveApisTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cache = self.root / "cache"
        self.env_file = self.root / ".env"
        self._saved_env = {
            k: os.environ.pop(k, None)
            for k in (
                "LOC_USER_AGENT",
                "DPLA_API_KEY",
                "NARA_API_KEY",
                "GOVINFO_API_KEY",
                "DATA_GOV_API_KEY",
                "NYPL_API_TOKEN",
                "EUROPEANA_API_KEY",
                "GENEALOGY_COORD_DIR",
            )
        }
        os.environ["GENEALOGY_COORD_DIR"] = str(self.root / "coord")

    def tearDown(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _run(self, argv, *, transport=None, now=1000.0):
        out, err = io.StringIO(), io.StringIO()
        clock_t = [now]

        def clock():
            return clock_t[0]

        def sleeper(sec):
            clock_t[0] += sec

        with redirect_stdout(out), redirect_stderr(err):
            rc = aa.main(
                ["--env-file", str(self.env_file), "--cache-dir", str(self.cache), *argv],
                transport=transport,
                clock=clock,
                sleeper=sleeper,
            )
        return rc, out.getvalue(), err.getvalue()

    def test_doctor_masks_all_secrets(self):
        self.env_file.write_text(
            'NARA_API_KEY="nara-super-secret-value-99"\n'
            'DATA_GOV_API_KEY=gov-secret-40chars-000000000000000000000\n'
            'NYPL_API_TOKEN=nypl-secret-token-123\n'
            'EUROPEANA_API_KEY=euro-secret-456\n',
            encoding="utf-8",
        )
        rc, out, err = self._run(["doctor"])
        self.assertEqual(rc, 0, err)
        self.assertNotIn("super-secret", out)
        self.assertNotIn("gov-secret", out)
        self.assertNotIn("nypl-secret", out)
        self.assertNotIn("euro-secret", out)
        data = json.loads(out)
        self.assertEqual(data["configured_count"], 4)
        gov = next(k for k in data["keys"] if k["env"] == "GOVINFO_API_KEY")
        self.assertTrue(gov["configured"])
        self.assertEqual(gov["active_env"], "DATA_GOV_API_KEY")

    def test_nara_v2_uses_header_and_parses_digital_objects(self):
        self.env_file.write_text("NARA_API_KEY=test-nara-key\n", encoding="utf-8")
        seen = {}

        def fake_transport(url, method="GET", headers=None, body=None, timeout=30):
            seen["url"] = url
            seen["headers"] = headers
            payload = {
                "body": {
                    "hits": {
                        "total": {"value": 1},
                        "hits": [
                            {
                                "_id": "123456",
                                "_source": {
                                    "record": {
                                        "naId": 123456,
                                        "title": "1860 Census Roll",
                                        "levelOfDescription": "fileUnit",
                                        "ancestors": [{"recordGroupNumber": "29"}],
                                        "digitalObjects": [
                                            {"objectUrl": "https://s3.amazonaws.com/nara/img.jpg", "objectType": "Image (JPG)"}
                                        ],
                                    }
                                },
                            }
                        ],
                    }
                }
            }
            return 200, {"content-type": "application/json"}, json.dumps(payload).encode()

        rc, out, err = self._run(["nara", "--query", "Sangamon County Illinois", "--record-group", "29"], transport=fake_transport)
        self.assertEqual(rc, 0, err)
        self.assertIn("/api/v2/records/search", seen["url"])
        self.assertEqual(seen["headers"].get("X-Api-Key"), "test-nara-key")
        res = json.loads(out)
        self.assertEqual(res["mode"], "v2_authenticated")
        self.assertIn("not endorsed or certified by the National Archives", res["notice"])
        self.assertEqual(res["results"][0]["naId"], 123456)
        self.assertEqual(res["results"][0]["digitalObjects"][0]["url"], "https://s3.amazonaws.com/nara/img.jpg")

    def _nara_answer(self, images, total=1):
        pages = [{"objectUrl": f"https://example.org/{n}.jpg", "objectType": "Image (JPG)"} for n in range(images)]
        hit = {"_source": {"record": {"naId": 1, "title": "A file", "digitalObjects": [*pages, {"objectType": "no address"}]}}}
        payload = {"body": {"hits": {"total": {"value": total}, "hits": [hit] * total}}}
        return lambda *a, **k: (200, {"content-type": "application/json"}, json.dumps(payload).encode())

    def test_nara_says_how_many_page_images_a_record_has(self):
        self.env_file.write_text("NARA_API_KEY=test-nara-key\n", encoding="utf-8")
        for argv, images, shown, note in (
            (["--query", "pension"], 30, 5, True),
            (["--query", "pension"], 5, 5, False),
            (["--query", "pension", "--images", "all"], 30, 30, False),
            (["--query", "pension", "--images", "0"], 30, 0, True),
            (["--naid", "1"], 30, 30, False),
            (["--naid", "1"], 826, 100, True),
            (["--naid", "1", "--images", "all"], 826, 826, False),
            (["--naid", "1", "--images", "7"], 30, 7, True),
        ):
            with self.subTest(argv=argv, images=images):
                rc, out, err = self._run(["nara", *argv], transport=self._nara_answer(images))
                self.assertEqual(rc, 0, err)
                res = json.loads(out)
                self.assertEqual(res["results"][0]["imageCount"], images)
                self.assertEqual(len(res["results"][0]["digitalObjects"]), shown)
                self.assertEqual("--images all" in " ".join(res.get("notes", [])), note)
        for wrong in ("-3", "many", "1.5", ""):
            with self.subTest(wrong=wrong), self.assertRaises(SystemExit):
                self._run(["nara", "--naid", "1", f"--images={wrong}"], transport=self._nara_answer(1))

    def test_nara_zero_after_a_loose_hyphen_is_not_a_not_found(self):
        self.env_file.write_text("NARA_API_KEY=test-nara-key\n", encoding="utf-8")
        title = "1930 Census Population Schedules - Arkansas - Pulaski"
        for query, total, note in (
            (title, 0, True),
            ("pension -navy", 0, True),
            ("-navy", 0, True),
            (f'"{title}"', 0, False),
            (f'"{title}" -1940', 0, True),
            ("Winston-Salem deeds", 0, False),
            ("pension", 0, False),
            (title, 1, False),
        ):
            with self.subTest(query=query, total=total):
                rc, out, err = self._run(["nara", f"--query={query}"], transport=self._nara_answer(1, total))
                self.assertEqual(rc, 0, err)
                self.assertEqual("not a \"not found\"" in " ".join(json.loads(out).get("notes", [])), note)

    def test_nara_requires_key_unless_fallback(self):
        self.env_file.write_text("", encoding="utf-8")
        rc, _, err = self._run(["nara", "--query", "pension"])
        self.assertEqual(rc, 2)
        self.assertIn("Catalog_API@nara.gov", err)

    def test_govinfo_posts_with_header_auth(self):
        self.env_file.write_text("GOVINFO_API_KEY=test-gov-key\n", encoding="utf-8")
        seen = {}

        def fake_transport(url, method="GET", headers=None, body=None, timeout=30):
            seen["method"] = method
            seen["headers"] = headers
            seen["body"] = json.loads(body.decode())
            payload = {
                "count": 1,
                "results": [
                    {
                        "packageId": "STATUTE-18",
                        "title": "An Act for the relief of Jane Doe",
                        "collectionCode": "PLAW",
                        "dateIssued": "1874-06-20",
                    }
                ],
            }
            return 200, {}, json.dumps(payload).encode()

        rc, out, err = self._run(["govinfo", "--collection", "PLAW", "--query", "relief"], transport=fake_transport)
        self.assertEqual(rc, 0, err)
        self.assertEqual(seen["method"], "POST")
        self.assertEqual(seen["headers"].get("X-Api-Key"), "test-gov-key")
        self.assertEqual(seen["body"]["query"], "collection:PLAW relief")
        self.assertEqual(json.loads(out)["results"][0]["packageId"], "STATUTE-18")

    def test_nypl_and_europeana_redaction_and_circuit_breaker(self):
        self.env_file.write_text("NYPL_API_TOKEN=tok-nypl\nEUROPEANA_API_KEY=tok-euro-secret\n", encoding="utf-8")

        def nypl_transport(url, method="GET", headers=None, body=None, timeout=30):
            self.assertEqual(headers.get("Authorization"), 'Token token="tok-nypl"')
            payload = {
                "nyplAPI": {
                    "response": {
                        "numResults": "1",
                        "result": [{"uuid": "abc-123", "title": "Brooklyn Directory 1890", "imageID": "999"}],
                    }
                }
            }
            return 200, {}, json.dumps(payload).encode()

        rc, out, err = self._run(["nypl", "--query", "Brooklyn Directory"], transport=nypl_transport)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["results"][0]["uuid"], "abc-123")

        def euro_429(url, method="GET", headers=None, body=None, timeout=30):
            return 429, {"retry-after": "120"}, b"Too Many Requests"

        rc2, _, err2 = self._run(["europeana", "--query", "Amsterdam"], transport=euro_429)
        self.assertEqual(rc2, 2)
        self.assertIn("CircuitBreakerOpenError", err2)
        self.assertNotIn("tok-euro-secret", err2)
        self.assertIn("wskey=REDACTED", err2)

    def test_web_page_in_place_of_data_counts_as_a_refusal(self):
        """NARA's CDN answers a refused call with its web page and HTTP 200."""
        self.env_file.write_text("NARA_API_KEY=wrong-key-value\n", encoding="utf-8")
        calls = []

        def hidden_refusal(url, method="GET", headers=None, body=None, timeout=30):
            calls.append(url)
            return 200, {"Content-Type": "text/html", "X-Cache": "Error from cloudfront"}, b"<!doctype html><html></html>"

        rc, _, err = self._run(["nara", "--query", "population schedules"], transport=hidden_refusal)
        self.assertEqual(rc, 2)
        self.assertIn("CircuitBreakerOpenError", err)
        self.assertIn("Check your API key", err)
        self.assertNotIn("wrong-key-value", err)

        rc2, _, _ = self._run(["nara", "--query", "ship manifests"], transport=hidden_refusal)
        self.assertEqual(rc2, 2)
        self.assertEqual(len(calls), 1, "the second call must stop before it reaches the network")


DECEMBER = calendar.timegm((2026, 12, 28, 12, 0, 0))  # a clock for the tests: 28 December 2026, UTC


class MonthlyCountTests(unittest.TestCase):
    """A key that goes over its monthly limit is blocked until the 1st, so the tool counts and stops in time."""

    tearDown, _run = ArchiveApisTests.tearDown, ArchiveApisTests._run

    def setUp(self):
        ArchiveApisTests.setUp(self)
        self.calls = []

    def answer(self, url, method="GET", headers=None, body=None, timeout=30):
        self.calls.append(url)
        return 200, {}, b'{"body": {"hits": {"total": {"value": 0}, "hits": []}}, "count": 0, "results": []}'

    def nara(self, now=DECEMBER, transport=None):
        return self._run(["nara", "--query", "Sangamon"], transport=transport or self.answer, now=now)

    def used(self):
        path = self.root / "coord" / "api-usage.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    def key_report(self, env, now=DECEMBER):
        rc, out, err = self._run(["doctor"], now=now)
        self.assertEqual(rc, 0, err)
        return next(k for k in json.loads(out)["keys"] if k["env"] == env)["requests"]

    def test_each_request_that_is_sent_counts_once(self):
        self.env_file.write_text("NARA_API_KEY=k\nGOVINFO_API_KEY=g\n", encoding="utf-8")
        for _ in range(3):
            self.assertEqual(self.nara()[0], 0)
        self.assertEqual(self._run(["govinfo", "--query", "relief"], transport=self.answer, now=DECEMBER)[0], 0)
        self.assertEqual(self.used(), {"2026-12": {"govinfo": 1, "nara": 3}})
        self.assertEqual(self.key_report("NARA_API_KEY"), {"month": "2026-12", "used": 3, "limit": 10000, "left": 9997, "starts_again": "2027-01-01"})
        self.assertEqual(self.key_report("GOVINFO_API_KEY"), {"month": "2026-12", "used": 1, "limit": None, "left": None, "starts_again": "2027-01-01"})
        self.assertIsNone(self.key_report("DPLA_API_KEY"), "this tool does not use that key")
        self.assertEqual(self.used()["2026-12"]["nara"], 3, "doctor itself sends nothing and counts nothing")

    def test_a_request_without_the_key_is_not_counted(self):
        self.env_file.write_text("", encoding="utf-8")
        self.assertEqual(self._run(["nara", "--fallback-v3", "--query", "Sangamon"], transport=self.answer, now=DECEMBER)[0], 0)
        self.assertEqual(self._run(["govinfo", "--demo", "--query", "relief"], transport=self.answer, now=DECEMBER)[0], 0)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.used(), {})

    def test_a_request_that_a_breaker_stops_is_not_counted(self):
        self.env_file.write_text("EUROPEANA_API_KEY=k\n", encoding="utf-8")

        def too_many(url, method="GET", headers=None, body=None, timeout=30):
            self.calls.append(url)
            return 429, {}, b"Too Many Requests"

        for _ in range(3):
            rc, _, err = self._run(["europeana", "--query", "Amsterdam"], transport=too_many, now=DECEMBER)
            self.assertEqual(rc, 2)
        self.assertEqual((len(self.calls), self.used()), (1, {"2026-12": {"europeana": 1}}))
        self.assertEqual(json.loads(err)["error_type"], "CircuitBreakerOpenError")

    def test_it_warns_at_80_percent_and_refuses_at_the_limit_before_it_sends(self):
        self.env_file.write_text("NARA_API_KEY=k\nNARA_MONTHLY_LIMIT=5\n", encoding="utf-8")
        said = [self.nara()[2] for _ in range(5)]
        self.assertEqual(["WARNING" in words for words in said], [False, False, False, True, True])
        self.assertIn("4 of 5 requests in 2026-12 (80 %)", said[3])
        self.assertIn("The count starts again on 2027-01-01 (UTC)", said[3])
        rc, out, err = self.nara()
        said = json.loads(err)
        self.assertEqual((rc, out, said["error_type"]), (2, "", "MonthlyLimitError"))
        self.assertEqual(len(self.calls), 5, "the sixth request never left this computer")
        self.assertEqual(self.used(), {"2026-12": {"nara": 5}}, "and a request that was not sent is not counted")
        for words in ("5 of 5 requests in 2026-12", "2027-01-01 (UTC)", "https://catalog.archives.gov", "python3 tools/desk.py ask", "NARA_MONTHLY_LIMIT=150000"):
            self.assertIn(words, said["error"])
        self.assertEqual(self.key_report("NARA_API_KEY")["left"], 0)

    def test_the_first_of_the_month_starts_a_new_count(self):
        self.env_file.write_text("NARA_API_KEY=k\nNARA_MONTHLY_LIMIT=2\n", encoding="utf-8")
        self.assertEqual([self.nara()[0] for _ in range(3)], [0, 0, 2])
        last_second, first_second = calendar.timegm((2026, 12, 31, 23, 59, 59)), calendar.timegm((2027, 1, 1, 0, 0, 0))
        self.assertEqual(self.nara(now=last_second)[0], 2, "the month ends in UTC, not in the time of the computer")
        self.assertEqual(self.nara(now=first_second)[0], 0)
        self.assertEqual(self.used(), {"2026-12": {"nara": 2}, "2027-01": {"nara": 1}}, "the old month stays in the file")
        self.assertEqual([aa.month_of(calendar.timegm((2026, m, 15, 0, 0, 0))) for m in (1, 11, 12)],
                         [("2026-01", "2026-02-01"), ("2026-11", "2026-12-01"), ("2026-12", "2027-01-01")])

    def test_env_sets_the_higher_tier_and_a_wrong_value_changes_nothing(self):
        for given, limit in (("150000", 150000), ("150,000", 150000), ("150.000", 150000), ("0", 10000), ("-5", 10000), ("many", 10000), ("150000.0", 10000), ("", 10000)):
            self.assertEqual(aa.monthly_limits({"NARA_MONTHLY_LIMIT": given})["nara"], limit, given)
        self.assertEqual(aa.monthly_limits({"NARA_MONTHLY_LIMIT": "1\u00b2"})["nara"], 10000, "a sign that only looks like a number")
        self.assertEqual(aa.monthly_limits({"NYPL_MONTHLY_LIMIT": "20000"}), {"nara": 10000, "nypl": 20000})
        self.env_file.write_text("NYPL_API_TOKEN=t\nNYPL_MONTHLY_LIMIT=1\n", encoding="utf-8")

        def nypl(url, method="GET", headers=None, body=None, timeout=30):
            return 200, {}, b'{"nyplAPI": {"response": {"numResults": "0"}}}'

        self.assertEqual([self._run(["nypl", "--query", "Brooklyn"], transport=nypl, now=DECEMBER)[0] for _ in range(2)], [0, 2])

    def test_a_damaged_count_stops_the_request_and_stays_as_it_is(self):
        self.env_file.write_text("NARA_API_KEY=k\n", encoding="utf-8")
        path = self.root / "coord" / "api-usage.json"
        path.parent.mkdir(parents=True)
        for damaged in ("{half", "[1, 2]", '{"2026-12": 7}', '{"2026-12": {"nara": "many"}}', '{"2026-12": {"nara": -4}}'):
            path.write_text(damaged, encoding="utf-8")
            rc, _, err = self.nara()
            self.assertEqual(rc, 2)
            self.assertIn("api-usage.json in the coordinator folder is damaged", err)
            self.assertEqual((self.calls, path.read_text(encoding="utf-8")), ([], damaged))
        rc, out, _ = self._run(["doctor"], now=DECEMBER)
        self.assertIn("is damaged", json.loads(out)["requests_note"])

    def test_two_agents_at_once_never_pass_the_limit(self):
        os.environ["GENEALOGY_COORD_DIR"] = str(self.root / "coord")
        passed, refused = [], []

        def agent():
            for _ in range(25):
                try:
                    passed.append(aa.count_request("nypl", 120, DECEMBER))
                except aa.MonthlyLimitError:
                    refused.append(1)

        threads = [threading.Thread(target=agent) for _ in range(8)]
        with redirect_stderr(io.StringIO()):
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual((sorted(passed), len(refused)), (list(range(1, 121)), 80), "every number once: no count was lost")
        self.assertEqual(self.used(), {"2026-12": {"nypl": 120}})

    def test_a_refusal_has_its_kind(self):
        self.env_file.write_text("EUROPEANA_API_KEY=k\nNARA_API_KEY=n\n", encoding="utf-8")
        for status, page, kind, host in ((429, b"Too Many Requests", "too-many", "europeana"), (403, b"<title>Just a moment...</title>", "captcha", "nara")):
            rc, _, err = self._run([host, "--query", "Amsterdam"], transport=lambda *a, **k: (status, {}, page), now=DECEMBER)
            said = json.loads(err)
            self.assertEqual((rc, said["refusal"]), (2, kind))
            self.assertIn(f"--result refused --kind {kind}", said["error"])
        self.env_file.write_text("GOVINFO_API_KEY=g\nNYPL_API_TOKEN=t\n", encoding="utf-8")
        rc, _, err = self._run(["govinfo", "--query", "relief"], transport=lambda *a, **k: (200, {}, b"<html><title>Attention Required! | Cloudflare</title></html>"), now=DECEMBER)
        self.assertEqual((rc, json.loads(err)["refusal"]), (2, "captcha"), "a web page with a check for humans in place of data")
        rc, _, err = self._run(["nypl", "--query", "Brooklyn"], transport=lambda *a, **k: (503, {}, b"down"), now=DECEMBER)
        self.assertEqual((rc, json.loads(err)["refusal"]), (2, "error"))
        rc, _, err = self._run(["nypl", "--query", "Brooklyn"], transport=lambda *a, **k: (400, {}, b"bad request: not allowed"), now=DECEMBER)
        self.assertNotIn("refusal", json.loads(err), "a wrong request is our mistake, and no refusal")


if __name__ == "__main__":
    unittest.main()
