#!/usr/bin/env python3
"""Offline unit tests for scripts/loc_archive_cli.py."""
from __future__ import annotations

import argparse
import io
import json
import sys
import tarfile
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import loc_archive_cli as cli  # noqa: E402


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200, headers: dict[str, str] | None = None):
        self._buf = io.BytesIO(body)
        self.status = status
        msg = Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        self.headers = msg

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n) if n is not None and n >= 0 else self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class AmericanStoriesSearchTests(unittest.TestCase):
    def test_search_reads_real_scan_layout(self):
        page = {
            "lccn": {"title": "The Example news.", "lccn": "sn00000000", "state": "Ohio"},
            "edition": {"date": "1955-03-03", "edition": "ed-01"},
            "page_number": "na",
            "full articles": [{"headline": "BRIDGE OPENS", "article": "The new bridge opened."}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tar_dir = Path(tmp) / "american_stories"
            tar_dir.mkdir()
            body = json.dumps(page).encode()
            with tarfile.open(tar_dir / "faro_1955.tar.gz", "w:gz") as tf:
                info = tarfile.TarInfo("faro_1955/1955-03-03_p7_sn00000000_1_1_1.json")
                info.size = len(body)
                tf.addfile(info, io.BytesIO(body))
            args = argparse.Namespace(
                list_years=False, year=1955, year_from=None, year_to=None, download_year=False,
                query="bridge", newspaper="example", limit=5,
            )
            client = argparse.Namespace(cache_dir=Path(tmp))
            out = cli.cmd_american_stories(args, client, {})
        self.assertEqual(out["returned"], 1)
        hit = out["hits"][0]
        self.assertEqual(
            (hit["date"], hit["newspaper"], hit["lccn"], hit["page"]),
            ("1955-03-03", "The Example news.", "sn00000000", 7),
        )


class LocArchiveCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"
        self.cache.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_dotenv_parsing_and_masking(self):
        env_p = Path(self.tmp.name) / ".env"
        env_p.write_text(
            '# comment\n'
            'DPLA_API_KEY="0123456789abcdef0123456789abcdef"\n'
            'export LOC_USER_AGENT="Tool/1.0 (contact: person@example.org)"\n',
            encoding="utf-8",
        )
        parsed = cli.parse_dotenv_file(env_p)
        self.assertEqual(parsed["DPLA_API_KEY"], "0123456789abcdef0123456789abcdef")
        self.assertIn("Tool/1.0", parsed["LOC_USER_AGENT"])

        masked_key = cli.mask_secret(parsed["DPLA_API_KEY"])
        self.assertIn("****cdef", masked_key)
        self.assertNotIn("0123456789", masked_key)

        masked_ua = cli.mask_user_agent("person@example.org SecretTok3n99")
        self.assertIn("redacted", masked_ua)
        self.assertNotIn("person@example.org", masked_ua)
        self.assertNotIn("SecretTok3n99", masked_ua)

    def test_non_cloudflare_503_retries_once_and_succeeds(self):
        calls = 0
        slept: list[float] = []

        def fake_opener(req, timeout=30):
            nonlocal calls
            calls += 1
            if calls == 1:
                hdrs = Message()
                raise urllib.error.HTTPError(
                    req.full_url, 503, "Service Unavailable", hdrs, io.BytesIO(b"Backend busy")
                )
            return FakeResponse(b'{"item": {"title": "OK"}}')

        client = cli.PoliteHttpClient(
            self.cache,
            loc_user_agent="person@example.org Token123",
            sleep_fn=lambda s: slept.append(s),
            opener=fake_opener,
        )
        st, _, body = client.fetch("https://www.loc.gov/item/sanborn08131_011/?fo=json", use_loc_ua=True)
        self.assertEqual(st, 200)
        self.assertIn(b"OK", body)
        self.assertEqual(calls, 2)
        self.assertEqual(slept, [6.0])

    def test_direct_loc_refused_without_user_agent(self):
        client = cli.PoliteHttpClient(self.cache, loc_user_agent=None, sleep_fn=lambda _: None)
        with self.assertRaises(cli.EthicalAccessError) as ctx:
            client.fetch("https://www.loc.gov/collections/chronicling-america/?fo=json")
        self.assertIn("ask.loc.gov/dataservices", str(ctx.exception))

    def test_cloudflare_403_trips_circuit_breaker_and_blocks_retry(self):
        calls = 0

        def fake_opener(req, timeout=30):
            nonlocal calls
            calls += 1
            hdrs = Message()
            hdrs["cf-mitigated"] = "challenge"
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden", hdrs, io.BytesIO(b"<title>Just a moment...</title>")
            )

        now_val = [1_000_000.0]
        client = cli.PoliteHttpClient(
            self.cache,
            loc_user_agent="ApprovedTool/1.0 (contact: user@example.com)",
            sleep_fn=lambda _: None,
            now_fn=lambda: now_val[0],
            opener=fake_opener,
        )
        with self.assertRaises(cli.CircuitBreakerOpenError):
            client.fetch("https://www.loc.gov/collections/sanborn-maps/?fo=json")
        self.assertEqual(calls, 1)

        # Second call MUST fail immediately from local breaker without hitting network
        with self.assertRaises(cli.CircuitBreakerOpenError):
            client.fetch("https://www.loc.gov/collections/sanborn-maps/?fo=json")
        self.assertEqual(calls, 1)

        status = client.host_status()
        self.assertEqual(status["www.loc.gov"]["status"], "BREAKER_OPEN")
        self.assertGreater(status["www.loc.gov"]["cooldown_remaining_s"], 3000)

        # Clearing breaker restores access
        client.clear_breaker("www.loc.gov")
        self.assertEqual(client.host_status()["www.loc.gov"]["status"], "open")

    def test_pacing_enforces_minimum_gap(self):
        slept: list[float] = []
        clock = [5000.0]

        def fake_sleep(s: float):
            slept.append(s)
            clock[0] += s

        def fake_opener(req, timeout=30):
            return FakeResponse(b'{"ok": true}')

        client = cli.PoliteHttpClient(
            self.cache,
            loc_user_agent="ApprovedTool/1.0",
            sleep_fn=fake_sleep,
            now_fn=lambda: clock[0],
            opener=fake_opener,
        )
        client.fetch("https://www.loc.gov/item/123/?fo=json")
        clock[0] += 1.0  # only 1s elapsed; www.loc.gov requires >=5s
        client.fetch("https://www.loc.gov/item/456/?fo=json")
        self.assertEqual(len(slept), 1)
        self.assertAlmostEqual(slept[0], 4.0, places=3)

    def test_sanborn_csv_search_and_s3_sheet_listing(self):
        csv_path = self.cache / "sanborn_metadata.csv"
        csv_path.write_text(
            "Date,Id,City_text,County_text,State_text,Number_of_files,Title,Coordinates,Notes,Location_text\n"
            '1885-05,http://www.loc.gov/item/sanborn02552_004/,Dubuque,Dubuque County,Iowa,4.0,"Sanborn Fire Insurance Map from Dubuque, Iowa.","42.5,-90.6","4 sheet(s).","United States | Iowa | Dubuque"\n'
            '1907-06,http://www.loc.gov/item/sanborn00001_001/,Abbeville,Henry County,Alabama,2.0,"Sanborn Fire Insurance Map from Abbeville, Alabama.","31.5,-85.2","2 sheet(s).","United States | Alabama | Abbeville"\n',
            encoding="utf-8",
        )
        s3_xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            b"<Contents><Key>maps-by-state/Iowa/data/sanborn02552_004_10.jpg</Key><Size>200</Size></Contents>"
            b"<Contents><Key>maps-by-state/Iowa/data/sanborn02552_004_2.jpg</Key><Size>150</Size></Contents>"
            b"<Contents><Key>maps-by-state/Iowa/data/sanborn02552_004_1.jpg</Key><Size>120</Size></Contents>"
            b"</ListBucketResult>"
        )
        client = cli.PoliteHttpClient(
            self.cache, sleep_fn=lambda _: None, opener=lambda req, timeout=20: FakeResponse(s3_xml)
        )
        ns = argparse.Namespace(
            list_sheets=None, state="Iowa", city="Dubuque", county=None, query=None,
            year_from=1880, year_to=1890, limit=10, refresh_cache=False,
            download_dir=None, max_sheets=None,
        )
        res = cli.cmd_sanborn(ns, client)
        self.assertEqual(res["total_matches"], 1)
        self.assertEqual(res["results"][0]["sanborn_id"], "sanborn02552_004")

        sheets = cli.list_sanborn_s3_sheets(client, "Iowa", "sanborn02552_004")
        self.assertEqual([s["filename"] for s in sheets], [
            "sanborn02552_004_1.jpg",
            "sanborn02552_004_2.jpg",
            "sanborn02552_004_10.jpg",
        ])

    def test_sru_marcxml_parser_and_cql_builder(self):
        sample_xml = b"""<?xml version="1.0"?>
        <zs:searchRetrieveResponse xmlns:zs="http://www.loc.gov/zing/srw/">
          <zs:numberOfRecords>1</zs:numberOfRecords>
          <zs:records><zs:record><zs:recordData>
            <record xmlns="http://www.loc.gov/MARC21/slim">
              <controlfield tag="001">17471077</controlfield>
              <datafield tag="010"><subfield code="a">  2012592610</subfield></datafield>
              <datafield tag="050"><subfield code="a">G4154.D8</subfield><subfield code="b">.S3</subfield></datafield>
              <datafield tag="110"><subfield code="a">Sanborn Map Co.</subfield></datafield>
              <datafield tag="245"><subfield code="a">Dubuque, Iowa</subfield></datafield>
              <datafield tag="856"><subfield code="u">https://www.loc.gov/item/sanborn02552_001/</subfield></datafield>
            </record>
          </zs:recordData></zs:record></zs:records>
        </zs:searchRetrieveResponse>"""
        parsed = cli.parse_sru_marcxml(sample_xml)
        self.assertEqual(parsed["total_records"], 1)
        rec = parsed["records"][0]
        self.assertEqual(rec["lccn"], "2012592610")
        self.assertEqual(rec["lccn_url"], "https://lccn.loc.gov/2012592610")
        self.assertEqual(rec["title"], "Dubuque, Iowa")
        self.assertEqual(rec["electronic_urls"], ["https://www.loc.gov/item/sanborn02552_001/"])

        cql = cli.build_cql_query(title="Dubuque", place="Iowa")
        self.assertEqual(cql, 'dc.title="Dubuque" and dc.subject="Iowa"')

    def test_iiif_normalize_and_image_magic_guard(self):
        self.assertEqual(
            cli.normalize_iiif_base("service:sgp:abc:001"),
            "https://tile.loc.gov/image-services/iiif/service:sgp:abc:001",
        )
        self.assertEqual(
            cli.normalize_iiif_base("http://tile.loc.gov/image-services/iiif/service:sgp:abc:001/full/pct:25/0/default.jpg"),
            "https://tile.loc.gov/image-services/iiif/service:sgp:abc:001",
        )
        self.assertTrue(cli.is_valid_image_magic(b"\xff\xd8\xff\xe0JFIF"))
        self.assertFalse(cli.is_valid_image_magic(b"<!DOCTYPE html><html>Error</html>"))

        # HTML payload must be rejected when verify_image=True
        client = cli.PoliteHttpClient(
            self.cache,
            sleep_fn=lambda _: None,
            opener=lambda req, timeout=60: FakeResponse(b"<html>not an image</html>"),
        )
        dest = Path(self.tmp.name) / "bad.jpg"
        with self.assertRaises(RuntimeError):
            client.download_file("https://tile.loc.gov/image-services/iiif/x/full/full/0/default.jpg", dest, verify_image=True)
        self.assertFalse(dest.exists())

    def test_dpla_requires_key_and_parses_docs(self):
        client = cli.PoliteHttpClient(
            self.cache,
            sleep_fn=lambda _: None,
            opener=lambda req, timeout=20: FakeResponse(
                json.dumps({
                    "count": 1,
                    "docs": [{
                        "id": "abc",
                        "dataProvider": "Library of Congress",
                        "provider": {"name": "Library of Congress"},
                        "isShownAt": "https://www.loc.gov/item/123/",
                        "sourceResource": {"title": ["Historic Map"], "date": [{"displayDate": "1885"}]},
                    }],
                }).encode()
            ),
        )
        ns = argparse.Namespace(
            query="Iowa", provider="Library of Congress", state=None, type=None,
            year_from=None, year_to=None, limit=5, page=1,
        )
        with self.assertRaises(cli.EthicalAccessError):
            cli.cmd_dpla(ns, client, {})

        res = cli.cmd_dpla(ns, client, {"DPLA_API_KEY": "test_key_1234567890"})
        self.assertEqual(res["total_count"], 1)
        self.assertEqual(res["results"][0]["title"], "Historic Map")
        self.assertEqual(res["results"][0]["date"], "1885")


if __name__ == "__main__":
    unittest.main()
