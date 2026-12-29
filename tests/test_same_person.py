#!/usr/bin/env python3
"""Offline tests for tools/same_person.py: a score that a person can follow, and that never stands in for a proof."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import same_person as sp  # noqa: E402

# Two notes on one public family. The census of 1860 names no wife: that word is the reading of the person who made the note.
CENSUS = {"label": "Household in Springfield, 1860", "given": "Abraham", "surname": "Lincoln", "sex": "m", "age": 51, "year": 1860,
          "birth_place": "Kentucky", "residence": "Springfield, Sangamon, Illinois", "spouse": "Mary"}
MARRIAGE = {"label": "Marriage, Sangamon County, 1842", "given": "Abraham", "surname": "Lincoln", "sex": "m",
            "residence": "Springfield, Illinois", "spouse": "Mary Todd"}
# An invented family: two cousins with one name, one year and one parish.
LARS = {"given": "Lars", "surname": "Solheim", "sex": "m", "born": 1870, "birth_place": "Vik, Sogn", "father": "Ole Solheim", "mother": "Kari Larsdatter"}
COUSIN = {"given": "Lars", "surname": "Solheim", "sex": "m", "born": 1870, "birth_place": "Vik, Sogn", "father": "Anders Solheim", "mother": "Marta Weber"}


def judge(a: dict, b: dict) -> dict:
    return sp.compare(sp.checked(a, "A"), sp.checked(b, "B"))


def points(found: dict) -> dict[str, int]:
    return {r["field"]: r["points"] for r in found["fields"]}


class NameTests(unittest.TestCase):
    def test_the_distance(self):
        for a, b, value in (("martha", "marhta", 0.961), ("dixon", "dicksonx", 0.813), ("lincoln", "lincoln", 1.0), ("abc", "xyz", 0.0), ("", "lincoln", 0.0)):
            self.assertAlmostEqual(sp.jaro_winkler(a, b), value, places=3, msg=f"{a} {b}")

    def test_forms_of_one_name(self):
        for group in (("William", "Wm", "Wilhelm", "Bill"), ("Elizabeth", "Eliza", "Betsy", "Lizzie"), ("John", "Jno", "Jan", "Johann"), ("Philip", "Phillip")):
            for name in group[1:]:
                with self.subTest(name):
                    self.assertEqual(sp.alike(sp.letters(group[0]), sp.letters(name))[0], 1.0)
        self.assertEqual(sp.alike(sp.letters("José"), "jose")[0], 1.0, "an accent does not count")
        self.assertEqual(sp.alike("a", "abraham")[0], sp.LITTLE, "an initial is a little")
        self.assertEqual(sp.alike("b", "abraham")[0], 0.0)
        listed = sp.FORMS.replace(";", " ").split()
        self.assertEqual(len(listed), len(set(listed)), "no word is in two groups")

    def test_a_short_word_is_never_nearly_alike(self):
        for a, b in (("mary", "mark"), ("jane", "june"), ("robert", "rupert"), ("hannah", "joanna"), ("lincoln", "linkhorn")):
            with self.subTest(a):
                self.assertEqual(sp.alike(a, b, True)[0], 0.0)
        for a, b in (("dinkel", "dinkell"), ("smith", "smyth"), ("solheim", "solhjem")):
            with self.subTest(a):
                self.assertEqual(sp.alike(a, b, True), (sp.PART, "spelled nearly alike"))

    def test_the_endings_of_a_patronymic(self):
        self.assertEqual({sp.stem(name) for name in ("klaasen", "klaason", "klaas", "klaasz", "klaasdr")}, {"klaa"})
        self.assertEqual(sp.stem("bos"), "bos", "three letters at least stay")
        for a, b in (("klaas", "klaasdr"), ("klaasz", "klaason"), ("williams", "williamson")):
            with self.subTest(a):
                self.assertEqual(sp.alike(a, b, True), (sp.PART, "one name with another ending"))
        self.assertEqual(sp.alike("dickson", "richardson", True)[0], 0.0, "two families, though Dick and Richard are forms of one given name")
        self.assertEqual(sp.alike("henry", "harry", True)[0], 0.0, "Henry and Harry are two surnames")
        self.assertEqual(sp.alike("henry", "harry")[0], 1.0, "and forms of one given name")
        self.assertEqual(sp.alike("jans", "jan")[0], 0.0, "an ending is only cut from a surname")
        self.assertEqual(sp.alike("mcrae", "macrae", True)[0], 1.0)
        self.assertEqual(points(judge({"surname": "Lincoln"}, {"surname": "Linkhorn|Lincoln"}))["surname"], 4, "both forms are known")
        self.assertEqual(points(judge({"surname": "Lincoln"}, {"surname": "Linkhorn"}))["surname"], -4, "the tool does not know that they are one family")


class ScoreTests(unittest.TestCase):
    def test_likely_the_same_needs_a_relative_and_no_conflict(self):
        found = judge(CENSUS, MARRIAGE)
        self.assertEqual((found["result"], found["total"]), (sp.SAME, 12))
        self.assertEqual(points(found), {"given": 3, "surname": 4, "residence": 2, "spouse": 2, "sex": 1})
        self.assertEqual(judge(CENSUS, {**MARRIAGE, "birth_place": "Virginia"})["result"], sp.PERSON, "one conflict is enough")
        without = judge({k: v for k, v in CENSUS.items() if k != "spouse"}, {**MARRIAGE, "born": 1809, "birth_place": "Kentucky"})
        self.assertEqual((without["result"], without["total"]), (sp.PERSON, 15), "15 points, and nobody of the family agrees")

    def test_a_matching_name_is_not_an_identity(self):
        cousins = judge(LARS, COUSIN)
        self.assertEqual(points(cousins), {"given": 3, "surname": 4, "born": 3, "birth_place": 2, "father": -3, "mother": -3, "sex": 1})
        self.assertEqual(cousins["result"], sp.PERSON)
        self.assertIn("father, mother", cousins["why"])
        smith = {"given": "John", "surname": "Smith", "sex": "m", "born": 1838, "birth_place": "New York", "residence": "Dubuque, Iowa"}
        found = judge(smith, smith)
        self.assertEqual((found["result"], found["total"]), (sp.PERSON, 15), "name, year and place agree in full, and it is still no identity")
        self.assertIn("not an identity", found["why"])

    def test_unknown_gives_nothing(self):
        found = judge({"given": "Lars", "born": 1870}, {"surname": "Solheim", "residence": "Vik"})
        self.assertEqual((found["fields"], found["total"], found["result"]), ([], 0, sp.PERSON))
        self.assertIn("share no field", found["why"])
        self.assertEqual(points(judge({"given": "?", "surname": "Solheim"}, {"given": "Lars", "surname": "Solheim"})), {"given": 0, "surname": 4}, "a name that nobody could read")
        self.assertEqual(sp.checked({"given": "Lars", "surname": "", "father": None}, "A"), {"given": "Lars"})

    def test_what_cannot_be(self):
        twin = {**LARS, "spouse": "Anna Weber", "residence": "Vik, Sogn"}
        self.assertEqual(judge(twin, twin)["result"], sp.SAME)
        for change, words in (({"sex": "f"}, "a man and the other a woman"), ({"born": 1875, "by_self": True}, "more than 3 years apart"),
                              ({"child_born": 1880}, "a parent younger than 12 cannot be")):
            with self.subTest(change):
                found = judge({**twin, "by_self": True}, {**twin, **change})
                self.assertEqual(found["result"], sp.NOT)
                self.assertIn(words, found["why"])
                self.assertGreater(found["total"], 0, "the points do not decide it")
        self.assertEqual(judge(twin, {**twin, "child_born": 1882})["cannot_be"], [], "a parent of 12 can be")
        late = judge(twin, {**twin, "born": 1875, "by_self": True})
        self.assertEqual((late["cannot_be"], points(late)["born"]), ([], 0), "only one of the two records is the person's own word")

    def test_an_age_gives_a_range_of_years(self):
        self.assertEqual(sp.born(sp.checked({"age": 51, "year": 1860}, "A")), (1808, 1809))
        for year, score in ((1809, 3), (1808, 3), (1810, 2), (1806, 2), (1803, 0), (1814, 0), (1802, -4), (1830, -4)):
            with self.subTest(year):
                self.assertEqual(points(judge({"age": 51, "year": 1860}, {"born": year}))["born"], score)
        found = judge({**CENSUS, "born": 1830}, {**MARRIAGE, "born": 1809})
        self.assertEqual((found["cannot_be"], found["result"]), ([], sp.PERSON), "a year alone never says no")

    def test_a_womans_surname_and_a_brother(self):
        mary = {"given": "Mary", "surname": "Todd", "sex": "f", "born": 1818}
        self.assertEqual(points(judge(mary, {**mary, "surname": "Lincoln"}))["surname"], 0)
        self.assertEqual(points(judge({**mary, "sex": "m"}, {**mary, "sex": "m", "surname": "Lincoln"}))["surname"], -4)
        self.assertEqual(points(judge({"mother": "Kari Larsdatter"}, {"mother": "Kari Solheim"}))["mother"], 1, "her name at birth, or her name in marriage")
        self.assertEqual(points(judge({"father": "Ole Solheim"}, {"father": "Ole Weber"}))["father"], -3)
        self.assertEqual(points(judge({"sex": "f", "spouse": "Ole Solheim"}, {"sex": "f", "spouse": "Ole Weber"}))["spouse"], -1, "a husband keeps his name")
        brother = judge(LARS, {**LARS, "given": "Anton", "born": 1873})
        self.assertEqual(brother["result"], sp.PERSON)
        self.assertIn("a brother or a sister looks like this", brother["why"])

    def test_places(self):
        for a, b, share in (("Springfield, Sangamon, Illinois", "Springfield, Illinois", 1.0), ("Springfield", "Springfield, Illinois", 1.0),
                            ("Kentucky", "Hodgenville, Hardin County, Kentucky", 0.5), ("Hardin Co., Kentucky", "Hodgenville, Hardin, Kentucky", 0.5),
                            ("Springfield, Illinois", "Springfield, Massachusetts", None), ("Sangamon, Illinois", "Springfield, Illinois", None),
                            ("Kentucky", "Virginia", 0.0), ("?", "Virginia", None)):
            with self.subTest(a=a, b=b):
                self.assertEqual(sp.place(a, b)[0], share)
        moved = judge({"residence": "Vik, Sogn"}, {"residence": "Decorah, Iowa"})
        self.assertEqual(points(moved), {"residence": 0})
        self.assertIn("people move", moved["fields"][0]["why"])


class ManyTests(unittest.TestCase):
    def rank(self, *candidates: dict, record: dict = LARS) -> dict:
        return sp.rank(sp.checked(record, "A"), [sp.checked(c, "C") for c in candidates])

    def test_two_candidates_that_fit_are_never_both_the_same_person(self):
        one, two = {**LARS, "label": "Baptism 1870"}, {**LARS, "label": "Baptism 1870, the copy of the bishop", "birth_place": "Sogn"}
        self.assertEqual([judge(LARS, c)["result"] for c in (one, two)], [sp.SAME, sp.SAME], "each one alone would pass")
        found = self.rank(one, two, COUSIN)
        self.assertEqual([c["result"] for c in found["candidates"]], [sp.PERSON, sp.PERSON, sp.PERSON])
        self.assertIn("Two candidates fit: do not choose by score (Baptism 1870: +19; Baptism 1870, the copy of the bishop: +18)", found["note"])
        self.assertTrue(found["candidates"][0]["why"].startswith("Another candidate fits this record too."))

    def test_one_clear_candidate(self):
        found = self.rank(COUSIN, {**LARS, "label": "Confirmation 1885"}, {**LARS, "sex": "f"})
        self.assertEqual([(c["b"], c["result"]) for c in found["candidates"]],
                         [("Confirmation 1885", sp.SAME), ("Lars Solheim", sp.PERSON), ("Lars Solheim", sp.NOT)], "the best first, and what cannot be last")
        self.assertEqual(found["note"], "")

    def test_the_best_and_the_second_best_are_close(self):
        record = {"given": "Lars", "surname": "Solheim", "born": 1870}
        found = self.rank({"given": "Lars", "surname": "Solheim", "born": 1871}, {"given": "Lars", "surname": "Solheim", "born": 1870}, {"given": "Ole", "surname": "Weber"}, record=record)
        self.assertIn("Two candidates fit", found["note"])
        self.assertEqual([c["total"] for c in found["candidates"]], [10, 9, -9])


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def file(self, name: str, data: object) -> str:
        path = self.folder / name
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return str(path)

    def run_tool(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sp.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_two_files_and_the_three_results(self):
        a = self.file("a.json", CENSUS)
        code, out, _ = self.run_tool(a, self.file("b.json", MARRIAGE))
        self.assertEqual(code, 0)
        self.assertIn("Result: likely the same.", out)
        self.assertIn("A score is a lead and not proof. A matching name is not an identity.", out)
        code, out, _ = self.run_tool(a, self.file("c.json", {"given": "Abraham", "surname": "Lincoln"}), "--json")
        found = json.loads(out)
        self.assertEqual((code, found["result"], found["reminder"]), (1, sp.PERSON, sp.REMINDER), "1: a person must look")
        code, out, _ = self.run_tool(a, "--b", "given=Mary", "--b", "sex=woman")
        self.assertEqual(code, 0)
        self.assertIn("CANNOT BE", out)

    def test_options_and_many(self):
        code, out, _ = self.run_tool("--a", "given=Abraham", "--a", "surname=Lincoln", "--a", "age=51", "--a", "year=1860", "--b", "given=Abram", "--b", "surname=Lincoln|Linkhorn", "--b", "born=1809")
        self.assertEqual(code, 1)
        self.assertIn("forms of one name", out)
        many = self.file("many.json", [MARRIAGE, {**MARRIAGE, "label": "A second marriage record"}])
        code, out, _ = self.run_tool(self.file("a.json", CENSUS), "--many", many)
        self.assertEqual(code, 1)
        self.assertIn("Two candidates fit: do not choose by score", out)
        self.assertNotIn("Result: likely the same", out)
        code, out, _ = self.run_tool(self.file("a.json", CENSUS), "--many", self.file("one.json", [MARRIAGE, {"given": "Mary", "sex": "f"}]), "--json")
        self.assertEqual((code, [c["result"] for c in json.loads(out)["candidates"]]), (0, [sp.SAME, sp.NOT]))

    def test_wrong_use_says_what_to_do(self):
        a, b = self.file("a.json", CENSUS), self.file("b.json", MARRIAGE)
        for argv, words in (((a, "--b", "fathers=Ole"), "does not know: fathers"), ((a, "--b", "age=51"), "an age needs the year"), ((a, "--b", "age=151", "--b", "year=1860"), "120 at most"),
                            ((a, "--b", "born=about 1809"), "whole number"), ((a, "--b", "sex=x"), "sex must be m or f"), ((a, "--b", "given"), "FIELD=VALUE"),
                            ((a, b, b), "two records at most"), ((a,), "record B or --many"), ((a, b, "--many", b), "record B or --many"), (("--b", "given=Mary"), "Give record A"),
                            ((a, self.file("text.json", "not json")), "cannot be read as JSON"), ((a, self.file("list.json", [MARRIAGE])), "Record B is not a record"),
                            ((a, "--many", self.file("empty.json", [])), "a JSON list of records"), ((a, "--many", self.file("bad.json", [{"name": "x"}])), "Candidate 1 has a field")):
            with self.subTest(words):
                code, out, err = self.run_tool(*argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(words, err)


if __name__ == "__main__":
    unittest.main()
