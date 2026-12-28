#!/usr/bin/env python3
"""Offline unit tests for tools/archive_apis.py (mocked HTTP, zero live calls)."""
from __future__ import annotations

import io
import json
import os
import tempfile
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

    def _run(self, argv, *, transport=None):
        out, err = io.StringIO(), io.StringIO()
        clock_t = [1000.0]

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


if __name__ == "__main__":
    unittest.main()
