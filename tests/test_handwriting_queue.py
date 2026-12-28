#!/usr/bin/env python3
"""Offline unit tests for tools/handwriting_queue.py (zero network, zero PII)."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import struct
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent / "tools"))
import handwriting_queue as hq  # noqa: E402


def make_tiny_png(path: Path, width: int = 80, height: int = 40) -> None:
    """Create a valid minimal RGB PNG using stdlib zlib only."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\xf0\xee\xe4" * width for _ in range(height))
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.write_bytes(png)


class HandwritingQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._old_coord = os.environ.get("GENEALOGY_COORD_DIR")
        os.environ["GENEALOGY_COORD_DIR"] = str(self.root / "coord")

    def tearDown(self):
        if self._old_coord is None:
            os.environ.pop("GENEALOGY_COORD_DIR", None)
        else:
            os.environ["GENEALOGY_COORD_DIR"] = self._old_coord
        self.tmp.cleanup()

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = hq.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_refuses_line_without_uncertainty_markup(self):
        rc, _, err = self._run([
            "add", "VR1", "scans/example.png",
            "--line", "Born in Kampen on 13 September 1829",
        ])
        self.assertEqual(rc, 2)
        self.assertIn("uncertainty markup", err)

    def test_add_crop_sheet_and_resolve_lifecycle(self):
        scan = self.root / "sample-register.png"
        make_tiny_png(scan, 100, 50)
        rc, out, err = self._run([
            "add", "VR10", str(scan),
            "--line", "geboren te [?Kampen] den 13 Sept",
            "--readings", "Kampen|Kemp",
            "--box", "0.2,0.3,0.3,0.2",
            "--note", "Final syllable faded near gutter",
            "--who", "agent-a",
        ])
        self.assertEqual(rc, 0, err)
        self.assertIn("U001", out)

        rc_list, out_list, _ = self._run(["list", "--json"])
        self.assertEqual(rc_list, 0)
        items = json.loads(out_list)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["tokens"], ["[?Kampen]"])
        self.assertEqual(items[0]["readings"], ["Kampen", "Kemp"])

        sheet = self.root / "review.html"
        rc_sheet, out_sheet, _ = self._run(["sheet", "--out", str(sheet)])
        self.assertEqual(rc_sheet, 0)
        self.assertIn("1 items", out_sheet)
        html_text = sheet.read_text(encoding="utf-8")
        self.assertIn('<mark class="tok">[?Kampen]</mark>', html_text)
        self.assertIn("uncertain resolve U001", html_text)
        for reading in ("Kampen", "Kemp", "SOMETHING ELSE", "[illegible]"):
            self.assertIn(f"--reading &quot;{reading}&quot;", html_text)

        rc_res, out_res, _ = self._run([
            "resolve", "U001",
            "--reading", "Kampen",
            "--verdict", "confirmed",
            "--by", "owner",
            "--note", "Matches final -de in adjoining entry",
        ])
        self.assertEqual(rc_res, 0)
        self.assertIn("Resolved [U001]", out_res)

        rc_open, out_open, _ = self._run(["list", "--status", "open", "--json"])
        self.assertEqual(rc_open, 0)
        self.assertEqual(json.loads(out_open), [])

    def test_sheet_command_matches_how_the_file_is_used(self):
        """Used without the kit, the sheet must not point at tools/coord.py."""
        item = {"id": "U007", "readings": ['O"Dell', "Odell"]}
        self.assertTrue(hq.resolve_commands(item)[0].startswith("python3 tools/coord.py uncertain resolve U007"))

        alone = self.root / "alone"
        alone.mkdir()
        copy = alone / "handwriting_queue.py"
        copy.write_bytes(Path(hq.__file__).read_bytes())
        spec = importlib.util.spec_from_file_location("hq_alone", copy)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        first = mod.resolve_commands(item)[0]
        self.assertTrue(first.startswith("python3 handwriting_queue.py resolve U007"))
        self.assertIn('--reading "O\\"Dell"', first)


if __name__ == "__main__":
    unittest.main()
