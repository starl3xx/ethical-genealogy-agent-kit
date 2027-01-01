#!/usr/bin/env python3
"""Offline unit tests for tools/coord.py."""
from __future__ import annotations

import contextlib
import io
import os
import struct
import subprocess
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

    def test_people_only_archives_are_locked_with_every_subdomain(self):
        for site in ("matricula-online.eu", "https://data.matricula-online.eu/en/", "www.freebmd.org.uk", "archion.de", "WWW.ScotlandsPeople.gov.uk", "api.familysearch.org",
                     "https://www.filae.com?q=martin", "www.filae.com.", "https://en.geneanet.org:443/", "iiif-antenati.cultura.gov.it", "dam-antenati.cultura.gov.it",
                     "images.findagrave.com", "www.ancestry.co.uk", "https://www.ancestrylibrary.com/search", "www.myheritage.nl"):
            rc, out, _ = self.run_cmd(["turn", "status", site])
            self.assertEqual((rc, "hard lock" in out), (2, True), site)
        rc, _, err = self.run_cmd(["turn", "run", "data.matricula-online.eu", "--", sys.executable, "-c", "raise SystemExit(7)"])
        self.assertEqual(rc, 2)
        self.assertIn("AI agents", err)
        for site in ("notfilae.com", "archion.de.example.org", "myancestry.com", "archive.org", "www.cultura.gov.it"):
            self.assertNotIn("LOCKED", self.run_cmd(["turn", "status", site])[1], site)

    def test_the_pause_can_stand_before_or_after_the_site(self):
        for args in (["archive.org", "--gap", "0"], ["archive.org", "--gap=0"], ["--gap", "0", "archive.org"], ["archive.org", "--gap", "0.1"]):
            for dashes in (["--"], []):
                rc, _, err = self.run_cmd(["turn", "run", *args, *dashes, sys.executable, "-c", "raise SystemExit(7)"])
                self.assertEqual(rc, 7, f"{args} {dashes} {err}")
        self.assertEqual(self.run_cmd(["turn", "run", "archive.org", "--gap", "soon", "--", "ls"])[0], 2)

    def test_a_person_can_open_a_lock_and_old_records_get_one(self):
        self.assertEqual(self.run_cmd(["turn", "clear", "www.freereg.org.uk"])[0], 2)
        self.assertEqual(self.run_cmd(["turn", "clear", "www.freereg.org.uk", "--force"])[0], 0)
        self.assertEqual(self.run_cmd(["turn", "status", "freereg.org.uk"])[0], 0, "the choice of a person stays")
        turns = coord.coord_dir() / "research-log" / "turns"
        for before in ('"refusals": 0', '"refusals": 0, "hard_lock": false'):  # an ordinary "turn clear" also wrote false
            (turns / "filae.com.json").write_text('{"site": "filae.com", "last": 5, "until": 0, %s}' % before, encoding="utf-8")
            self.assertEqual(self.run_cmd(["turn", "status", "filae.com"])[0], 2, "a record from before the list gets the lock")
        (turns / "www.filae.com.json").write_text('{"site": "www.filae.com", "refusals": 0, "last": 5}', encoding="utf-8")
        self.assertNotIn("www.filae.com", self.run_cmd(["turn", "list"])[1].replace("https://www.filae.com", ""), "one line for one lock")
        self.run_cmd(["turn", "clear", "familysearch.org", "--force"])
        self.assertEqual(self.run_cmd(["turn", "status", "www.familysearch.org"])[0], 0, "all hosts open together")

    def test_an_image_with_a_location_gives_a_warning(self):
        def tiff(order: str, degrees: int) -> bytes:
            mark = b"II*\x00" if order == "<" else b"MM\x00*"
            ifd0 = struct.pack(order + "HHHIII", 1, 0x8825, 4, 1, 26, 0)  # one field: where the GPS block is
            gps = struct.pack(order + "HHHIII", 1, 2, 5, 3, 44, 0)  # one field: the latitude
            return mark + struct.pack(order + "I", 8) + ifd0 + gps + struct.pack(order + "6I", degrees, 1, 0, 1, 0, 1)

        def jpeg(block: bytes) -> bytes:
            return b"\xff\xd8\xff\xe0\x00\x04ab\xff\xe1" + struct.pack(">H", len(block) + 2) + block + b"\xff\xda\x00\x02\xff\xd9"

        def png(kind: bytes, block: bytes) -> bytes:
            return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4s", len(block), kind) + block + b"\x00" * 4

        def webp(block: bytes) -> bytes:
            return b"RIFF" + struct.pack("<I", 100) + b"WEBPVP8 " + struct.pack("<I", 3) + b"abc\x00EXIF" + struct.pack("<I", len(block)) + block

        xmp = b'http://ns.adobe.com/xap/1.0/\x00<rdf:Description exif:GPSLatitude="41,52.5N"/>'
        for order in "<>":
            here, empty = tiff(order, 41), tiff(order, 0)
            for name, raw in {"jpeg": jpeg(b"Exif\x00\x00" + here), "png": png(b"eXIf", here), "webp": webp(here), "tiff": here, "xmp": jpeg(xmp),
                              "fill bytes": jpeg(b"Exif\x00\x00" + here).replace(b"\xff\xe1", b"\xff\xff\xff\xe1", 1)}.items():
                self.assertTrue(coord.image_has_location(raw), name)
            for name, raw in {"empty": jpeg(b"Exif\x00\x00" + empty), "none": jpeg(b"Exif\x00\x00"), "cut off": here[:40], "text": b"GPSLatitude=41"}.items():
                self.assertFalse(coord.image_has_location(raw), name)

        box = Path(self.tmp.name) / "photos"
        box.mkdir()
        (box / "home.jpg").write_bytes(jpeg(b"Exif\x00\x00" + tiff("<", 41)))
        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual(rc, 0, "a warning, not an error: a photo of a grave may need its place")
        self.assertIn("1 image(s) say where they were taken", out)
        self.assertIn("home.jpg", out)

        for argv in (["init", "-q"], ["add", "-A"]):
            (box / "José.jpg_original").write_bytes((box / "home.jpg").read_bytes())
            subprocess.run(["git", *argv], cwd=box, check=True, capture_output=True)
        out = self.run_cmd(["check", "--root", str(box)])[1]
        self.assertIn("2 image(s) say where they were taken", out, "names with accents, and the copy that exiftool keeps")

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

    def test_a_gap_in_the_records_stays_with_the_not_found(self):
        search = ["log", "search", "Church register", "Kampen", "Weber 1821-1826", "--result", "none", "--control", "Jan Smit, 1822"]
        self.assertIn('--missing "1824"', self.run_cmd(search)[1])
        self.assertEqual(self.run_cmd([*search, "--missing", "none"])[1], "logged\n")
        self.assertNotIn("NOT COVERED", "".join(self.run_cmd(["log", *c])[1] for c in (["seen", "weber"], ["recent"], ["grid"])))
        rc, out, _ = self.run_cmd([*search, "--missing", " 1824,\n the volume is lost "])
        self.assertEqual((rc, out), (0, 'logged. This "not found" does not cover: 1824, the volume is lost. Nobody is ruled out there.\n'))
        self.assertIn("-> none [NOT COVERED: 1824, the volume is lost]", self.run_cmd(["log", "seen", "weber"])[1])
        self.assertIn("-> none [NOT COVERED: 1824, the volume is lost]", self.run_cmd(["log", "recent"])[1])
        self.run_cmd([*search, "--missing", "1824, the volume is lost"])
        self.run_cmd(["log", "search", "Church register", "Kampen", "Smit", "--result", "found", "--missing", "pages 40-52"])
        self.assertIn("  NOT COVERED: 1824, the volume is lost; pages 40-52\n", self.run_cmd(["log", "grid"])[1])
        dead = ["dead-end", "Weber", "Jan Weber b. 1790", "--control", "Jan Smit, 1822", "--summary", "x", "--archive"]
        rc, out, _ = self.run_cmd([*dead, "church  Register"])
        self.assertEqual(rc, 0)
        self.assertIn("did not cover: 1824, the volume is lost. This dead end says nothing about that part.", out)
        self.assertNotIn("NOTE", self.run_cmd([*dead, "Another archive"])[1])

    def test_an_unfinished_search_is_no_not_found(self):
        search = ["log", "search", "Church register", "Kampen", "Weber 1821-1826", "--result"]
        rc, out, err = self.run_cmd([*search, "unfinished"])
        self.assertEqual(rc, 2)
        self.assertIn("what is left to search", err)
        self.assertEqual(self.run_cmd([*search, "unfinished", "--missing", "none"])[0], 2, "then it is finished")
        rc, out, _ = self.run_cmd([*search, "unfinished", "--missing", "1825 and 1826"])
        self.assertEqual(rc, 0)
        self.assertIn("Left to search: 1825 and 1826.", out)
        for cmd in (["seen", "weber"], ["recent"]):
            self.assertIn('-> UNFINISHED (so this is no "not found") [LEFT TO SEARCH: 1825 and 1826]', self.run_cmd(["log", *cmd])[1])
        self.assertIn("1 unfinished (last ", self.run_cmd(["log", "grid"])[1])
        self.assertIn("NOT COVERED: 1825 and 1826 (unfinished)\n", self.run_cmd(["log", "grid"])[1])
        dead = ["dead-end", "Weber", "Jan Weber b. 1790", "--control", "Jan Smit, 1822", "--summary", "x", "--archive", "Church register"]
        rc, _, err = self.run_cmd(dead)
        self.assertEqual(rc, 2)
        self.assertIn("is unfinished", err)
        self.run_cmd([*search, "refused", "--kind", "captcha"])
        self.assertIn("(unfinished)", self.run_cmd(["log", "grid"])[1], "a refused search finishes nothing")
        self.run_cmd([*search, "none", "--control", "Jan Smit, 1822", "--missing", "none"])
        self.assertNotIn("NOT COVERED", self.run_cmd(["log", "grid"])[1], "somebody finished it")
        self.assertEqual(self.run_cmd(dead)[0], 0)

    def test_the_grid_shows_what_was_read_and_the_gaps(self):
        for page in ("12", "13", "14", "18", "flyleaf", "13"):
            self.run_cmd(["log", "read", "Kampen baptisms 1829", page, "x"])
        self.run_cmd(["log", "read", "Zwolle marriages 1830", "4", "x"])
        self.run_cmd(["log", "search", "Open Archives", "Kampen", "Weber 1829", "--result", "found"])
        self.run_cmd(["log", "search", "Open Archives", "Kampen", "Weber 1830", "--result", "refused", "--kind", "captcha"])
        rc, out, _ = self.run_cmd(["log", "grid"])
        self.assertEqual(rc, 0)
        self.assertIn("Kampen baptisms 1829: 5 page(s): 12-14, 18, flyleaf  NOT READ between them: 15-17", out)
        self.assertIn("Zwolle marriages 1830: 1 page(s): 4\n", out, "one page has no gap")
        self.assertIn("Open Archives | Kampen: 1 found, 1 refused", out, "a refused search is not counted as found or as none")
        self.assertIn("A page that nobody logged counts as not read", out)
        rc, out, _ = self.run_cmd(["log", "grid", "zwolle", "--json"])
        self.assertEqual([r["register"] for r in __import__("json").loads(out)["registers"]], ["Zwolle marriages 1830"])
        self.assertEqual(coord.page_ranges([3, 1, 2, 2, 9]), "1-3, 9")
        for page in ("1", "012", "12", "4000123", "\u00b2", ""):  # a far image number, a number written twice, a sign that is no number
            self.run_cmd(["log", "read", "Film 7", page, "x"])
        row = next(r for r in coord.read_grid(coord.read_jsonl(Path(self.tmp.name) / "research-log" / "pages.jsonl"), [], ["film 7"])["registers"])
        self.assertEqual((row["count"], row["pages"], row["gaps"]), (4, "1, 12, 4000123, \u00b2", "4,000,120 pages"))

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
        self.assertIn("They do not settle the word", out)
        self.assertIn('"probable" at most', out)
        for verdict, say in (("disagreed", "Give it to a person"), ("inconclusive", "Nothing is settled")):
            self.assertIn(say, self.run_cmd(["blind-resolve", "B001", "--reviewer", "provider-b", "--verdict", verdict])[1])
        self.assertIn("still not settled", self.run_cmd(["blind-prep", "B001", str(blind_dir)])[1])

    def test_check_finds_the_name_of_a_living_person_in_a_tracked_file(self):
        shared, box = Path(self.tmp.name), Path(self.tmp.name) / "family"
        (box / "site").mkdir(parents=True)
        (box / "site" / "index.html").write_text("<p>Anders Solheim came in 1880.</p>\n<p>His great-granddaughter <b>Ingrid</b> Solheim lives in Bergen.</p>\n", encoding="utf-8")
        (box / "private").mkdir()
        (box / "private" / "notes.md").write_text("Solheim, Ingrid\n", encoding="utf-8")
        (box / "draft.md").write_text("Ingrid Solheim\n", encoding="utf-8")
        git = lambda *argv: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *argv], cwd=box, check=True, capture_output=True)  # noqa: E731
        git("init", "-q")
        git("add", "site", "private")

        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual(rc, 0, "no list: the check stays green")
        self.assertEqual(out.count("No list of living people yet"), 1)
        self.assertIn('python3 tools/living.py add "Given Surname"', out)

        import living
        living.add(shared, [{"given": "Ingrid", "surname": "Solheim"}])
        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual(rc, 1)
        self.assertIn("ERROR: LIVING PERSON (I... S...): site/index.html:2", out)
        self.assertIn("ERROR: LIVING PERSON (I... S...): private/notes.md:1", out)
        self.assertNotRegex(out, "Ingrid|Solheim", "the name is hidden, because the result of a check gets shared")
        self.assertNotIn("draft.md", out, "only the files that Git tracks")
        self.assertIn("Nobody has tested the scan here", out)

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(living.main(["private", "private"]), 0)
        self.assertEqual(living.canary(shared), [])
        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual((rc, out.count("LIVING PERSON")), (1, 1))
        self.assertIn("1 file(s) not checked: a person said that these paths may name living people (private).", out)
        self.assertNotIn("Nobody has tested the scan", out)

        (box / "site" / "index.html").write_text("<p>Anders Solheim came in 1880.</p>\n", encoding="utf-8")
        self.assertEqual(self.run_cmd(["check", "--root", str(box)])[0], 0)

        (box / "living-people.json").write_text("{}", encoding="utf-8")
        git("add", "living-people.json")
        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual(rc, 1)
        self.assertIn("THE LIST OF LIVING PEOPLE IS IN GIT: living-people.json", out)

        (shared / "living-people.json").rename(shared / "away.json")
        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual(rc, 1, "a list that was here and is gone is an error, not \"no list yet\"")
        self.assertRegex(out, "ERROR: LIVING PEOPLE: .*is not there")
        (shared / "living-people.json").write_text("{", encoding="utf-8")
        rc, out, _ = self.run_cmd(["check", "--root", str(box)])
        self.assertEqual(rc, 1, "a list that cannot be read is an error, not a green check")
        self.assertIn("ERROR: LIVING PEOPLE: The list of living people", out)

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
