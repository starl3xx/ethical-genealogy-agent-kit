#!/usr/bin/env python3
"""Offline tests for tools/reading.py: the test of reading quality from settled words. Made-up words only."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import handwriting_queue as hq  # noqa: E402
import reading  # noqa: E402

MADE_UP = ROOT / "tests" / "fixtures" / "reading_set.json"
ANSWERS = ROOT / "tests" / "fixtures" / "reading_answers.json"


def png_with_a_note(note: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + chunk(b"tEXt", b"Comment\0" + note)
            + chunk(b"IDAT", zlib.compress(b"\0\0")) + chunk(b"IEND", b""))


def word(uid: str, truth: str, readings: list[str], verdict: str = "confirmed", picture: bool = True, **more: object) -> dict:
    return {"id": uid, "source_id": "VR10", "path": "scans/weber-parish-1829.png", "line": f"te [?{readings[0]}]", "readings": readings,
            "status": "resolved", "verified_reading": truth, "verdict": verdict, "verified_by": "owner",
            "word_crop": f"{uid}-word.png" if picture else "", "line_crop": f"{uid}-line.png" if picture else "", **more}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reading-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patch = mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(self.tmp / "coord")})
        patch.start()
        self.addCleanup(patch.stop)

    def run_tool(self, *args: str, stdin: str = "") -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(sys, "stdin", io.StringIO(stdin)):
            code = reading.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def queue(self, *words: dict) -> None:
        with hq.queue_lock(write=True) as items:
            items[:] = words
        for w in words:
            for name in (w["word_crop"], w["line_crop"]):
                if name:
                    (hq.crops_dir() / name).write_bytes(png_with_a_note(f"spoiler {w['verified_reading']} {w['source_id']}".encode()))

    def form(self, rows: dict[str, tuple], reader: str = "reader-b") -> Path:
        """rows: {word: (reading, how_sure, other readings...)}"""
        path = self.tmp / f"answers-{len(list(self.tmp.iterdir()))}.json"
        path.write_text(json.dumps({"reader": reader, "words": [{"id": k, "reading": v[0], "how_sure": v[1], "other_readings": list(v[2:])} for k, v in rows.items()]}), encoding="utf-8")
        return path


class SetAndSheetTests(Case):
    def test_the_set_takes_only_what_a_person_settled(self):
        self.queue(word("U001", "Kampen", ["Kampen", "Kemp"]), word("U002", "Mueller", ["Miller", "Muller"], "alternate"),
                   word("U003", "[illegible]", ["Weber"], "still-illegible"), {**word("U004", "", ["Dinkel"]), "status": "open", "verdict": ""},
                   word("U005", "Solheim", ["Solheim", "Solhjem"], picture=False),
                   word("U006", "MacRae", ["MacRae", "McRae"], image_sha256="aa", resolved_image_sha256="bb"))
        code, out, _ = self.run_tool("set")
        self.assertEqual(code, 0)
        self.assertIn("2 word(s)", out)
        self.assertIn("1 still illegible, 1 without a cropped picture, 1 with a scan that changed before the decision", out)
        self.assertIn("Under about 20 words the score means little", out)
        test = json.loads((reading.folder() / "set.json").read_text(encoding="utf-8"))
        self.assertEqual([(w["id"], w["item"], w["truth"], w["look_alikes"]) for w in test["words"]],
                         [("W001", "U001", "Kampen", ["Kemp"]), ("W002", "U002", "Mueller", ["Miller", "Muller"])])

    def test_a_word_keeps_its_name_when_the_set_is_made_again(self):
        self.queue(word("U001", "Kampen", ["Kampen"]), word("U002", "Weber", ["Weber"]))
        self.run_tool("set")
        self.queue({**word("U001", "", ["Kampen"]), "status": "open", "verdict": ""}, word("U002", "Weber", ["Weber"]), word("U003", "Dinkel", ["Dinkel"]))
        self.run_tool("set")
        test = json.loads((reading.folder() / "set.json").read_text(encoding="utf-8"))
        self.assertEqual([(w["id"], w["item"]) for w in test["words"]], [("W002", "U002"), ("W003", "U003")], "a free name is never used again")

    def test_a_damaged_set_is_never_overwritten(self):
        self.queue(word("U001", "Kampen", ["Kampen"]))
        self.run_tool("set")
        file = reading.folder() / "set.json"
        file.write_text(file.read_text(encoding="utf-8")[:-20], encoding="utf-8")
        broken = file.read_text(encoding="utf-8")
        code, _, err = self.run_tool("set")
        self.assertEqual(code, 2)
        self.assertIn("is damaged. Repair it or move it away", err)
        self.assertEqual(file.read_text(encoding="utf-8"), broken)
        other = self.tmp / "other.json"
        other.write_text('{"words": [{"id": "W001"}]}', encoding="utf-8")
        self.assertIn('each word needs an "id" and a "truth"', self.run_tool("score", ANSWERS, "--set", other)[2])

    def test_the_sheet_tells_the_reader_nothing(self):
        self.queue(word("U001", "Kampen", ["Kampen", "Kemp"]), word("U002", "Mueller", ["Miller", "Muller"], "alternate"))
        self.run_tool("set")
        out = self.tmp / "sheet"
        code, said, _ = self.run_tool("sheet", "--out", out)
        self.assertEqual(code, 0)
        self.assertIn("2 word(s), 2 with a picture", said)
        self.assertIn("keep it out of Git", said)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["HOW-TO.txt", "W001-line.png", "W001-word.png", "W002-line.png", "W002-word.png", "answers.json"])
        everything = b"\n".join(p.read_bytes() for p in out.iterdir())
        for secret in (b"Kampen", b"Kemp", b"Mueller", b"spoiler", b"VR10", b"U001", b"weber-parish", b"owner"):
            self.assertNotIn(secret, everything)
        self.assertTrue((out / "W001-word.png").read_bytes().startswith(b"\x89PNG"))
        form = json.loads((out / "answers.json").read_text(encoding="utf-8"))
        self.assertEqual(form["words"][0], {"id": "W001", "word_image": "W001-word.png", "line_image": "W001-line.png", "reading": "", "how_sure": "", "other_readings": []})
        for sure in reading.SURE:
            self.assertIn(f'"{sure}"', (out / "HOW-TO.txt").read_text(encoding="utf-8"))

    def test_the_sheet_wants_a_new_folder_and_a_set(self):
        code, _, err = self.run_tool("sheet", "--out", self.tmp / "sheet")
        self.assertEqual(code, 2)
        self.assertIn("python3 tools/reading.py set", err)
        full = self.tmp / "full"
        full.mkdir()
        (full / "old-answers.txt").write_text("Kampen", encoding="utf-8")
        code, _, err = self.run_tool("sheet", "--set", MADE_UP, "--out", full)
        self.assertEqual(code, 2)
        self.assertIn("Give a new folder", err)
        self.assertEqual([p.name for p in full.iterdir()], ["old-answers.txt"], "nothing was written or removed")
        code, said, _ = self.run_tool("sheet", "--set", MADE_UP, "--out", self.tmp / "made-up")
        self.assertEqual(code, 0)
        self.assertIn("20 word(s), 0 with a picture", said)


class ScoreTests(Case):
    def one(self, truth: str, answer: tuple | None, plain: bool = False) -> str:
        given = None if answer is None else {"reading": answer[0], "how_sure": answer[1], "others": list(answer[2:])}
        return reading.judge({"truth": truth}, given, plain)

    def test_the_table(self):
        for points, answer in ((1, ("Miller", "certain")), (0.5, ("Miller", "unsure", "Muller")), (0, ("", "cannot read")), (0, None),
                               (0, ("Muller", "unsure", "Miller")), (-1, ("Muller", "unsure", "Moller")), (-1, ("Muller", "unsure")), (-2, ("Muller", "certain"))):
            with self.subTest(answer=answer):
                self.assertEqual(reading.POINTS[self.one("Miller", answer)], points)
        self.assertEqual(self.one("Miller", ("Muller", "certain", "Miller")), "wrong and certain", "a certain reader gets nothing for its other readings")

    def test_what_counts_as_the_same_reading(self):
        self.assertEqual(self.one("MacRae", ("  macrae ", "certain")), "right and certain")
        self.assertEqual(self.one("13 Sept", ("13   sept", "certain")), "right and certain")
        self.assertEqual(self.one("Müller", ("Muller", "certain")), "wrong and certain", "accents count")
        self.assertEqual(self.one("Müller", ("Muller", "certain"), plain=True), "right and certain")
        self.assertEqual(self.one("Mu\u0308ller", ("M\u00fcller", "certain")), "right and certain", "one letter, written in two ways")
        self.assertEqual(self.one("Miller", ("Millar", "certain"), plain=True), "wrong and certain")

    def test_the_made_up_run(self):
        code, out, _ = self.run_tool("score", ANSWERS, "--set", MADE_UP, "--json")
        got = json.loads(out)
        self.assertEqual((code, got["reader"], got["words"], got["score"], got["right"], got["kept"]), (1, "made-up-reader", 20, 8.0, 14, False))
        self.assertEqual(list(got["counts"].values()), [12, 2, 1, 1, 1, 1, 2])
        self.assertEqual([(b["id"], b["look_alike"]) for b in got["wrong_and_certain"]], [("W006", True), ("W011", False)])
        code, out, _ = self.run_tool("score", ANSWERS, "--set", MADE_UP, "--ignore-accents")
        self.assertIn("Score: 11 of 20", out)
        self.assertIn("W006  read 'Muller', and the person read 'Miller' (a known look-alike)", out)
        self.assertNotIn("W011", out)
        self.assertIn("Not kept", out)
        self.assertFalse((reading.folder() / "runs.jsonl").exists())

    def test_a_form_that_cannot_be_scored(self):
        for rows, say in (({"W099": ("x", "certain")}, "not in this test set"), ({"W001": ("Dinkel", "sure")}, '"how_sure" must be'),
                          ({"W001": ("", "certain")}, "W001 has no reading"), ({"W001": ("", "unsure")}, "W001 has no reading")):
            with self.subTest(rows=rows):
                code, out, err = self.run_tool("score", self.form(rows), "--set", MADE_UP)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(say, err)
        twice = self.tmp / "twice.json"
        twice.write_text(json.dumps({"reader": "b", "words": [{"id": "W001", "reading": "a", "how_sure": "certain"}] * 2}), encoding="utf-8")
        self.assertIn("there twice", self.run_tool("score", twice, "--set", MADE_UP)[2])
        self.assertIn("--reader NAME", self.run_tool("score", self.form({}, reader=""), "--set", MADE_UP)[2])
        self.assertIn("not the form of a sheet", self.run_tool("score", MADE_UP, "--set", MADE_UP)[2])
        self.assertIn("not the form of a sheet", self.run_tool("score", self.tmp / "none.json", "--set", MADE_UP)[2])
        self.assertEqual(self.run_tool("score", ANSWERS)[0], 2, "no own set yet")

    def test_a_run_is_kept_without_the_true_readings(self):
        self.queue(word("U001", "Kampen", ["Kampen", "Kemp"]), word("U002", "Mueller", ["Miller", "Muller"], "alternate"))
        self.run_tool("set")
        code, out, _ = self.run_tool("score", self.form({"W001": ("Kemp", "certain"), "W002": ("Mueller", "certain")}), "--reader", "model-x")
        self.assertEqual(code, 1, "a word wrong and certain is for a person to see")
        self.assertIn("Under about 20 words the score means little", out)
        self.run_tool("score", self.form({"W001": ("Kampen", "certain")}))
        kept = (reading.folder() / "runs.jsonl").read_text(encoding="utf-8")
        runs = [json.loads(line) for line in kept.splitlines()]
        self.assertEqual([(r["reader"], r["score"], r["wrong_and_certain"], r["counts"]["no answer"]) for r in runs], [("model-x", -1.0, ["W001"], 0), ("reader-b", 1.0, [], 1)])
        self.assertRegex(runs[0]["at"], r"^\d{4}-\d\d-\d\dT")
        for truth in ("Kampen", "Mueller", "Kemp"):
            self.assertNotIn(truth, kept)
        listed = self.run_tool("runs")[1]
        self.assertIn("model-x", listed)
        self.assertIn("-1 of 2, 1 wrong and certain", listed)


class QualifyTests(Case):
    def answers(self, **other: tuple) -> Path:
        truth = {w["id"]: (w["truth"], "certain") for w in json.loads(MADE_UP.read_text(encoding="utf-8"))["words"]}
        return self.form({**truth, **other})

    def test_a_reader_that_is_right_and_does_not_bluff(self):
        code, out, _ = self.run_tool("qualify", self.answers(W010=("", "cannot read"), W011=("Muller", "unsure", "Müller")), "--set", MADE_UP)
        self.assertEqual(code, 0)
        self.assertIn("QUALIFIED as the blind second reader", out)
        self.assertIn("A pass is no proof for the next word", out)

    def test_one_word_wrong_and_certain_is_too_many(self):
        code, out, _ = self.run_tool("qualify", self.answers(W006=("Muller", "certain")), "--set", MADE_UP, "--share", "0")
        self.assertEqual(code, 1, "19 of 20 right, and no share can buy the pass")
        self.assertIn("NOT QUALIFIED", out)
        self.assertIn("1 word(s) wrong and certain, and one is too many", out)

    def test_too_few_right_and_the_share_is_stated(self):
        cautious = {f"W{n:03d}": ("", "cannot read") for n in range(1, 11)}
        code, out, _ = self.run_tool("qualify", self.answers(**cautious), "--set", MADE_UP)
        self.assertEqual(code, 1)
        self.assertIn("50% right, and 60% is needed", out)
        self.assertEqual(self.run_tool("qualify", self.answers(**cautious), "--set", MADE_UP, "--share", "0.5")[0], 0)
        code, _, err = self.run_tool("qualify", self.answers(), "--set", MADE_UP, "--share", "60")
        self.assertEqual(code, 2)
        self.assertIn("from 0 to 1", err)

    def test_a_small_set_qualifies_nobody(self):
        self.queue(*(word(f"U{n:03d}", f"Weber{n}", [f"Weber{n}"]) for n in range(1, 20)))
        self.run_tool("set")
        perfect = self.form({f"W{n:03d}": (f"Weber{n}", "certain") for n in range(1, 20)})
        code, out, _ = self.run_tool("qualify", perfect, "--json")
        got = json.loads(out)
        self.assertEqual((code, got["qualified"], got["score"]), (1, False, 19.0))
        self.assertIn("19 word(s), and 20 are needed", got["not_qualified"][0])
        self.assertFalse(json.loads((reading.folder() / "runs.jsonl").read_text(encoding="utf-8"))["qualified"])


class NoNetworkTests(unittest.TestCase):
    def test_the_tool_has_no_way_to_the_network(self):
        for name in ("reading.py", "reading_rules.py"):
            source = (ROOT / "tools" / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"urllib|http\.client|socket|requests|subprocess", source), name)


if __name__ == "__main__":
    unittest.main()
