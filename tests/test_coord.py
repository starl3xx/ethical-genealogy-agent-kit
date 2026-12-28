#!/usr/bin/env python3
"""Offline unit tests for tools/coord.py."""
from __future__ import annotations

import contextlib
import io
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import coord  # noqa: E402


class CoordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_env = os.environ.get("GENEALOGY_COORD_DIR")
        os.environ["GENEALOGY_COORD_DIR"] = self.tmp.name

    def tearDown(self):
        if self.old_env is None:
            os.environ.pop("GENEALOGY_COORD_DIR", None)
        else:
            os.environ["GENEALOGY_COORD_DIR"] = self.old_env
        self.tmp.cleanup()

    def run_cmd(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = coord.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_familysearch_hard_locked_by_default(self):
        rc, out, _ = self.run_cmd(["turn", "status", "familysearch.org"])
        self.assertEqual(rc, 2)
        self.assertIn("LOCKED", out)

        rc, _, err = self.run_cmd(["turn", "clear", "familysearch.org"])
        self.assertEqual(rc, 2)
        self.assertIn("--force", err)

    def test_claim_overlap_and_release(self):
        rc, out, _ = self.run_cmd(["claim", "1880 Dubuque Census", "--people", "14,15", "--who", "agent-a"])
        self.assertEqual(rc, 0)
        self.assertIn("[C001]", out)

        rc, _, err = self.run_cmd(["claim", "Dubuque City Directory", "--people", "14", "--who", "agent-b"])
        self.assertEqual(rc, 0)
        self.assertIn("WARNING: Person overlap (#14)", err)

        rc, out, _ = self.run_cmd(["release", "C001", "--status", "done", "--note", "complete"])
        self.assertEqual(rc, 0)
        self.assertIn("-> done", out)

    def test_reserve_increments_and_releases(self):
        rc1, out1, _ = self.run_cmd(["reserve", "US", "3", "--who", "agent-a", "--note", "census"])
        self.assertEqual(rc1, 0)
        self.assertIn("US1..US3", out1)

        rc2, out2, _ = self.run_cmd(["reserve", "US", "2", "--who", "agent-b", "--note", "deeds"])
        self.assertEqual(rc2, 0)
        self.assertIn("US4..US5", out2)

        rc3, out3, _ = self.run_cmd(["release-reservation", "R002"])
        self.assertEqual(rc3, 0)
        self.assertIn("Released [R002]", out3)

    def test_negative_search_and_dead_end_require_positive_control(self):
        rc, _, err = self.run_cmd(
            ["log", "search", "1880 Census", "Dubuque, IA", "Smyth", "--result", "none"]
        )
        self.assertEqual(rc, 2)
        self.assertIn("--control", err)

        rc, out, _ = self.run_cmd(
            [
                "log", "search", "1880 Census", "Dubuque, IA", "Smyth",
                "--result", "none", "--control", "John Smith found sheet 12A",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertIn("logged", out)

        rc, out, _ = self.run_cmd(
            ["log", "read", "1880 Census Dubuque", "12A", "Line 14: John Smith age 42"]
        )
        self.assertEqual(rc, 0)

        rc, out, _ = self.run_cmd(["log", "seen", "Dubuque", "1880"])
        self.assertEqual(rc, 0)
        self.assertIn("Smyth", out)
        self.assertIn("John Smith", out)

        rc, out, _ = self.run_cmd(
            [
                "dead-end", "Smith", "John Smith b. 1835 Ohio",
                "--archive", "1880 Dubuque Census",
                "--control", "Target John Smith b. 1838 NY sheet 12A",
                "--summary", "Different birthplace and spouse.",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertIn("[D001]", out)

    def test_turn_refusal_locks_after_two_strikes(self):
        rc, out, _ = self.run_cmd(["turn", "refused", "archive.example.org", "--why", "HTTP 429"])
        self.assertEqual(rc, 0)
        self.assertIn("CLOSED", out)

        rc, out, _ = self.run_cmd(["turn", "refused", "archive.example.org", "--why", "Cloudflare 403"])
        self.assertEqual(rc, 0)
        self.assertIn("LOCKED", out)

        rc, _, err = self.run_cmd(["turn", "run", "archive.example.org", "--gap", "0", "--", "echo", "hi"])
        self.assertEqual(rc, 2)
        self.assertIn("LOCKED", err)

        rc, _, _ = self.run_cmd(["turn", "clear", "archive.example.org"])
        self.assertEqual(rc, 0)
        rc, out, _ = self.run_cmd(["turn", "status", "archive.example.org"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "open")

    def test_blind_prep_strips_png_and_jpeg_metadata(self):
        # PNG with secret tEXt chunk
        ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        png = (
            b"\x89PNG\r\n\x1a\n"
            + ch(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
            + ch(b"tEXt", b"Note\0spoiler-surname")
            + ch(b"IDAT", zlib.compress(b"\0\0"))
            + ch(b"IEND", b"")
        )
        img = Path(self.tmp.name) / "scan.png"
        img.write_bytes(png)

        rc, out, _ = self.run_cmd(
            ["blind-request", "US14", str(img), "--question", "Read line 3 surname", "--who", "agent-a"]
        )
        self.assertEqual(rc, 0)
        self.assertIn("[B001]", out)

        blind_dir = Path(self.tmp.name) / "blind-out"
        key_file = Path(self.tmp.name) / "key.json"
        rc, _, _ = self.run_cmd(["blind-prep", "B001", str(blind_dir), "--key", str(key_file)])
        self.assertEqual(rc, 0)
        stripped = (blind_dir / "01.png").read_bytes()
        self.assertTrue(stripped.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertNotIn(b"spoiler-surname", stripped)

        # JPEG with COM comment segment
        com_payload = b"secret-exif-hint"
        jpg = (
            b"\xff\xd8"
            + b"\xff\xfe" + struct.pack(">H", len(com_payload) + 2) + com_payload
            + b"\xff\xda\x00\x02\x00\xff\xd9"
        )
        j_src = Path(self.tmp.name) / "scan.jpg"
        j_dst = Path(self.tmp.name) / "stripped.jpg"
        j_src.write_bytes(jpg)
        coord.strip_image_metadata(j_src, j_dst)
        self.assertNotIn(b"secret-exif-hint", j_dst.read_bytes())
        self.assertTrue(j_dst.read_bytes().startswith(b"\xff\xd8"))

        rc, out, _ = self.run_cmd(
            ["blind-resolve", "B001", "--reviewer", "provider-b", "--verdict", "agreed", "--notes", "Matches"]
        )
        self.assertEqual(rc, 0)
        self.assertIn("agreed", out)

    def test_check_detects_spoofed_images_and_path_leaks_and_snapshot_works(self):
        sandbox = Path(self.tmp.name) / "sandbox"
        (sandbox / "media").mkdir(parents=True)
        (sandbox / "media" / "fake.jpg").write_text("<html>403 Forbidden</html>", encoding="utf-8")
        (sandbox / "notes.md").write_text("Leaked path: /Users/alice/secret/file.txt\n", encoding="utf-8")

        errors = coord.scan_files_for_issues(sandbox)
        self.assertTrue(any("INVALID IMAGE MAGIC BYTES" in e for e in errors))
        self.assertTrue(any("LEAK (absolute_macos_path)" in e for e in errors))

        board = Path(self.tmp.name) / "RESEARCH_BOARD.md"
        rc, _, _ = self.run_cmd(["snapshot", "--out", str(board)])
        self.assertEqual(rc, 0)
        txt = board.read_text(encoding="utf-8")
        self.assertIn("<!-- COORD:START -->", txt)
        self.assertIn("familysearch.org", txt)


if __name__ == "__main__":
    unittest.main()
