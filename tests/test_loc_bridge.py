#!/usr/bin/env python3
"""Offline unit tests for tools/loc_bridge.py and bundled LoC ethical-access CLI."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "skills" / "library-of-congress-ethical-access" / "tests"))

import loc_bridge  # noqa: E402
from test_loc_archive_cli import LocArchiveCliTests  # noqa: E402,F401


class LocBridgeCoordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_coord = os.environ.get("GENEALOGY_COORD_DIR")
        os.environ["GENEALOGY_COORD_DIR"] = self.tmp.name

    def tearDown(self):
        if self.old_coord is None:
            os.environ.pop("GENEALOGY_COORD_DIR", None)
        else:
            os.environ["GENEALOGY_COORD_DIR"] = self.old_coord
        self.tmp.cleanup()

    def test_honors_coord_lock_on_www_loc_gov(self):
        turns_dir = Path(self.tmp.name) / "research-log" / "turns"
        turns_dir.mkdir(parents=True)
        (turns_dir / "www.loc.gov.json").write_text(
            json.dumps({"refusals": 2, "why": "Cloudflare challenge"}),
            encoding="utf-8",
        )
        self.assertIn("LOCKED", loc_bridge.coord_lock_reason("www.loc.gov") or "")

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = loc_bridge.main(["chronam", "--query", "Dubuque"])
        self.assertEqual(rc, 2)
        payload = json.loads(err.getvalue())
        self.assertEqual(payload["error_type"], "CoordSiteLockedError")

    def test_doctor_works_when_www_loc_locked(self):
        turns_dir = Path(self.tmp.name) / "research-log" / "turns"
        turns_dir.mkdir(parents=True)
        (turns_dir / "www.loc.gov.json").write_text(
            json.dumps({"refusals": 2, "why": "Cloudflare challenge"}),
            encoding="utf-8",
        )
        cache_dir = Path(self.tmp.name) / "cache"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = loc_bridge.main(["--cache-dir", str(cache_dir), "doctor"])
        self.assertEqual(rc, 0, err.getvalue())
        payload = json.loads(out.getvalue())
        self.assertIn("config", payload)
        self.assertIn("direct_loc_api_ready", payload)


if __name__ == "__main__":
    unittest.main()
