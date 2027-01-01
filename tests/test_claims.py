#!/usr/bin/env python3
"""Offline tests for tools/claims.py: a claim counts only with words that are really in its source. The family is invented."""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import claims  # noqa: E402

BAPTISM = """Baptisms 1870, entry 14
Born 3 March, baptised 20 March:
Lars, son of farmer Ole Solheim
and wife Kari Larsdatter. Born at [?Nordre] Solheim.
"""
CONFIRMATION = "Confirmed 1885: Lars Olsen Solheim, born 3 March 1870, parents Ole Solheim and Kari Larsdatter.\n"
MOTHER = "Kari Larsdatter is the mother of Lars Solheim."
ENTRY = ["--source", "DOC1", "--quote", "Lars, son of farmer Ole Solheim and wife Kari Larsdatter", "--text", "transcripts/baptism.txt",
         "--origin", "Baptism register 1870, entry 14"]
SECOND = ["--source", "DOC3", "--quote", "parents Ole Solheim and Kari Larsdatter", "--text", "transcripts/confirmation.txt",
          "--origin", "Confirmation register 1885"]


class ClaimTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "transcripts").mkdir()
        (self.root / "transcripts" / "baptism.txt").write_text(BAPTISM, encoding="utf-8")
        (self.root / "transcripts" / "confirmation.txt").write_text(CONFIRMATION, encoding="utf-8")
        self.list = self.root / "coord" / "claim-list.jsonl"
        here = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, here)
        for patch in (mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(self.root / "coord")}), mock.patch.object(claims, "project", return_value=self.root)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_tool(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = claims.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def add(self, *argv: str, statement: str = MOTHER, kind: str = "parent") -> tuple[int, str, str]:
        return self.run_tool("add", statement, "--kind", kind, *argv)

    def rows(self) -> list[dict]:
        return claims.load()[0]

    def test_no_quote_no_claim(self):
        for quote in ("   ", "...", "[ ]"):
            code, _, err = self.add("--source", "DOC1", "--quote", quote, "--text", "transcripts/baptism.txt", "--origin", "Baptism register 1870, entry 14")
            self.assertEqual(code, 2)
            self.assertIn("No quote, no claim", err)
        self.assertEqual(self.rows(), [])
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            claims.main(["add", MOTHER, "--kind", "parent", "--source", "DOC1", "--origin", "x"])

    def test_words_from_memory_are_refused(self):
        code, _, err = self.add("--source", "DOC1", "--quote", "Lars, son of Ole Solheim and Kari Larsdatter", "--text", "transcripts/baptism.txt", "--origin", "x")
        self.assertEqual(code, 2, "the page says `farmer Ole Solheim and wife`")
        self.assertIn("Nothing was added", err)
        self.assertEqual(self.rows(), [])

    def test_spaces_line_breaks_and_capitals_do_not_count(self):
        code, out, _ = self.add("--source", "DOC1", "--quote", "LARS,  son of farmer ole solheim\nand wife Kari Larsdatter", "--text", "transcripts/baptism.txt", "--origin", "x")
        self.assertEqual(code, 0)
        self.assertIn("quote found      DOC1  transcripts/baptism.txt:3", out, "the line where the quote begins")
        for quote, why in (("Lars son of farmer Ole Solheim", "a comma counts"), ("ars, son of farmer Ole", "it begins inside a word"),
                           ("son of farmer Ole Sol", "it ends inside a word"), ("Lars ... Kari Larsdatter", "it jumps over words")):
            with self.subTest(why):
                self.assertIsNone(claims.find(quote, BAPTISM))
        self.assertEqual(claims.find("café", "Cafe\u0301 Solheim"), 1, "one sign in two forms is one sign")

    def test_an_unsure_word_is_never_checked(self):
        code, out, _ = self.add("--source", "DOC1", "--quote", "Born at [?Nordre] Solheim", "--text", "transcripts/baptism.txt", "--origin", "x",
                                statement="Lars Solheim was born at Nordre Solheim.", kind="birth")
        self.assertEqual(code, 0)
        self.assertIn("unsure word", out)
        code, _, err = self.run_tool("set", "K001", "proved")
        self.assertEqual((code, self.rows()[0]["state"]), (2, "open"))
        self.assertIn("unsure word", err)
        # An agent that leaves the mark out has decided the word by itself.
        code, _, _ = self.add("--source", "DOC1", "--quote", "Born at Nordre Solheim", "--text", "transcripts/baptism.txt", "--origin", "x",
                              statement="Lars Solheim was born at the farm Nordre Solheim.", kind="birth")
        self.assertEqual(code, 2)

    def test_a_word_that_is_unsure_in_the_text_is_not_found_as_read(self):
        text = "born at [?Kampen] on 13 Sept, son of Anders Weber and Anna [Miller|Muller].\nThe margin names Zwolle."
        for quote in ("Kampen", "Miller", "born at [?Kampen] on 13 Sept", "Anna [Miller|Muller]"):
            with self.subTest(quote):
                marks: list[bool] = []
                self.assertEqual(claims.find(quote, text, marks), 1)
                self.assertEqual(marks, [True], "the words stand in a mark that nobody has settled")
        marks = []
        self.assertEqual(claims.find("son of Anders Weber", text, marks), 1)
        self.assertEqual(marks, [False])
        marks = []
        self.assertEqual(claims.find("Kampen", text + "\nA later hand wrote Kampen clearly.", marks), 3, "the place that somebody could read")
        self.assertEqual(marks, [False])

    def test_no_text_to_check(self):
        code, out, _ = self.add("--source", "DOC9", "--quote", "Lars Solheim, 10, son", "--origin", "Census 1880", statement="Lars Solheim lived at Solheim in 1880.", kind="residence")
        self.assertEqual(code, 0)
        self.assertIn("no text to check", out)
        self.assertEqual(self.run_tool("set", "K001", "proved")[0], 2, "words that nobody can check prove nothing")
        outside = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        self.addCleanup(os.unlink, outside.name)
        outside.write("Lars Solheim, 10, son")
        outside.close()
        for text, words in ((outside.name, "not in this project"), ("transcripts/none.txt", "There is no file")):
            code, _, err = self.add("--source", "DOC9", "--quote", "Lars Solheim, 10, son", "--text", text, "--origin", "Census 1880", statement="Another sentence.", kind="other")
            self.assertEqual(code, 2)
            self.assertIn(words, err)

    def test_a_parent_link_needs_two_origins(self):
        self.assertEqual(self.add(*ENTRY)[0], 0)
        code, _, err = self.run_tool("set", "K001", "proved")
        self.assertEqual(code, 2)
        self.assertIn("two different origins", err)
        # The index of the same entry is no second witness, however its origin is typed.
        code, out, _ = self.run_tool("add", "--to", "K001", "--source", "DOC2", "--quote", "Lars, son of farmer Ole Solheim", "--text", "transcripts/baptism.txt",
                                     "--origin", "baptism register  1870, ENTRY 14")
        self.assertEqual(code, 0)
        self.assertIn("Origins that count (1): Baptism register 1870, entry 14 (DOC1, DOC2: they count as one)", out)
        code, _, err = self.run_tool("set", "K001", "proved")
        self.assertEqual((code, self.rows()[0]["state"]), (2, "open"))
        self.assertIn("(DOC1, DOC2: they count as one)", err)
        self.assertEqual(self.run_tool("add", "--to", "K001", *SECOND)[0], 0)
        code, out, _ = self.run_tool("set", "K001", "proved")
        self.assertEqual((code, self.rows()[0]["state"]), (0, "proved"))
        self.assertIn("Origin 1: Baptism register 1870, entry 14 (DOC1, DOC2: they count as one)", out)
        self.assertIn("Origin 2: Confirmation register 1885 (DOC3)", out)

    def test_an_origin_with_an_unsure_quote_does_not_count(self):
        self.add(*ENTRY)
        self.run_tool("add", "--to", "K001", "--source", "DOC4", "--quote", "[?Nordre] Solheim", "--text", "transcripts/baptism.txt", "--origin", "A farm book")
        self.assertEqual(self.run_tool("set", "K001", "proved")[0], 2)

    def test_one_origin_with_a_reason(self):
        self.add(*ENTRY)
        code, out, _ = self.run_tool("set", "K001", "proved", "--one-origin-because", "The other registers of the parish burned in 1901.")
        self.assertEqual(code, 0)
        self.assertIn("One origin is enough, because: The other registers of the parish burned in 1901.", out)
        self.assertIn("burned in 1901", self.run_tool("check", "K001")[1], "the reason is shown every time")
        # Another kind of claim needs one quote that was found.
        self.add(*SECOND, statement="Lars Solheim was confirmed in 1885.", kind="other")
        self.assertEqual(self.run_tool("set", "K002", "proved")[0], 0)

    def test_a_refuted_claim_stays_and_stops_the_next_agent(self):
        self.add(*ENTRY)
        self.assertEqual(self.run_tool("set", "K001", "refuted")[0], 2, "a refuted claim needs its reason")
        self.assertEqual(self.run_tool("set", "K001", "refuted", "--why", "This Lars died in 1871. Ours married in 1895.")[0], 0)
        code, _, err = self.add(*SECOND, statement="kari larsdatter is the  mother of Lars Solheim.")
        self.assertEqual((code, len(self.rows())), (2, 1))
        self.assertIn("K001 says this already. It is refuted: This Lars died in 1871.", err)
        self.run_tool("add", "--to", "K001", *SECOND)
        code, _, err = self.run_tool("set", "K001", "proved")
        self.assertEqual((code, self.rows()[0]["state"]), (2, "refuted"), "two origins do not undo a refutation")
        self.assertIn("set K001 open --why", err)
        self.assertEqual(self.run_tool("set", "K001", "open")[0], 2)
        self.assertEqual(self.run_tool("set", "K001", "open", "--why", "The burial of 1871 is of another Lars, of the farm Bakken.")[0], 0)
        self.assertEqual(self.run_tool("set", "K001", "proved")[0], 0)
        self.assertEqual([h["what"] for h in self.rows()[0]["history"]], ["open -> refuted", "refuted -> open", "open -> proved"])
        self.assertIn("This Lars died in 1871", self.run_tool("check", "K001", "--full")[1], "the old reason is never lost")

    def test_a_review_never_changes_the_state(self):
        self.add(*ENTRY)
        self.run_tool("add", "--to", "K001", *SECOND)
        for who, kind, verdict in (("gemini-reviewer", "ai", "agreed"), ("codex-reviewer", "ai", "agreed"), ("the owner", "person", "disagreed")):
            code, out, _ = self.run_tool("review", "K001", "--reviewer", who, "--kind", kind, "--verdict", verdict, "--notes", "Read the scan.")
            self.assertEqual(code, 0)
            self.assertIn("K001 stays open", out)
        claim = self.rows()[0]
        self.assertEqual((claim["state"], [r["kind"] for r in claim["reviews"]]), ("open", ["ai", "ai", "person"]))
        self.assertIn("Review: the owner (person) disagreed", self.run_tool("check")[1], "a reviewer who disagrees is always shown")
        # And no number of reviews stands in for the second origin.
        self.add(*ENTRY, statement="Ole Solheim is the father of Lars Solheim.")
        self.run_tool("review", "K002", "--reviewer", "gemini-reviewer", "--kind", "ai", "--verdict", "agreed")
        self.assertEqual(self.run_tool("set", "K002", "proved")[0], 2)

    def test_check_finds_a_text_that_changed(self):
        self.add(*ENTRY)
        self.run_tool("add", "--to", "K001", *SECOND)
        self.run_tool("set", "K001", "proved")
        self.assertEqual(self.run_tool("check")[0], 0)
        (self.root / "transcripts" / "baptism.txt").write_text(BAPTISM.replace("Kari Larsdatter", "Karen Larsdatter"), encoding="utf-8")
        code, out, _ = self.run_tool("check")
        self.assertEqual(code, 1)
        self.assertIn("quote not found  DOC1", out)
        self.assertIn("PROBLEM: It is proved, and it does not meet the rule any more.", out)
        code, out, _ = self.run_tool("check", "--json")
        found = json.loads(out)
        self.assertEqual((code, found["claims"][0]["sources"][0]["answer"], found["broken_lines"]), (1, "quote not found", []))
        # The way out is a new copy of the words. The first copy stays in the history.
        code, _, _ = self.run_tool("add", "--to", "K001", "--source", "DOC1", "--quote", "wife Karen Larsdatter", "--text", "transcripts/baptism.txt", "--origin", "Baptism register 1870, entry 14")
        self.assertEqual((code, self.run_tool("check")[0]), (0, 0))
        claim = self.rows()[0]
        self.assertEqual(len(claim["sources"]), 2)
        self.assertEqual(claim["history"][-1]["was"]["quote"], ENTRY[3])

    def test_a_transcript_on_another_branch_is_no_alarm(self):
        self.add(*ENTRY)
        self.run_tool("add", "--to", "K001", *SECOND)
        self.run_tool("set", "K001", "proved")
        (self.root / "transcripts" / "baptism.txt").unlink()  # this worktree does not have the file
        code, out, _ = self.run_tool("check")
        self.assertEqual(code, 0)
        self.assertIn("no text to check DOC1  transcripts/baptism.txt is not in this folder", out)
        self.assertNotIn("PROBLEM", out)
        self.run_tool("set", "K001", "open", "--why", "To look again.")
        self.assertEqual(self.run_tool("set", "K001", "proved")[0], 2, "prove a claim in the folder that has its transcripts")

    def test_places_in_the_scan(self):
        (self.root / "scans").mkdir()
        for name in ("a.png", "b.png"):
            (self.root / "scans" / name).write_bytes(b"\x89PNG\r\n\x1a\n" + name.encode())
        rc, _, err = self.add(*ENTRY, "--place", "scans/a.png", "box=120,400,550,60")
        self.assertEqual((rc, self.rows()), (2, []))
        self.assertIn("does not lie on the page", err)
        self.assertIn("Nothing was added.", err)
        rc, out, _ = self.add(*ENTRY, "--place", "scans/b.png", "label=fol. 7", "box=0.1,0.8,0.8,0.1", "--place", "scans/a.png", "box=0.1,0,0.8,0.1", "--place", "scans/a.png", "box=0.1,0,0.8,0.1")
        self.assertEqual(rc, 0)
        self.assertIn("Origins that count (1)", out, "an entry that runs over two pages is one origin")
        places = self.rows()[0]["sources"][0]["places"]
        self.assertEqual([(p["image"], p.get("page_label")) for p in places], [("scans/b.png", "fol. 7"), ("scans/a.png", None)], "in the order of reading, each one once")
        self.assertIn("Place : scans/b.png (fol. 7), box 0.1,0.8,0.8,0.1\n", self.run_tool("check", "--full")[1])
        self.assertNotIn("Place", self.run_tool("check")[1], "the short list stays short")

        again = ["add", "--to", "K001", *ENTRY]
        self.assertIn("2 place(s) in the scan stay", self.run_tool(*again)[2])
        self.assertEqual(self.rows()[0]["sources"][0]["places"], places, "the same source again loses no place")

        (self.root / "scans" / "a.png").write_bytes(b"\x89PNG\r\n\x1a\ncleaned")
        rc, out, _ = self.run_tool("check")
        self.assertEqual(rc, 0, "the words still stand in the transcript")
        self.assertIn("Place : scans/a.png. THE SCAN CHANGED", out)
        self.assertNotIn("b.png", out)
        found = json.loads(self.run_tool("check", "--json")[1])["claims"][0]["sources"][0]
        self.assertEqual(found["places_now"], ["same", "changed"])
        self.assertNotIn("places_now", self.rows()[0]["sources"][0], "the answer of today is not kept")

        self.run_tool(*again, "--place", "scans/a.png")
        self.assertEqual([p["image"] for p in self.rows()[0]["sources"][0]["places"]], ["scans/a.png"])
        self.assertEqual(self.rows()[0]["history"][-1]["what"], "places of DOC1 replaced")
        self.run_tool(*again, "--place", "none")
        self.assertNotIn("places", self.rows()[0]["sources"][0])
        self.assertEqual(len(self.rows()[0]["history"][1]["was"]["places"]), 2, "the history has the old ones")

    def test_places_of_another_program_that_are_broken(self):
        self.add(*ENTRY)
        row = self.rows()[0]
        for places, lines in (([{"image": 5}, "x"], 2), ("x", 1), (7, 1), ({"image": "a"}, 1), ([], 0), (None, 0)):
            with self.subTest(places=places):
                row["sources"][0]["places"] = places
                self.list.write_text(json.dumps(row) + "\n", encoding="utf-8")
                rc, out, _ = self.run_tool("check", "--full")
                self.assertEqual((rc, out.count("a place that cannot be read")), (0, lines))

    def test_summary_by_generation(self):
        for number, (generation, sentence) in enumerate(((3, "Claim of generation three."), (1, "Claim of generation one."), (None, "Claim without a generation."),
                                                         (1, "A second claim of generation one.")), 1):
            more = [] if generation is None else ["--generation", str(generation)]
            self.assertEqual(self.add(*SECOND, *more, statement=sentence, kind="other")[0], 0, sentence)
        self.run_tool("set", "K002", "proved")
        self.run_tool("set", "K001", "refuted", "--why", "Another man of the same name.")
        code, out, _ = self.run_tool("summary", "--json")
        got = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(got["generations"], [{"generation": 1, "open": 1, "proved": 1, "refuted": 0}, {"generation": 3, "open": 0, "proved": 0, "refuted": 1},
                                              {"generation": None, "open": 1, "proved": 0, "refuted": 0}])
        self.assertEqual([c["id"] for c in got["open"]], ["K004", "K003"], "nearest to the start person first")
        text = self.run_tool("summary")[1]
        self.assertIn("Refuted: do not prove these again:\n  [K001] generation 3, other: Claim of generation three. (Another man of the same name.)", text)
        self.assertEqual(self.add(*SECOND, "--generation", "-1", statement="A claim before the start person.", kind="other")[0], 2)

    def test_a_broken_line_is_never_written_over(self):
        self.add(*ENTRY)
        with self.list.open("a", encoding="utf-8") as fh:
            fh.write('{"id": "K002", "statement": "The computer stopped in the mid\n')
        before = self.list.read_bytes()
        for argv in (("add", "A new claim.", "--kind", "other", *SECOND), ("set", "K001", "refuted", "--why", "x"), ("review", "K001", "--reviewer", "a", "--kind", "ai", "--verdict", "agreed")):
            code, _, err = self.run_tool(*argv)
            self.assertEqual(code, 2)
            self.assertIn("Line 2 of claim-list.jsonl cannot be read", err)
        self.assertEqual(self.list.read_bytes(), before)
        code, out, _ = self.run_tool("check")
        self.assertEqual(code, 1)
        self.assertIn("Line 2", out)

    def test_wrong_use_says_what_to_do(self):
        self.add(*ENTRY)
        for argv, words in ((("add", "A sentence.", "--to", "K001", *SECOND), "Leave out the sentence"), (("add", "--to", "K009", *SECOND), "There is no claim K009"),
                            (("add", "A sentence without a kind.", *SECOND), "one sentence and its kind"), (("set", "K009", "proved"), "There is no claim K009")):
            code, _, err = self.run_tool(*argv)
            self.assertEqual(code, 2)
            self.assertIn(words, err)
        _, _, err = self.add(*SECOND, statement="Lars Solheim, son of Ole, was confirmed in 1885.", kind="other")
        self.assertIn("A parent link is a claim of its own", err)
        self.assertEqual(self.run_tool("summary")[0], 0)

    def test_the_list_is_one_line_for_each_claim(self):
        self.add(*ENTRY)
        self.add(*SECOND, statement="Lars Solheim was confirmed in 1885.", kind="other")
        self.run_tool("set", "K002", "proved")
        lines = self.list.read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(line)["id"] for line in lines], ["K001", "K002"])
        self.assertEqual(list(self.list.parent.glob("*.tmp")), [], "the new file took the place of the old one")


class ProjectTests(unittest.TestCase):
    def test_a_transcript_is_named_from_the_top_of_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp).resolve()
            (top / "transcripts").mkdir()
            (top / "transcripts" / "baptism.txt").write_text(BAPTISM, encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(top)], check=True)
            here = Path.cwd()
            os.chdir(top / "transcripts")
            try:
                with mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(top / "coord")}), contextlib.redirect_stdout(io.StringIO()) as out:
                    code = claims.main(["add", "Lars Solheim was baptised on 20 March.", "--kind", "other", "--source", "DOC1", "--quote", "baptised 20 March",
                                        "--text", "baptism.txt", "--origin", "Baptism register 1870, entry 14"])
            finally:
                os.chdir(here)
            self.assertEqual(code, 0)
            self.assertIn("quote found      DOC1  transcripts/baptism.txt:2", out.getvalue())


if __name__ == "__main__":
    unittest.main()
