#!/usr/bin/env python3
"""Offline tests for tools/reading_rules.py: the order of a register, and what a correction step changed. Made-up words only."""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import reading  # noqa: E402
import reading_rules as rules  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="reading-rules-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def run_tool(self, *args: str, stdin: str = "") -> tuple[int, str, str]:
        """Through reading.py, as the docs say it."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(sys, "stdin", io.StringIO(stdin)):
            code = reading.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class OrderTests(Case):
    def flags(self, text: str) -> list[tuple[int, str]]:
        return [(f["line"], f["kind"]) for f in rules.check_order(rules.read_entries(text))]

    def test_a_date_that_is_not_between_its_neighbours(self):
        book = "entry, date\n12, 1829-09-03\n13, 1829-09-12\n14, 1829-11-30\n15, 1829-10-03\n16, 1829-10-05\n"
        self.assertEqual(self.flags(book), [(4, "date")], "only the odd one, and not the good date after it")
        code, out, _ = self.run_tool("order", stdin=book)
        self.assertEqual(code, 1)
        self.assertIn("entry 14 (1829-11-30) is not between the entry before (1829-09-12) and the entry after (1829-10-03)", out)
        self.assertIn("A flag is a question, not an error", out)
        self.assertNotIn("1829-09-30", out, "it corrects nothing")

    def test_a_register_in_order(self):
        book = self.tmp / "book.txt"
        book.write_text("# baptisms\n1, 1829-03-01\n2, 1829-03-?\n3, 1829-03-20\n4, 1829-??-??\n5, 1829\n6, ?\n7, 1829-12-30\n1, 1830-01-02\n2, 1830-01-02\n", encoding="utf-8")
        code, out, _ = self.run_tool("order", book)
        self.assertEqual(code, 0, out)
        self.assertIn("9 entries", out)
        self.assertIn("no proof", out)

    def test_an_unsure_day_is_still_held_by_its_month(self):
        self.assertEqual(self.flags("1, 1829-03-10\n2, 1829-05-?\n3, 1829-03-20\n"), [(2, "date")])
        self.assertEqual(self.flags("1, 1829-03-10\n2, 1829-03-?\n3, 1829-03-20\n"), [])

    def test_two_in_the_wrong_order_and_nothing_says_which(self):
        got = rules.check_order(rules.read_entries("1, 1829-12-01\n2, 1829-01-05\n3, 1829-01-09\n"))
        self.assertEqual(len(got), 1)
        self.assertIn("entry 2 (1829-01-05) is earlier than entry 1 (1829-12-01), which stands before it. One of the two is a question", got[0]["text"])

    def test_the_running_number(self):
        got = [f["text"] for f in rules.check_order(rules.read_entries("14; 1829-03-01\n16; 1829-03-02\n16; 1829-03-03\n20\t1829-03-04\n12, 1829-03-05\n, 1829-03-06\n"))]
        self.assertEqual(got, ["after entry 14 comes 16: 15 is missing, or a number was misread", "the entry number 16 comes twice",
                               "after entry 16 comes 20: 17 to 19 are missing, or a number was misread", "after entry 20 comes 12: the number goes back"])
        self.assertEqual(self.flags("40, 1829-12-30\n1, 1829-12-31\n"), [(2, "number")], "a new start in the same year is a question")

    def test_a_day_that_the_calendar_does_not_have(self):
        code, out, _ = self.run_tool("order", "--json", stdin="1, 1829-02-28\n2, 1829-02-30\n3, 1829-13-01\n4, 1829-03-02\n")
        self.assertEqual(code, 1)
        self.assertEqual([(f["line"], f["kind"]) for f in json.loads(out)["flags"]], [(2, "calendar"), (3, "calendar")])

    def test_lines_that_it_cannot_read(self):
        for text in ("1, 30 Nov. 1829\n", "No. 4, 1829-03-01\n", "1829-03-01\n", "1, 1829-3-1\n"):
            with self.subTest(text=text):
                code, out, err = self.run_tool("order", stdin=text)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("1829-03-?", err)
        code, _, err = self.run_tool("order", self.tmp / "no-such-file.txt")
        self.assertEqual(code, 2)
        self.assertIn("Give a text file", err)


class ChangesTests(Case):
    def changed(self, before: str, after: str) -> tuple[list[tuple[str, str]], int]:
        got = rules.compare(before, after)
        return [(c["before"], c["after"]) for c in got["protected"]], got["other"]

    def test_a_name_a_date_and_a_number_are_protected(self):
        before = "On the 13th of Sept. 1829 was born Phillip, son of Mr. Dinkel, a tbe lawyer of Springfield, aged 51.\n"
        after = "On the 18th of Sept. 1820 was born Philipp, son of Mr. Dinkell, a the lawyer of Springfeld, aged 57.\n"
        self.assertEqual(self.changed(before, after), ([("13th", "18th"), ("1829", "1820"), ("Phillip,", "Philipp,"), ("Dinkel,", "Dinkell,"), ("Springfield,", "Springfeld,"), ("51.", "57.")], 1))

    def test_a_marked_word_may_not_lose_its_mark(self):
        self.assertEqual(self.changed("geboren te [?Kampen] den 13 Sept", "geboren te Kampen den 13 Sept"), ([("[?Kampen]", "Kampen")], 0))
        self.assertEqual(self.changed("son of [Miller | Muller?] and [illegible: torn]", "son of Miller and Mary"), ([("[Miller | Muller?]", "Miller"), ("[illegible: torn]", "Mary")], 0))
        self.assertEqual(self.changed("te[?Kampen]", "te[?Kemp]")[0], [("[?Kampen]", "[?Kemp]")])

    def test_other_changes_are_counted_only(self):
        self.assertEqual(self.changed("Tbe child was horn in the morning. Tbe father came.", "The child was born in the morning. The father came."), ([], 3))
        self.assertEqual(self.changed("the widow Weber , a servant", "the widow Weber, a servant"), ([], 1), "only a comma moved")
        self.assertEqual(self.changed("born at Kampen", "born at Kampen."), ([], 1))

    def test_the_word_after_a_short_form_is_no_new_sentence(self):
        self.assertEqual(self.changed("den 13. Sept. Solheim", "den 13. Sept. Solhjem")[0], [("Solheim", "Solhjem")])
        self.assertEqual(self.changed("geb. Weber", "geb. Weher")[0], [("Weber", "Weher")])
        self.assertEqual(self.changed("den 13. Oktober", "den 13. November")[0], [("Oktober", "November")])
        self.assertEqual(self.changed("He was baptized. Mary stood witness.", "He was baptized. Marg stood witness."), ([], 1), "the stated limit: a name that begins a sentence")

    def test_added_and_removed_words(self):
        self.assertEqual(self.changed("son of Robert MacRae", "son of MacRae")[0], [("Robert", "")])
        self.assertEqual(self.changed("son of MacRae", "son of Robert MacRae")[0], [("", "Robert")])
        self.assertEqual(self.changed("a farmer here", "a here"), ([], 1))

    def test_the_command(self):
        before, after, same = (self.tmp / n for n in ("raw.txt", "corrected.txt", "same.txt"))
        before.write_text("Line one\nborn 1829 at Kampen\n", encoding="utf-8")
        after.write_text("Line one\nborn 1820 at Kampen\n", encoding="utf-8")
        same.write_text("Line one\nhorn 1829 at Kampen\n", encoding="utf-8")
        code, out, _ = self.run_tool("changes", before, after)
        self.assertEqual(code, 1)
        self.assertIn("line 2    '1829' became '1820'", out)
        self.assertIn("A person decides each one", out)
        self.assertIn("Keep the word from BEFORE", out)
        code, out, _ = self.run_tool("changes", same, before)
        self.assertEqual(code, 0)
        self.assertIn("1 other change(s), counted only.", out)
        code, out, _ = self.run_tool("changes", before, after, "--json")
        self.assertEqual((code, json.loads(out)), (1, {"protected": [{"line": 2, "before": "1829", "after": "1820"}], "other": 0}))
        code, _, err = self.run_tool("changes", before, self.tmp / "gone.txt")
        self.assertEqual(code, 2)
        self.assertIn("Give two text files", err)
        self.assertEqual(before.read_text(encoding="utf-8"), "Line one\nborn 1829 at Kampen\n", "it changes no file")


if __name__ == "__main__":
    unittest.main()
