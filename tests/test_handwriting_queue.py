#!/usr/bin/env python3
"""Offline unit tests for tools/handwriting_queue.py (zero network, zero PII)."""
from __future__ import annotations

import hashlib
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
from unittest import mock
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
        self.assertTrue(hq.resolve_commands(item)[0][1].startswith("python3 tools/coord.py uncertain resolve U007"))

        alone = self.root / "alone"
        alone.mkdir()
        copy = alone / "handwriting_queue.py"
        copy.write_bytes(Path(hq.__file__).read_bytes())
        spec = importlib.util.spec_from_file_location("hq_alone", copy)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        reading, first = mod.resolve_commands(item)[0]
        self.assertEqual(reading, 'O"Dell')
        self.assertTrue(first.startswith("python3 handwriting_queue.py resolve U007"))
        self.assertIn('--reading "O\\"Dell"', first)

    def test_readings_come_clean_out_of_the_markup(self):
        tokens = hq.extract_uncertain_tokens("[?Kampen?] [illegible|Miller] [Miller | Muller?] [illegible: torn]")
        self.assertEqual(len(tokens), 4)
        self.assertEqual(hq.readings_from_tokens(tokens), ["Kampen", "Miller", "Muller"])

    def test_crop_boxes_stay_on_the_page(self):
        word, line = hq.crop_rects((0.2, 0.4, 0.2, 0.1), 1000, 500)
        self.assertEqual((word, line), ((150, 177, 450, 272), (0, 157, 1000, 292)))
        self.assertEqual(hq.crop_rects((200, 200, 200, 50), 1000, 500), (word, line))
        self.assertEqual(hq.crop_rects((0.9, 0.9, 1, 1), 1000, 500)[1][2:], (1000, 500))
        with self.assertRaisesRegex(ValueError, "outside the 1000x500 image"):
            hq.crop_rects((2000, 10, 50, 50), 1000, 500)

    def test_a_damaged_queue_is_never_overwritten(self):
        queue = hq.queue_path()
        add = ["add", "VR1", "scan.png", "--line", "te [?Kampen]"]
        self.assertEqual(self._run(add)[0], 0)
        for broken in (queue.read_text(encoding="utf-8")[:-9], '{"id": "U001"}'):
            queue.write_text(broken, encoding="utf-8")
            with self.assertRaisesRegex(SystemExit, "is damaged"):
                self._run(add)
            self.assertEqual(queue.read_text(encoding="utf-8"), broken)

    # --- a decision is bound to the image ---------------------------------------------------------------

    def _queued(self, *more: str) -> Path:
        scan = self.root / "register-page.png"
        make_tiny_png(scan, 100, 50)
        rc, _, err = self._run(["add", "VR10", str(scan), "--line", "geboren te [Kampen|Kemp]", *more])
        self.assertEqual(rc, 0, err)
        return scan

    def _item(self) -> dict:
        return json.loads(self._run(["list", "--status", "all", "--json"])[1])[0]

    def test_a_decision_keeps_the_hash_of_the_image(self):
        scan = self._queued()
        first = hashlib.sha256(scan.read_bytes()).hexdigest()
        self.assertEqual((self._item()["image_sha256"], self._item()["image_changed"]), (first, ""))
        self.assertEqual(self._run(["resolve", "U001", "--reading", "Kampen"])[0], 0)
        self.assertEqual(self._item()["resolved_image_sha256"], first)
        self.assertNotIn("changed", self._run(["list", "--status", "resolved"])[1])
        make_tiny_png(scan, 120, 60)  # the file is another one after the decision
        self.assertIn("the scan changed after this decision", self._run(["list", "--status", "resolved"])[1])

    def test_a_changed_image_stops_the_decision_until_a_person_says_so(self):
        scan = self._queued()
        make_tiny_png(scan, 120, 60)
        self.assertIn("[the scan changed after the word was queued: look again]", self._run(["list"])[1])
        sheet = self.root / "review.html"
        self._run(["sheet", "--out", str(sheet)])
        self.assertIn("The scan changed after the word was queued. The pictures here can show the old file.", sheet.read_text(encoding="utf-8"))
        rc, out, err = self._run(["resolve", "U001", "--reading", "Kampen"])
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("--image-changed-ok", err)
        self.assertEqual((self._item()["status"], self._item()["verified_reading"]), ("open", ""), "nothing was decided")
        self.assertEqual(self._run(["resolve", "U001", "--reading", "Kampen", "--image-changed-ok"])[0], 0)
        item = self._item()
        self.assertEqual(item["resolved_image_sha256"], hashlib.sha256(scan.read_bytes()).hexdigest())
        self.assertNotEqual(item["resolved_image_sha256"], item["image_sha256"])
        self.assertEqual(item["image_changed"], "", "the decision is bound to the file that the person saw")

    def test_an_item_from_before_the_hash_works_as_before(self):
        scan = self._queued()
        with hq.queue_lock(write=True) as items:
            for key in ("image_sha256", "image_file", "iiif"):
                del items[0][key]
        make_tiny_png(scan, 120, 60)
        self.assertNotIn("changed", self._run(["list"])[1])
        self.assertEqual(self._run(["resolve", "U001", "--reading", "Kampen"])[0], 0)
        self.assertEqual(self._run(["list", "--status", "resolved"])[0], 0)
        self._run(["add", "ZQ11", "scans/not-here.png", "--line", "te [?Kampen]"])
        self.assertEqual(json.loads(self._run(["list", "--json"])[1])[0]["image_sha256"], "", "a scan that is not here has no hash")
        self.assertEqual(self._run(["resolve", "U002", "--reading", "Kampen"])[0], 0)

    def test_the_better_copy_of_the_page_is_bound_too(self):
        self._queued()
        page = hq.crops_dir() / "U001-page.jpg"
        page.write_bytes(b"\xff\xd8\xff first copy")
        with hq.queue_lock(write=True) as items:
            items[0].update(page_crop=page.name, page_box=[0.1, 0.1, 0.2, 0.1], page_sha256=hq.sha256_of(page))
        self.assertEqual(self._item()["image_changed"], "")
        page.write_bytes(b"\xff\xd8\xff another copy")
        self.assertEqual(self._item()["image_changed"], "the page copy changed after the word was queued")
        self.assertEqual(self._run(["resolve", "U001", "--reading", "Kemp"])[0], 2)

    # --- a word on a IIIF scan can be cited -------------------------------------------------------------

    def test_cite_builds_a_link_and_an_annotation_and_opens_nothing(self):
        self._queued("--box", "0.2,0.3,0.3,0.2", "--iiif", "https://iiif.example.org/iiif/3/register-7/info.json")
        self.assertEqual(self._item()["iiif"], "https://iiif.example.org/iiif/3/register-7")
        with mock.patch("socket.socket", side_effect=AssertionError("cite must not open anything")):
            rc, out, _ = self._run(["cite", "U001", "--json"])
            self.assertEqual(rc, 0)
            found = json.loads(out)
            self.assertEqual(found["region"], "https://iiif.example.org/iiif/3/register-7/pct:20,30,30,20/max/0/default.jpg")
            note = found["annotation"]
            self.assertEqual((note["@context"], note["type"]), ("http://www.w3.org/ns/anno.jsonld", "Annotation"))
            self.assertEqual(note["target"], {
                "type": "SpecificResource", "source": "https://iiif.example.org/iiif/3/register-7/full/max/0/default.jpg",
                "selector": {"type": "FragmentSelector", "conformsTo": "http://www.w3.org/TR/media-frags/", "value": "xywh=percent:20,30,30,20"}})
            self.assertEqual([b["value"] for b in note["body"][0]["items"]], ["Kampen", "Kemp"], "an open word has no reading yet")
            self.assertIn("Not settled", note["body"][1]["value"])
            self.assertNotIn("creator", note)

            self._run(["resolve", "U001", "--reading", "Kampen", "--by", "owner"])
            rc, out, _ = self._run(["cite", "U001"])
            self.assertIn("https://iiif.example.org/iiif/3/register-7/pct:20,30,30,20/max/0/default.jpg\n", out)
            self.assertIn("nothing was opened", out)
            settled = json.loads(out[out.index("{"):])
            self.assertEqual(settled["body"][0], {"type": "TextualBody", "purpose": "describing", "format": "text/plain", "value": "Kampen"})
            self.assertEqual(settled["body"][1]["value"], "Verdict: confirmed, by owner.")
            self.assertEqual(settled["creator"], {"type": "Person", "name": "owner"})
            self.assertRegex(settled["id"], r"^urn:uuid:[0-9a-f-]{36}$")
            self.assertNotEqual(settled["id"], note["id"])

    def test_cite_keeps_a_small_word_small(self):
        item = {"status": "open", "readings": ["Kampen"]}
        found = hq.citation(item, "https://iiif.example.org/p1", (0.31256, 0.4, 0.0812, 0.9))
        self.assertTrue(found["region"].endswith("/pct:31.26,40,8.12,60/max/0/default.jpg"), "two decimals, and never past the edge of the page")

    def test_what_cite_and_iiif_refuse(self):
        for address in ("http://iiif.example.org/iiif/3/p1", "iiif.example.org/p1", "https://iiif.example.org/p1?token=1", "https://iiif.example.org/p1#x", "https://iiif.example.org"):
            with self.subTest(address=address):
                rc, _, err = self._run(["add", "VR1", "scan.png", "--line", "te [?Kampen]", "--iiif", address])
                self.assertEqual(rc, 2)
                self.assertIn("https://", err)
        self.assertEqual(self._run(["list", "--json"])[1].strip(), "[]", "a refused word is not in the queue")
        self._run(["add", "VR1", "scan.png", "--line", "te [?Kampen]", "--box", "120,80,200,60"])
        rc, _, err = self._run(["cite", "U001"])
        self.assertEqual(rc, 2)
        self.assertIn("has no IIIF address", err)
        rc, _, err = self._run(["cite", "U001", "--iiif", "https://iiif.example.org/p1"])
        self.assertEqual(rc, 2)
        self.assertIn("as shares of the page", err)
        self.assertEqual(self._run(["cite", "U001", "--iiif", "http://iiif.example.org/p1", "--box", "0.1,0.1,0.1,0.1"])[0], 2)
        rc, out, _ = self._run(["cite", "U001", "--iiif", "https://iiif.example.org/p1", "--box", "0.1,0.2,0.05,0.02", "--json"])
        self.assertEqual((rc, json.loads(out)["region"]), (0, "https://iiif.example.org/p1/pct:10,20,5,2/max/0/default.jpg"))
        self.assertEqual(self._run(["cite", "U009"])[0], 2)


if __name__ == "__main__":
    unittest.main()
