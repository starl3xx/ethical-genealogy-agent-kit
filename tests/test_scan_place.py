#!/usr/bin/env python3
"""Offline tests for tools/scan_place.py: a place in a scan is a real page of a real file, and it says when the file changed. The people are invented."""
from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import scan_place  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "places"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20


def tiff(pages: int, order: str = "<", big: bool = False, loop: bool = False) -> bytes:
    """A TIFF that has only its list of pages."""
    head = (b"II" if order == "<" else b"MM") + (struct.pack(order + "HHHQ", 43, 8, 0, 16) if big else struct.pack(order + "HI", 42, 8))
    size, out = (8 + 20 + 8 if big else 2 + 12 + 4), head
    for n in range(pages):
        after = len(head) + size * (n + 1) if n + 1 < pages else len(head) if loop else 0
        out += (struct.pack(order + "Q", 1) + b"\0" * 20 + struct.pack(order + "Q", after)) if big else (struct.pack(order + "H", 1) + b"\0" * 12 + struct.pack(order + "I", after))
    return out


def packed_pdf(pages: int) -> bytes:
    """A PDF whose page tree lies in a packed stream, as many programs write it."""
    parts = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count %d /Kids [] >>" % pages]
    head = b"1 0 2 %d " % (len(parts[0]) + 1)
    data = zlib.compress(head + b" ".join(parts))
    return (b"%%PDF-1.5\n5 0 obj\n<< /Type /ObjStm /N 2 /First %d /Filter /FlateDecode /Length %d >>\nstream\n" % (len(head), len(data)) + data
            + b"\nendstream\nendobj\n6 0 obj\n<< /Type /XRef /Root 1 0 R >>\nstream\n\nendstream\nendobj\n")


class PlaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        (self.root / "scans").mkdir(parents=True)
        here = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, here)

    def put(self, name: str, raw: bytes) -> str:
        (self.root / "scans" / name).write_bytes(raw)
        return f"scans/{name}"

    def read(self, *words: str) -> dict:
        return scan_place.read(list(words), self.root)

    def refused(self, says: str, *words: str) -> None:
        with self.subTest(words=words):
            with self.assertRaises(scan_place.BadPlace) as caught:
                self.read(*words)
            self.assertIn(says, str(caught.exception))

    def test_the_examples_for_other_programs(self):
        doc = json.loads((FIXTURES / "places.json").read_text(encoding="utf-8"))
        for source, expect in zip(doc["sources"], doc["expect"]):
            self.assertEqual([scan_place.now(p, ROOT) for p in source["places"]], expect)
        for place in [p for s in doc["sources"][:2] for p in s["places"]]:
            words = [str(ROOT / place["image"]), *([f"page={place['page']}"] if "page" in place else []), *([f"label={place['page_label']}"] if "page_label" in place else []),
                     "box=" + ",".join(map(str, place["box"]))]
            self.assertEqual(scan_place.read(words, ROOT), place, "the tool makes the same place from the same words")
        changed = scan_place.in_words(doc["sources"][-1]["places"][0], "changed")
        self.assertIn("THE SCAN CHANGED", changed)
        self.assertNotIn("box", changed)

    def test_the_pages_of_a_file(self):
        for name, raw, pages in (
            ("two.pdf", (FIXTURES / "register-two-pages.pdf").read_bytes(), ("pdf", 2)), ("packed.pdf", packed_pdf(7), ("pdf", 7)), ("empty.pdf", b"%PDF-1.4\n", ("pdf", 0)),
            ("a.tif", tiff(3), ("tiff", 3)), ("b.tif", tiff(2, ">"), ("tiff", 2)), ("c.tif", tiff(4, big=True), ("tiff", 4)), ("loop.tif", tiff(3, loop=True), ("tiff", 0)),
            ("cut.tif", tiff(3)[:30], ("tiff", 0)), ("a.png", PNG, ("png", 1)), ("b.webp", b"RIFF\0\0\0\0WEBPVP8 ", ("webp", 1)), ("page.pdf", b"<!doctype html>", ("", 1)),
        ):
            with self.subTest(name=name):
                self.assertEqual(scan_place.pages_of(self.root / self.put(name, raw)), pages)

    def test_a_pdf_that_was_changed_later(self):
        raw = (FIXTURES / "register-two-pages.pdf").read_bytes() + b"\n2 0 obj\n<< /Type /Pages /Count 5 /Kids [] >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n"
        self.assertEqual(scan_place.pdf_pages(raw), 5, "the last version of the page tree counts")

    def test_a_page_is_named_when_there_are_several(self):
        pdf, tif, png, lost = self.put("r.pdf", packed_pdf(3)), self.put("r.tif", tiff(2)), self.put("r.png", PNG), self.put("lost.pdf", b"%PDF-1.4\n")
        self.refused("has 3 pages. Say which one", pdf)
        self.refused("has 2 pages. Say which one", tif, "box=0,0,1,1")
        self.refused("so there is no page 4", pdf, "page=4")
        self.refused("so there is no page 2", png, "page=2")
        self.refused("Nobody could count the pages", lost)
        self.assertEqual(self.read(lost, "page=9")["page"], 9, "nobody can check it, so the word of the agent counts")
        for bad in ("0", "-1", "7v", "1.5"):
            self.refused("count from 1", pdf, f"page={bad}")
        self.assertEqual(self.read(pdf, "page=3", "label= fol.  7v ")["page_label"], "fol. 7v")
        self.assertNotIn("page", self.read(png, "page=1"), "one page needs no number")
        self.assertEqual(set(self.read(png)), {"image", "sha256"}, "the whole page")

    def test_a_box_lies_on_the_page(self):
        png = self.put("r.png", PNG)
        self.assertEqual(self.read(png, "box=0.1, 0.2,0.3,0.4")["box"], [0.1, 0.2, 0.3, 0.4])
        self.assertEqual(self.read(png, "box=0,0,1,1")["box"], [0, 0, 1, 1])
        for bad in ("120,400,550,60", "-0.1,0,1,1", "0.5,0,0.6,1", "0,0.5,1,0.6", "0.1,0.1,0,0.1", "0.1,0.1,0.1,-0.1"):
            self.refused("does not lie on the page", png, f"box={bad}")
        for bad in ("0.1,0.2,0.3", "a,b,c,d", "nan,0,1,1", "0,0,inf,1", "0.1,0.2,0.3,0.4,0.5"):
            self.refused("four numbers", png, f"box={bad}")

    def test_only_a_scan_in_the_project(self):
        png = self.put("r.png", PNG)
        outside = self.root.parent / "outside.png"
        outside.write_bytes(PNG)
        (self.root / "scans" / "link.png").symlink_to(outside)
        (self.root / "scans" / "inner.png").symlink_to(self.root / png)
        for name in ("../outside.png", str(outside), "scans/link.png"):
            self.refused("is not in this project", name)
        self.refused("There is no file", "scans")
        self.refused("There is no file", "scans/nobody.png")
        self.refused("no image and no PDF", self.put("list.txt", b"Lars, son of Ole"))
        self.assertEqual(self.read("scans/inner.png")["image"], png, "a link inside the project names the real file")
        self.assertEqual(self.read(str(self.root / png))["image"], png)
        self.refused("is not clear here", png, "Ole is the father of Lars.")
        self.refused("is not clear here", png, "page=1", "page=2")

    def test_is_it_still_the_same_scan(self):
        place = self.read(self.put("r.png", PNG), "box=0.1,0.2,0.3,0.4")
        self.assertEqual(scan_place.now(place, self.root), "same")
        (self.root / "scans" / "r.png").write_bytes(PNG + b"cleaned")
        self.assertEqual(scan_place.now(place, self.root), "changed")
        (self.root / "scans" / "r.png").unlink()
        self.assertEqual(scan_place.now(place, self.root), "not here")
        self.assertIn("box 0.1,0.2,0.3,0.4", scan_place.in_words(place, "not here"))
        for bad in (None, "x", 7, {}, {**place, "image": "../outside.png"}, {**place, "sha256": "x"}, {**place, "box": [0, 0, 2, 2]}, {**place, "box": ["a"] * 4},
                    {**place, "box": 5}, {**place, "page": 0}, {**place, "page": True}, {**place, "page_label": 3}):
            with self.subTest(bad=bad):
                self.assertEqual(scan_place.now(bad, self.root), "not readable")
                self.assertIn("cannot be read", scan_place.in_words(bad, "not readable"))


if __name__ == "__main__":
    unittest.main()
