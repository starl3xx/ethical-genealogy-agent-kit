#!/usr/bin/env python3
"""Offline tests for tools/living.py: the rule, the private list, the tree file, the scan and its control.
Every person here is invented (the families Solheim, Weber and MacRae)."""
from __future__ import annotations

import contextlib
import io
import itertools
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import living  # noqa: E402

TREE = """0 HEAD
1 CHAR UTF-8
0 @PERSON1@ INDI
1 NAME Ingrid /Solheim/
1 BIRT
2 DATE 3 MAR 1985
1 FAMC @FAMILY1@
0 @PERSON2@ INDI
1 NAME Anders /Solheim/
1 BIRT
2 DATE 1880
1 DEAT
2 DATE 4 MAY 1950
0 @PERSON3@ INDI
1 NAME Karl /Weber/
1 FAMS @FAMILY2@
1 FAMC @FAMILY3@
0 @PERSON4@ INDI
1 NAME Marta /Weber/
0 @PERSON5@ INDI
1 NAME Fiona Catriona /MacRae/
1 NAME Fiona /Solheim/
1 BIRT
2 DATE 1930
1 DEAT Y
0 @PERSON6@ INDI
1 NAME Hamish /MacRae/
1 BIRT
2 DATE ABT 1910
0 @PERSON7@ INDI
1 NAME Greta /Weber/
1 BIRT
2 DATE 1940
1 DEAT
2 DATE 2 FEB 2001
0 @PERSON8@ INDI
1 SEX F
1 BIRT
2 DATE 1990
0 @PERSON9@ INDI
1 NAME Olav /Solheim/
1 BIRT
2 DATE 1935
1 DEAT
2 DATE ABT 1990
0 @PERSON10@ INDI
1 NAME Wilhelm /Weber/
1 FAMS @FAMILY3@
0 @PERSON11@ INDI
1 NAME Lotte /Weber/
1 BIRT
2 DATE 1900
1 FAMC @FAMILY2@
0 @PERSON12@ INDI
1 NAME Unknown /MacRae/
1 FAMS @FAMILY4@
1 FAMC @FAMILY4@
0 @PERSON13@ INDI
1 NAME Rolf /Weber/
1 BIRT
2 DATE AFT 1890
1 DEAT
2 DATE 2090
0 @FAMILY1@ FAM
1 CHIL @PERSON1@
0 @FAMILY2@ FAM
1 HUSB @PERSON3@
1 CHIL @PERSON11@
1 CHIL @PERSON404@
0 @FAMILY3@ FAM
1 HUSB @PERSON10@
0 @FAMILY4@ FAM
1 CHIL @PERSON12@
0 TRLR
"""


def people(*texts: str) -> list[dict[str, str]]:
    return [living.split_name(text) for text in texts]  # type: ignore[misc]


class RuleTests(unittest.TestCase):
    def test_more_than_110_years(self):
        self.assertEqual(living.status(1916, today=2026)[0], "living", "exactly 110 years is not more than 110")
        self.assertEqual(living.status(1915, today=2026)[0], "not living")
        self.assertEqual(living.status(1915, today=2020)[0], "living", "the year of today can be another one")
        self.assertEqual(living.status(2040, today=2026)[0], "living", "a birth in the future is a mistake, and a mistake hides nobody")
        self.assertIn("95 years before 2026", living.status(1931, today=2026)[1])

    def test_no_birth_year_means_living(self):
        result, why = living.status(today=2026)
        self.assertEqual(result, "living")
        self.assertIn("Nobody knows the birth year", why)
        self.assertEqual(living.status(died=1990, today=2026)[0], "living")

    def test_an_estimated_year_counts_with_its_latest_value(self):
        self.assertEqual(living.status(1905, today=2026)[0], "not living")
        self.assertEqual(living.status(1905, latest=1925, today=2026)[0], "living")
        self.assertEqual(living.status(latest=1910, today=2026)[0], "not living")
        self.assertEqual(living.status(1925, latest=1905, today=2026)[0], "living", "the later of the two years counts")

    def test_a_child_gives_the_latest_birth_year_only_when_nothing_else_is_known(self):
        result, why = living.status(child_born=1925, today=2026)
        self.assertEqual(result, "not living")
        self.assertIn("1913", why)
        self.assertEqual(living.status(child_born=1930, today=2026)[0], "living", "1918 is 108 years ago")
        self.assertEqual(living.status(1950, child_born=1925, today=2026)[0], "living", "a birth year from a record comes first")

    def test_a_parent_gives_the_latest_birth_year_only_when_nothing_else_is_known(self):
        result, why = living.status(parent_born=1815, today=2026)
        self.assertEqual(result, "not living")
        self.assertIn("a parent was born in 1815, and a parent is at most 100 years old", why)
        self.assertEqual(living.status(parent_born=1816, today=2026)[0], "living", "1916 is 110 years ago")
        self.assertEqual(living.status(1950, parent_born=1800, today=2026)[0], "living", "a birth year from a record comes first")
        self.assertEqual(living.status(latest=1950, parent_born=1800, today=2026)[0], "living")
        self.assertEqual(living.status(child_born=1950, parent_born=1800, today=2026)[0], "not living", "the earlier of the two counts")
        self.assertEqual(living.status(child_born=1850, parent_born=1900, today=2026)[0], "not living")
        self.assertEqual(living.status(child_born=1950, parent_born=1900, today=2026)[0], "living")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            living.main(["rule", "--parent-born", "1800", "--today", "2026"])
        self.assertEqual(out.getvalue().splitlines()[0], "not living")

    def test_a_death_counts_only_with_a_record(self):
        result, why = living.status(1931, died=1999, today=2026)
        self.assertEqual(result, "living")
        self.assertIn("only claimed", why)
        self.assertEqual(living.status(1931, died=1999, death_record=True, today=2026), ("not living", "A record proves the death in 1999."))
        self.assertEqual(living.status(1931, death_record=True, today=2026)[0], "not living")
        result, why = living.status(1931, died=2090, death_record=True, today=2026)
        self.assertEqual(result, "living")
        self.assertIn("in the future", why)

    def test_the_latest_year_of_a_date(self):
        for date, expected in {"12 JAN 1931": (1931, True), "1931": (1931, True), "ABT 1915": (1925, False), "EST 1915": (1925, False), "Cal 1915": (1925, False),
                               "BET 1910 AND 1920": (1920, False), "BEF 1920": (1920, False), "FROM 1910 TO 1920": (1920, False), "AFT 1900": (None, False),
                               "1731/32": (1731, True), "": (None, False), "5 MAY 31": (None, False), "(in the spring)": (None, False), "1920?": (1920, False),
                               "c1915": (1925, False), "ca.1915": (1925, False), "abt1915": (1925, False), "1915/1925": (1925, False), "1915-25": (1925, False), "1915 – 1925": (1925, False), "1915/16": (1915, True),
                               "1731/1732": (1731, True), "1699/00": (1699, True), "1915-05-12": (1915, True), "1901-05-12": (1901, True), "1850-05": (1850, True), "BET 1731/32 AND 1740/41": (1740, False),
                               "BEFORE 1920": (1920, False), "AFTER 1900": (None, False), "1910s": (1920, False), "WFT Est. 1850-1870": (1880, False), "12. März 1931": (1931, True), "3 août 1931": (1931, True),
                               "3. marts 1931": (1931, True), "12 września 1931": (1931, True), "5 października 1931": (1931, True), "1. heinäkuuta 1931": (1931, True), "12 марта 1931 г.": (1931, True), "около 1931": (None, False),
                               "3 июля 1931г.": (1931, True), "1910-1925": (1925, False),
                               "12 VII 1931": (1931, True), "MAR QTR 1931": (1931, True), "@#DGREGORIAN@ 1931": (1931, True), "JULIAN 1731": (1731, True), "1931 A.D.": (1931, True)}.items():
            self.assertEqual(living.latest_year(date), expected, date)

    def test_a_date_that_the_tool_cannot_read_has_no_year(self):
        for date in ("1410 AH", "1410 A.H.", "1410H", "ABT 1410 AH", "INT 1410 (1410 AH)", "@#DHIJRI@ 1410", "@#DHEBREW@ 5750", "@#DFRENCH R@ 12 VEND 110", "HEBREW 13 TSH 5750", "2533 BE", "1368 SH", "1912 Saka", "1410 г. х.", "1410 г.х.", "1410 год хиджры",
                     "1905 (Meiji 38)", "平成002年", "民國105年", "۱۳۶۸", "１４１０", "nach 1850", "na 1850", "après 1850", ">1850", "~1850", "Mart 1326", "@#DUNKNOWN@ 1850"):
            self.assertEqual(living.latest_year(date), (None, False), date)
        other = ("TSH CSH KSL TVT SHV ADR ADS NSN IYR SVN TMZ AAV ELL VEND BRUM FRIM NIVO PLUV VENT GERM FLOR PRAI MESS THER FRUC COMP MUHAR SAFAR RABIA RABIB JUMAA JUMAB RAJAB SHAAB RAMAD SHAWW DHUAQ DHUAH "
                 "FARVA ORDIB KHORD TIR MORDA SHAHR MEHR ABAN AZAR DEY BAHMA ESFAN MART NISAN TAMMUZ AH AM AP BE BS EC SH VS H M T S").lower().split()
        self.assertEqual(living.DATE_WORDS & set(other), set(), "no word of another calendar is a word of ours")

    def test_this_year_is_a_year_of_our_calendar(self):
        """Also on a computer that shows dates in another calendar."""
        year = time.gmtime().tm_year
        for place in ("th_TH.UTF-8", "fa_IR.UTF-8", "ar_SA.UTF-8", "ja_JP.UTF-8", "C"):
            env = {**os.environ, "LC_ALL": place, "LC_TIME": place, "LANG": place}
            for born, expected in ((year - 112, "not living"), (year - 109, "living")):  # a year of room: the test can run at midnight on the last day of the year
                done = subprocess.run([sys.executable, str(ROOT / "tools" / "living.py"), "rule", "--born", str(born)], env=env, capture_output=True, text=True, check=True)
                self.assertEqual(done.stdout.splitlines()[0], expected, f"{place} {born}")

    def test_the_command_explains_the_answer(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(living.main(["rule", "--born", "1931", "--died", "1999", "--today", "2026"]), 0)
            self.assertEqual(living.main(["rule", "--born", "1931", "--died", "1999", "--death-record", "yes", "--json"]), 0)
        first, _, second = out.getvalue().partition("{")
        self.assertEqual(first.splitlines()[0], "living")
        self.assertIn("--death-record yes", first)
        self.assertEqual(json.loads("{" + second)["result"], "not living")


class NameTests(unittest.TestCase):
    def hits(self, text: str, *names: str, **more) -> list[tuple[int, int, str]]:
        return living.find(text, people(*names), **more)

    def test_how_a_name_is_split(self):
        for text, expected in {"Ingrid Solheim": ("Ingrid", "Solheim"), "MacRae, Fiona Catriona": ("Fiona Catriona", "MacRae"), "Fiona Catriona MacRae": ("Fiona Catriona", "MacRae"),
                               "Lars van der Weber": ("Lars", "van der Weber"), "Van Weber": ("Van", "Weber"), "Fiona /MacRae/": ("Fiona", "MacRae"),
                               "Erik Solheim Jr.": ("Erik", "Solheim"), "Erik Solheim, Jr.": ("Erik", "Solheim"), "Solheim, Erik III": ("Erik", "Solheim"), "  Ingrid   Solheim ": ("Ingrid", "Solheim"), "Renée /de la Weber/ II": ("Renée", "de la Weber")}.items():
            self.assertEqual(living.split_name(text), {"given": expected[0], "surname": expected[1]}, text)
        for text in ("I. Solheim", "Solheim, I.", "Solheim,", "/Solheim/", "", "//", "I.", "I. //", "Erik /?/", "Erik /___/", "van", "Unknown", "Unknown /Weber/", "Living Solheim", "王", "/王/"):
            self.assertIsNone(living.split_name(text), text)

    def test_a_single_name_and_a_surname_that_comes_first(self):
        for text, expected in {"Rinawati": ("Rinawati", ""), "Rinawati //": ("Rinawati", ""), "Siti Aminah //": ("Siti", "Aminah"), "/Wang/ Xiaoming": ("Xiaoming", "Wang"),
                               "/Solheim/ Erik Jr.": ("Erik", "Solheim"), "王小明": ("王小明", ""), "/王小明/": ("王小明", ""), "王 /小明/": ("王", "小明"), "राम कुमार": ("राम", "कुमार")}.items():
            self.assertEqual(living.split_name(text), {"given": expected[0], "surname": expected[1]}, text)
        for text in ("Rinawati", "RINAWATI.", "rinawati_1998.jpg", "Rinawati's letter", "<b>Rinawati</b>", "a line\nRinawati"):
            self.assertEqual(self.hits(text, "Rinawati"), [(1 + text.count("\n"), 0, "name")], text)
        for text in ("Rinawatis", "Erinawati", "Rina Wati"):
            self.assertEqual(self.hits(text, "Rinawati"), [], text)
        both = people("Rinawati", "Ingrid Solheim")
        self.assertEqual([living.hidden(e) for e in both], ["R...", "I... S..."])
        self.assertEqual([living.shown(e) for e in both], ["Rinawati", "Solheim, Ingrid"])

    def test_a_name_is_found_in_its_own_spelling(self):
        """Rules for small words and short names may only add spellings."""
        for name, text in {"Ø Eda": "Ø Eda", "Ø /Eda/": "Ø Eda", "/Ø/ Eda": "Ø Eda", "Eda /Ø/": "Eda Ø", "Lê Ánh": "Lê Ánh", "/Lê/ Ánh": "Lê Ánh", "Li Na": "Li Na", "U Thida": "U Thida", "De Weber": "De Weber",
                           "Gabriel /García de la Torre/": "Gabriel García de la Torre", "Ana /Silva dos Santos/": "Ana Silva dos Santos", "José /Ortega y Weber/": "José Ortega y Weber", "Lars /van der Weber/": "Lars van der Weber",
                           "Ø /van der Weber/": "Ø van der Weber", "Karl /de la/": "Karl de la"}.items():
            entry = living.split_name(name)
            self.assertIsNotNone(entry, name)
            self.assertEqual(len(living.find(f"A letter from {text}, May 1998", [entry])), 1, name)  # type: ignore[list-item]
        for text in ("Eda, Ø", "ø-eda.jpg", "q=%C3%98+Eda", "<b>Ø</b> Eda"):
            self.assertEqual(len(self.hits(text, "Ø Eda")), 1, text)
        for text in ("Eda", "Ø", "Ø. and Mrs Eda", "Eda came to Ø", "O. Edam"):
            self.assertEqual(self.hits(text, "Ø Eda"), [], text)
        for text in ("Gabriel Garcia Torre", "García de la Torre, Gabriel", "Torre: Gabriel García de la Torre"):
            self.assertEqual(len(self.hits(text, "Gabriel /García de la Torre/")), 1, text)
        for text in ("Ø van der Berg", "Ø Berg", "Berg, Ø van der", "Van der Berg, Ø"):
            self.assertEqual(len(self.hits(text, "Ø /van der Berg/")), 1, text)
        self.assertEqual(self.hits("the tower (torre) of García and Gabriel", "Gabriel /García de la Torre/"), [])
        self.assertEqual(sorted(hit[1] for hit in self.hits("Na Weber and Ana Garcia de la Torre", "Na Weber", "Ana Garcia", "Ana /Garcia de la Torre/")), [0, 1, 2])
        self.assertEqual(sorted(hit[1] for hit in self.hits("li x", "Li", "X /Li/")), [0, 1], "a short name does not hide a single name")
        self.assertEqual([hit[2] for hit in self.hits("Ø. Eda", "Ø Eda")], ["name"], "a dot in the text hides nobody")

    def test_a_script_without_spaces(self):
        for text in ("王小明", "小明王", "王 小明", "王・小明", "<td>王</td>\n<td>小明</td>", '{"surname": "王", "given": "小明"}', "\\u738b\\u5c0f\\u660e"):
            self.assertEqual(len(self.hits(text, "小明 /王/")), 1, text)
        for text in ("小明", "王", "王" + "先" * 60 + "小明"):
            self.assertEqual(self.hits(text, "小明 /王/"), [], text)
        self.assertEqual(self.hits("一\n二\n王明", "明 /王/"), [(3, 0, "name")])
        self.assertEqual(self.hits("王先生說明", "明 /王/"), [], "a given name of one sign must stand beside the surname")
        self.assertEqual(len(self.hits("Mr 王Xiaoming", "Xiaoming /王/")), 1)

    def test_marks_that_a_writer_may_leave_out(self):
        for text, name in {"محمد رضا": "مُحَمَّد /رضا/", "عليرضا کریمی": "علي\u200cرضا /کریمی/", "In\u00adgrid Sol\u200bheim": "Ingrid Solheim"}.items():
            self.assertEqual(len(self.hits(text, name)), 1, name)

    def test_both_names_near_each_other_in_either_order(self):
        for text in ("Ingrid Solheim", "ingrid solheim", "INGRID SOLHEIM", "Solheim, Ingrid", "SOLHEIM Ingrid", "Ingrid M. Solheim", "Ingrid (born Weber) Solheim", "Ingrid\nSolheim",
                     "Solheim | 1985 | Ingrid", "ingrid-solheim", "ingrid_solheim.jpg", "https://example.org/search?q=Ingrid+Solheim&x=1", "q=ingrid%20solheim",
                     "<b>Ingrid</b> <span class='family last sort key'>Solheim</span>", "Ingrid&nbsp;Solheim", "Ingrid and Erik Solheim", "Ingrid's sister, Mrs Solheim"):
            self.assertEqual([hit[1:] for hit in self.hits(text, "Ingrid Solheim")], [(0, "name")], text)
        for text in ("Anders Solheim, born in 1880", "Ingrid went to the old harbour and there she met Mr Solheim", "Ingrid", "Solheim", "IngridSolheim", "Ingrid Solheimer",
                     "Solheims and Ingrid", "Astrid Solheim", "I. Solheim", "Solheim, I.", ""):
            self.assertEqual(self.hits(text, "Ingrid Solheim"), [], text)

    def test_a_word_is_a_whole_word(self):
        for text in ("The Webers of Savannah", "Savannah Weber", "Anna Webers", "Joanna Weber", "Weberanna", "Anna-Lena Weberson", "Hannah Weber"):
            self.assertEqual(self.hits(text, "Anna Weber"), [], text)
        for text in ("Anna Weber", "Anna Weber2", "(Anna)[Weber]", "anna.weber", "anna1985@weber9"):
            self.assertEqual(len(self.hits(text, "Anna Weber")), 1, text)

    def test_accents_and_other_alphabets(self):
        for text in ("Renée Weber", "RENEE WEBER", "Rene\u0301e Weber", "Ren%C3%A9e+Weber", 'Ren\\u00e9e Weber', "Weber, Renée"):
            self.assertEqual(len(self.hits(text, "Renée Weber")), 1, text)
        self.assertEqual(len(self.hits("Søren Weber and Soren Weber", "Søren Weber")), 1, "one line, one entry")
        self.assertEqual(len(self.hits("Ольга Вебер", "Ольга Вебер")), 1)

    def test_a_surname_with_small_words(self):
        for text in ("Lars van der Weber", "LARS VAN DER WEBER", "Weber, Lars van der", "Lars Weber", "Lars v.d. Weber", "lars-van-der-weber"):
            self.assertEqual(len(self.hits(text, "Lars van der Weber")), 1, text)
        self.assertEqual(self.hits("the house of van der Weber", "Lars van der Weber"), [])
        self.assertEqual(self.hits("a letter to de Weber", "Carmen de Lourdes Weber"), [], "a small word is no given name")
        self.assertEqual(len(self.hits("Van Weber", "Van Weber")), 1, "unless it is the only given name")

    def test_more_than_one_given_name_and_more_than_one_entry(self):
        for text in ("Fiona MacRae", "Catriona MacRae", "Fiona C. MacRae", "MacRae, Catriona", "Fiona Catriona MacRae"):
            self.assertEqual(len(self.hits(text, "MacRae, Fiona Catriona")), 1, text)
        self.assertEqual(self.hits("Ingrid Solheim\nno name here\nMacRae, Hamish and Fiona", "Ingrid Solheim", "Fiona MacRae", "Hamish MacRae"), [(1, 0, "name"), (3, 1, "name"), (3, 2, "name")])
        self.assertEqual(len(self.hits("Ana Weber Solheim", "Weber Solheim, Ana", "Ana Weber")), 2, "a surname of two words, and a shorter one that begins the same")

    def test_an_initial_counts_only_on_request(self):
        for text in ("I. Solheim", "Solheim, I.", "I. van Solheim", "I.M. Solheim"):
            self.assertEqual(self.hits(text, "Ingrid Solheim"), [], text)
            self.assertEqual([hit[2] for hit in self.hits(text, "Ingrid Solheim", initials=True)], ["initial"], text)
        for text in ("I Solheim", "A. Solheim", "I. and the Solheim"):
            self.assertEqual(self.hits(text, "Ingrid Solheim", initials=True), [], text)
        self.assertEqual([hit[2] for hit in self.hits("I. Solheim (Ingrid Solheim)", "Ingrid Solheim", initials=True)], ["name"], "the whole name comes first")

    def test_a_long_line_and_a_word_at_the_edge(self):
        far = "Ingrid " + "x" * 200 + " Solheim"
        self.assertEqual(self.hits(far, "Ingrid Solheim"), [])
        cut = "Joanna" + " " * (living.WINDOW - 4) + "Weber"  # the window begins inside "Joanna"
        self.assertEqual(self.hits(cut, "Anna Weber"), [])

    def test_a_report_hides_the_name(self):
        self.assertEqual(living.hidden({"given": "Ingrid", "surname": "Solheim"}), "I... S...")
        self.assertEqual(living.hidden({"given": "lars", "surname": "van der Weber"}), "L... W...")
        self.assertEqual(living.shown({"given": "Ingrid", "surname": "Solheim"}), "Solheim, Ingrid")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shared, self.box = Path(tmp.name) / "shared", Path(tmp.name) / "box"
        self.shared.mkdir()
        self.box.mkdir()
        patch = mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(self.shared)})
        patch.start()
        self.addCleanup(patch.stop)

    def run_cmd(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = living.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()


class ListTests(Case):
    def test_add_list_and_remove(self):
        code, out, _ = self.run_cmd("add", "Ingrid Solheim", "MacRae, Fiona Catriona", "Lars van der Weber")
        self.assertEqual((code, "Added 3 name(s)" in out), (0, True))
        self.assertNotIn("Solheim", out, "no command prints a name that nobody asked for")
        self.assertIn("Added 0 name(s)", self.run_cmd("add", "INGRID SOLHEIM", "Solheim, Ingrid")[1], "the same name is one entry")
        code, out, _ = self.run_cmd("list")
        self.assertIn("holds 3 name(s)", out)
        self.assertNotRegex(out, "Solheim|MacRae|Weber|Ingrid")
        self.assertNotIn("shown", json.loads(self.run_cmd("list", "--json")[1]))
        self.assertIn("  van der Weber, Lars", self.run_cmd("list", "--show")[1])
        self.assertEqual(json.loads(self.run_cmd("list", "--json", "--show")[1])["shown"][0], {"given": "Fiona Catriona", "surname": "MacRae"})

        code, out, _ = self.run_cmd("remove", "Ingrid Solheim", "Astrid Solheim")
        self.assertEqual(code, 1, "a person must look: one name was not there")
        self.assertIn("Removed 1 name(s)", out)
        self.assertIn("1 name(s) were not on the list", out)
        self.assertNotIn("Solheim", out)
        self.assertEqual(len(living.names(self.shared)), 2)
        before = json.loads((self.shared / living.BEFORE).read_text(encoding="utf-8"))["names"]
        self.assertEqual(len(before), 3, "the list before the removal is kept")

    def test_only_the_person_can_read_the_file(self):
        self.run_cmd("add", "Ingrid Solheim")
        if os.name == "posix":
            self.assertEqual((self.shared / living.LIST).stat().st_mode & 0o077, 0)
        self.assertFalse((self.shared / "living-people.tmp").exists())

    def test_a_name_that_the_scan_cannot_use_is_refused(self):
        self.run_cmd("add", "Ingrid Solheim")
        for bad in ("MacRae,", "F.", "F. MacRae", "MacRae, F."):
            code, out, err = self.run_cmd("add", "Fiona MacRae", bad)
            self.assertEqual((code, out), (2, ""), bad)
            self.assertIn("Nothing was changed", err)
        self.assertEqual(len(living.names(self.shared)), 1)

    def test_a_single_name_on_the_list(self):
        code, out, _ = self.run_cmd("add", "Rinawati", "Ingrid Solheim")
        self.assertEqual(code, 0)
        self.assertIn("1 of them is a single name", out)
        self.assertNotIn("Rinawati", out)
        self.assertNotIn("single name", self.run_cmd("add", "Fiona MacRae")[1])
        self.assertIn({"given": "Rinawati", "surname": ""}, living.names(self.shared))
        self.assertEqual(self.run_cmd("remove", "Rinawati")[0], 0)
        self.assertEqual(len(living.names(self.shared)), 2)

    def test_a_broken_list_stops_the_work(self):
        (self.shared / living.LIST).write_text('{"names": [{"given": "Ingrid"', encoding="utf-8")
        for args in (["scan", self.box], ["list"], ["add", "Fiona MacRae"]):
            code, _, err = self.run_cmd(*args)
            self.assertEqual(code, 2, args)
            self.assertIn("cannot be read", err)
            self.assertIn(living.BEFORE, err, "the message says what to do")
        self.assertEqual((self.shared / living.LIST).read_text(encoding="utf-8"), '{"names": [{"given": "Ingrid"', "and nothing writes over it")

    def test_a_list_that_is_away_is_never_replaced(self):
        self.run_cmd("add", "Ingrid Solheim", "Fiona MacRae")
        path, away = self.shared / living.LIST, self.box / "away.json"
        lars = [{"given": "Lars", "surname": "Weber"}]
        self.assertEqual(living.add(self.shared, lars, expected=True), 1, "a list that is there takes the name as always")
        path.replace(away)
        changes: list[dict] = []
        for work in (lambda: living.add(self.shared, lars, expected=True), lambda: living.save(self.shared, changes.append, expected=True)):
            with self.assertRaises(living.ListGone) as caught:
                work()
            self.assertIsInstance(caught.exception, ValueError, "a program that catches the old error catches this one too")
        self.assertEqual(changes, [], "the change never starts")
        self.assertEqual([p.name for p in self.shared.glob("living-people*") if p.suffix != ".lock"], [living.SEEN])
        away.replace(path)
        self.assertEqual(len(living.names(self.shared)), 3)

    def test_the_look_and_the_reading_are_one_step(self):
        """The file goes away after the lock is taken, and comes back before the writing."""
        self.run_cmd("add", "Ingrid Solheim")
        path, real = self.shared / living.LIST, Path.read_text

        def gone_for_a_moment(this: Path, *args, **kwargs):
            if this == path:
                raise FileNotFoundError(str(this))
            return real(this, *args, **kwargs)
        with mock.patch.object(Path, "read_text", gone_for_a_moment), self.assertRaises(living.ListGone):
            living.add(self.shared, [{"given": "Lars", "surname": "Weber"}], expected=True)
        self.assertEqual(living.names(self.shared), [{"given": "Ingrid", "surname": "Solheim"}])

    def test_a_folder_that_is_away_is_not_made_again(self):
        gone = self.box / "drive" / "genealogy-coord"
        with self.assertRaises(living.ListGone):
            living.add(gone, [{"given": "Lars", "surname": "Weber"}], expected=True)
        self.assertFalse(gone.parent.exists())
        self.assertEqual(living.add(gone, [{"given": "Lars", "surname": "Weber"}]), 1, "a first list still makes its folder")

    def test_the_commands_make_no_new_folder_for_one_that_is_away(self):
        away = self.box / "drive" / "genealogy-coord"
        with mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(away)}):
            for args in (["add", "Fiona MacRae"], ["private", "notes"], ["list"], ["new"], ["scan", self.box]):
                code, _, err = self.run_cmd(*args)
                self.assertEqual(code, 2, args)
                self.assertIn("GENEALOGY_COORD_DIR names is not there", err)
            self.assertEqual(self.run_cmd("rule", "--born", "1931")[0], 0, "the rule needs no folder")
        self.assertFalse(away.parent.exists())

    def test_nothing_comes_off_a_list_that_is_not_there(self):
        for args in (["remove", "Ingrid Solheim"], ["private", "notes", "--undo"]):
            code, out, err = self.run_cmd(*args)
            self.assertEqual((code, out), (2, ""), args)
            self.assertRegex(err, "Nothing was changed.*is not there")
            self.assertNotIn("Solheim", err)
            self.assertFalse((self.shared / living.LIST).exists(), args)
        self.assertEqual(self.run_cmd("private", "notes")[0], 0, "the first path starts the file, like the first name")

    def test_a_list_that_was_here_stops_everything_until_it_is_back(self):
        path = self.shared / living.LIST
        self.assertIn("holds 0 name(s)", self.run_cmd("list")[1], "no list yet is no problem")
        self.assertFalse((self.shared / living.SEEN).exists())
        path.write_text('{"names": [{"given": "Ingrid", "surname": "Solheim"}]}', encoding="utf-8")  # a list from an older version of the kit
        self.run_cmd("list")
        self.assertNotRegex((self.shared / living.SEEN).read_text(encoding="utf-8"), "Ingrid|Solheim")
        path.unlink()
        tree = self.box / "family.ged"
        tree.write_text(TREE, encoding="utf-8")
        for args in (["list"], ["add", "Fiona MacRae"], ["remove", "Fiona MacRae"], ["private", "notes"], ["scan", self.box], ["from-tree", tree, "--write"]):
            code, _, err = self.run_cmd(*args)
            self.assertEqual(code, 2, args)
            self.assertRegex(err, "Nothing was changed.*is not there.*living.py new")
            self.assertFalse(path.exists(), args)
        with self.assertRaises(living.ListGone):
            living.check(self.box, self.shared)
        self.assertEqual(self.run_cmd("from-tree", tree)[0], 0, "to count changes nothing")

    def test_the_copy_from_before_a_removal_also_says_that_there_was_a_list(self):
        (self.shared / living.BEFORE).write_text('{"names": []}', encoding="utf-8")
        self.assertEqual(self.run_cmd("add", "Fiona MacRae")[0], 2)

    def test_only_new_starts_again(self):
        self.run_cmd("add", "Ingrid Solheim", "Fiona MacRae")
        self.run_cmd("remove", "Fiona MacRae")
        code, out, err = self.run_cmd("new")
        self.assertEqual((code, out), (2, ""), "a list that is there stays")
        self.assertIn("There is a list with 1 name(s)", err)
        (self.shared / living.LIST).unlink()
        code, out, _ = self.run_cmd("new")
        self.assertEqual(code, 0)
        self.assertIn(f"The copy {living.BEFORE} still holds names", out)
        self.assertEqual(living.load(self.shared), {"names": [], "private": []})
        self.assertIn("Added 1 name(s)", self.run_cmd("add", "Fiona MacRae")[1])
        (self.shared / living.LIST).write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cmd("new")[0], 2, "a broken list is not a list that is gone")
        self.assertEqual((self.shared / living.LIST).read_text(encoding="utf-8"), "{")

    def test_a_private_path_is_inside_the_project(self):
        self.assertEqual(self.run_cmd("private", "data/family.json", "./notes/")[0], 0)
        self.assertEqual(living.load(self.shared)["private"], ["data/family.json", "notes"])
        for bad in ("/", ".", "../other", "/tmp/x"):
            self.assertEqual(self.run_cmd("private", bad)[0], 2, bad)
        self.run_cmd("private", "notes", "--undo")
        self.assertEqual(living.load(self.shared)["private"], ["data/family.json"])
        self.run_cmd("add", "Ingrid Solheim")
        self.assertEqual(living.load(self.shared)["private"], ["data/family.json"], "a new name keeps the paths")


class SharedCases(unittest.TestCase):
    """tests/fixtures/living-cases.json: other programs that use the rule read the same file."""

    def test_the_rule_gives_the_answer_of_each_shared_case(self):
        shared = json.loads((ROOT / "tests" / "fixtures" / "living-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len({case["id"] for case in shared["cases"]}), len(shared["cases"]))
        tags = {"born": "BIRT", "baptised": "BAPM", "died": "DEAT", "buried": "BURI"}
        for case in shared["cases"]:
            rows: list[str] = []
            for key, person in case["people"].items():
                self.assertLessEqual(set(person), {"name", "children", "kinds", *tags}, case["id"])
                given, surname = person["name"].split()
                rows += [f"0 @{key}@ INDI", f"1 NAME {given} /{surname}/"]
                for fact, tag in tags.items():
                    if fact in person:
                        rows += [f"1 {tag}", *([f"2 DATE {person[fact]}"] if person[fact] else [])]
                if person.get("children"):
                    rows.append(f"1 FAMS @F{key}@")
                for parent, other in case["people"].items():
                    if key in other.get("kinds", {}):
                        rows += [f"1 FAMC @F{parent}@", f"2 PEDI {other['kinds'][key]}"]
            for key, person in case["people"].items():
                if person.get("children"):
                    rows += [f"0 @F{key}@ FAM", f"1 HUSB @{key}@", *(f"1 CHIL @{child}@" for child in person["children"])]
            found = living.living_in(living.read_tree("\n".join(rows)), today=shared["today"])
            self.assertEqual(sorted(key.strip("@") for key in found), case["living"], f"{case['id']}: {case['why']}")

    def test_the_scan_gives_the_answer_of_each_shared_search(self):
        shared = json.loads((ROOT / "tests" / "fixtures" / "living-cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len({row["id"] for row in shared["searches"]}), len(shared["searches"]))
        for row in shared["searches"]:
            self.assertEqual(bool(living.find(row["text"], people(row["name"]))), row["found"], f"{row['id']}: {row['why']}")


class TreeTests(Case):
    def test_who_counts_as_living_in_a_tree_file(self):
        found = living.from_tree(TREE, today=2026)
        names = sorted(living.shown(e) for e in found["names"])
        self.assertEqual(names, ["MacRae, Fiona Catriona", "MacRae, Hamish", "Solheim, Fiona", "Solheim, Ingrid", "Solheim, Olav", "Weber, Marta", "Weber, Rolf"])
        self.assertEqual((found["people"], found["living"], found["no_birth"], found["claimed"], found["nameless"]), (13, 8, 3, 3, 2))
        # Anders: a death with a date. Greta: the same. Lotte: born in 1900. Karl: his child was born in 1900, so 1888 at the latest.
        # Wilhelm: the father of Karl, so 1876 at the latest. Marta: nothing is known. Fiona: a death with no date. Hamish: about 1910 can be 1920.
        # Olav: a death "about 1990" is no record. Rolf: "after 1890" has no latest year, and his death is in the future.
        # PERSON8 has no name, and PERSON12 is their own parent and has no given name: both count as living, and the scan cannot look for them.

    def test_a_baptism_a_burial_and_an_old_death(self):
        def person(*rows: str) -> int:
            return living.from_tree("0 @P1@ INDI\n1 NAME Karl /Weber/\n" + "\n".join(rows) + "\n0 TRLR\n", today=2026)["living"]

        self.assertEqual(person("1 CHR", "2 DATE 1720"), 0)
        self.assertEqual(person("1 BAPM", "2 DATE 1950"), 1)
        self.assertEqual(person("1 BIRT", "2 DATE 1860", "1 BAPM", "2 DATE 1935"), 0, "the birth year counts, and not the baptism of an adult")
        self.assertEqual(person("1 BIRT", "2 DATE 1860", "1 BAPM", "2 DATE AFT 1861"), 0)
        self.assertEqual(person("1 BIRT", "2 DATE 1985", "1 CHR", "2 DATE 1720"), 1)
        self.assertEqual(person("1 BAPM", "2 DATE AFT 1861"), 1)
        self.assertEqual(person("1 BIRT", "2 DATE 1940", "1 BURI", "2 DATE 5 MAY 1990"), 0, "a burial with a date proves the death")
        self.assertEqual(person("1 BIRT", "2 DATE 1940", "1 BURI", "2 PLAC Oslo"), 1)
        self.assertEqual(person("1 DEAT", "2 DATE ABT 1750"), 0, "nobody is born after their own death")
        self.assertEqual(person("1 DEAT", "2 DATE ABT 1910"), 1, "born before 1920, so maybe not 110 years ago")
        self.assertEqual(person("1 BIRT", "2 DATE 1985", "1 DEAT", "2 DATE ABT 1750"), 1, "a birth year counts more than a claimed death")
        self.assertEqual(person("1 DEAT", "2 DATE 2090"), 1)

    def test_only_a_child_by_birth_says_how_old_a_parent_is(self):
        def tree(child: str = "", family: str = "") -> int:
            return living.from_tree("0 @P@ INDI\n1 NAME Marta /Weber/\n1 FAMS @F@\n0 @C@ INDI\n1 NAME Karl /Weber/\n1 BIRT\n2 DATE 1900\n1 FAMC @F@\n"
                                    f"{child}0 @F@ FAM\n1 WIFE @P@\n1 CHIL @C@\n{family}0 TRLR\n", today=2026)["living"]

        for child, family in (("", ""), ("2 PEDI birth\n", ""), ("2 PEDI BIRTH\n", ""), ("", "2 _FREL Natural\n2 _MREL Natural\n"), ("1 ADOP\n1 FAMC @F@\n2 PEDI birth\n", "")):
            self.assertEqual(tree(child, family), 0, child + family)
        for child, family in (("2 PEDI adopted\n", ""), ("2 PEDI foster\n", ""), ("2 PEDI OTHER\n3 PHRASE step\n", ""), ("", "2 _FREL Natural\n2 _MREL Step\n"), ("1 ADOP\n2 DATE 1910\n2 FAMC @F@\n", "")):
            self.assertEqual(tree(child, family), 1, child + family)

    def test_a_parent_of_long_ago(self):
        def tree(child: str, parent: str = "1 BIRT\n2 DATE 1800\n", link: str = "") -> int:
            """How many count as living: the parent does not."""
            return living.from_tree(f"0 @P@ INDI\n1 NAME Marta /Weber/\n{parent}1 FAMS @F@\n0 @C@ INDI\n1 NAME Karl /Weber/\n{child}1 FAMC @F@\n{link}0 @F@ FAM\n1 WIFE @P@\n1 CHIL @C@\n0 TRLR\n", today=2026)["living"]

        for child in ("", "1 BIRT\n", "1 BIRT\n2 PLAC Oslo\n", "1 DEAT Y\n"):
            self.assertEqual(tree(child), 0, child or "nothing is known")
        for child in ("1 BIRT\n2 DATE 1950\n", "1 BIRT\n2 DATE AFT 1890\n", "1 BIRT\n2 DATE 1410 AH\n", "1 BAPM\n2 DATE 1950\n", "1 DEAT\n2 DATE ABT 1990\n"):
            self.assertEqual(tree(child), 1, child)
        for link in ("2 PEDI adopted\n", "2 PEDI foster\n", "2 PEDI OTHER\n"):
            self.assertEqual(tree("", link=link), 1, link)
        self.assertEqual(tree("", "1 BIRT\n2 DATE ABT 1805\n"), 0)
        self.assertEqual(tree("", "1 BIRT\n2 DATE ABT 1806\n"), 1, "about 1806 can be 1816")
        self.assertEqual(tree("", "1 DEAT\n2 DATE 1 JAN 1850\n"), 1, "born in 1850 at the latest, so the child in 1950 at the latest")

    def test_the_order_of_the_people_makes_no_difference(self):
        """Anders (1700) - Olav - Karl and Greta - Lotte (1850), child of Greta. Nobody but Anders and Lotte has a date."""
        rows = {"A": "1 NAME Anders /Solheim/\n1 BIRT\n2 DATE 1700\n1 FAMS @FAMILY1@", "B": "1 NAME Olav /Solheim/\n1 FAMC @FAMILY1@\n1 FAMS @FAMILY2@", "C": "1 NAME Karl /Solheim/\n1 FAMC @FAMILY2@",
                "D": "1 NAME Greta /Solheim/\n1 FAMC @FAMILY2@\n1 FAMS @FAMILY3@", "E": "1 NAME Lotte /Weber/\n1 BIRT\n2 DATE 1850\n1 FAMC @FAMILY3@"}
        for order in itertools.permutations(rows):
            text = "".join(f"0 @{key}@ INDI\n{rows[key]}\n" for key in order) + "0 @FAMILY1@ FAM\n1 CHIL @B@\n0 @FAMILY2@ FAM\n1 CHIL @C@\n1 CHIL @D@\n0 @FAMILY3@ FAM\n1 CHIL @E@\n0 TRLR\n"
            self.assertEqual(living.living_in(living.read_tree(text), today=2026), {}, order)

    def test_a_circle_in_the_file(self):
        both = "0 @A@ INDI\n1 NAME Karl /Weber/\n1 FAMS @FAMILY1@\n1 FAMC @FAMILY2@\n0 @B@ INDI\n1 NAME Rolf /Weber/\n1 FAMS @FAMILY2@\n1 FAMC @FAMILY1@\n0 @FAMILY1@ FAM\n1 CHIL @B@\n0 @FAMILY2@ FAM\n1 CHIL @A@\n0 TRLR\n"
        self.assertEqual(living.from_tree(both, today=2026)["living"], 2, "each is the parent of the other, and that says nothing")

    def test_the_same_name_in_another_script(self):
        found = living.from_tree("0 @P@ INDI\n1 NAME 小明 /王/\n2 ROMN Xiaoming /Wang/\n3 TYPE pinyin\n2 DATE 1700\n1 BIRT\n2 DATE 1990\n0 @Q@ INDI\n1 NAME Rinawati\n0 @R@ INDI\n1 NAME /Weber/\n0 TRLR\n", today=2026)
        self.assertEqual([living.shown(e) for e in found["names"]], ["王, 小明", "Wang, Xiaoming", "Rinawati"])
        self.assertEqual((found["living"], found["single"], found["nameless"]), (3, 1, 1))

    def test_the_year_of_today_decides(self):
        self.assertEqual(living.from_tree(TREE, today=2100)["living"], 3, "Marta and the person who is their own parent have no birth year, and 1990 is exactly 110 years before")
        self.assertIn("Weber, Lotte", [living.shown(e) for e in living.from_tree(TREE, today=1990)["names"]])

    def test_a_file_from_another_program(self):
        other = "\ufeff" + TREE.replace("\n", "\r\n").replace("1 NAME", "  1 name").replace("2 DATE", "2 date")
        self.assertEqual(living.from_tree(other, today=2026)["living"], 8)
        self.assertEqual(living.from_tree("this is no tree\n\n0\n1 NAME x\n", today=2026)["people"], 0)
        only_child = "0 @PERSON1@ INDI\n1 NAME Karl /Weber/\n1 FAMS @FAMILY1@\n0 @PERSON2@ INDI\n1 NAME Lotte /Weber/\n1 BIRT\n2 DATE 1900\n1 FAMC @FAMILY1@\n"
        self.assertEqual(living.from_tree(only_child, today=2026)["living"], 0, "the family is named only at the child and at the parent")

    def test_the_command_counts_and_writes_only_on_request(self):
        tree = self.box / "family.ged"
        tree.write_bytes(TREE.encode("utf-8"))
        code, out, _ = self.run_cmd("from-tree", tree, "--today", "2026")
        self.assertEqual(code, 0)
        self.assertIn("family.ged: 13 people. Living by the rule: 8.", out)
        self.assertIn("7 name(s) for the list", out)
        self.assertIn("Nothing was written", out)
        self.assertNotRegex(out, "Solheim|MacRae|Weber|Ingrid|Fiona")
        self.assertFalse((self.shared / living.LIST).exists())
        self.assertNotIn("shown", json.loads(self.run_cmd("from-tree", tree, "--today", "2026", "--json")[1]))
        self.assertIn("  Solheim, Ingrid", self.run_cmd("from-tree", tree, "--today", "2026", "--show")[1])

        self.run_cmd("add", "Ingrid Solheim", "Astrid Solheim")
        code, out, _ = self.run_cmd("from-tree", tree, "--today", "2026", "--write")
        self.assertIn("Added 6 name(s). The list of living people holds 8 now.", out)
        self.assertIn("Solheim, Astrid", [living.shown(e) for e in living.names(self.shared)], "a tree file never takes a name off the list")
        self.assertEqual(tree.read_bytes(), TREE.encode("utf-8"), "the tree file is never changed")

    def test_the_sample_tree_of_the_kit(self):
        code, out, _ = self.run_cmd("from-tree", ROOT / "tests" / "fixtures" / "lincoln.ged", "--today", "2026")
        self.assertIn("lincoln.ged: 6 people. Living by the rule: 1.", out)
        self.assertNotIn("Livingperson", out)

    def test_no_file_and_no_tree(self):
        self.assertEqual(self.run_cmd("from-tree", self.box / "none.ged")[0], 2)
        (self.box / "notes.txt").write_text("Dear Ingrid,\n", encoding="utf-8")
        code, _, err = self.run_cmd("from-tree", self.box / "notes.txt")
        self.assertEqual(code, 2)
        self.assertIn("GEDCOM", err)
        latin = self.box / "old.ged"
        latin.write_bytes("0 @PERSON1@ INDI\n1 NAME Renée /Weber/\n1 BIRT\n2 DATE 1990\n".encode("cp1252"))
        self.assertIn("  Weber, Renée", self.run_cmd("from-tree", latin, "--show")[1])


class ScanTests(Case):
    def setUp(self):
        super().setUp()
        self.run_cmd("add", "Ingrid Solheim", "MacRae, Fiona Catriona")
        (self.box / "site").mkdir()
        (self.box / "site" / "index.html").write_text("<h1>The Solheim family</h1>\n<p>Anders Solheim came in 1880.</p>\n<p>His great-granddaughter <b>Ingrid</b> Solheim lives in Bergen.</p>\n", encoding="utf-8")
        (self.box / "site" / "people.csv").write_text('name,born\n"Solheim, Anders",1880\n"MacRae, Fiona",1930\n', encoding="utf-8")
        (self.box / "site" / "clean.md").write_text("# Anders Solheim (1880-1950)\n\nHe was a cooper.\n", encoding="utf-8")

    def test_it_reports_the_file_and_the_line_and_hides_the_name(self):
        code, out, _ = self.run_cmd("scan", self.box / "site")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"site/index\.html:3\s+I\.\.\. S\.\.\.")
        self.assertRegex(out, r"site/people\.csv:3\s+F\.\.\. M\.\.\.")
        self.assertIn("2 place(s) in 2 file(s) name a living person", out)
        self.assertIn("3 file(s) read, for 2 name(s).", out)
        self.assertNotRegex(out, "Ingrid|Fiona|MacRae")
        self.assertRegex(self.run_cmd("scan", self.box / "site", "--show")[1], r"index\.html:3\s+Solheim, Ingrid")

    def test_json_for_an_agent(self):
        code, out, _ = self.run_cmd("scan", self.box / "site" / "people.csv", "--json")
        found = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(found["hits"], [{"file": str(self.box / "site" / "people.csv"), "line": 3, "name": "F... M...", "kind": "name"}])
        self.assertEqual((found["files"], found["names"], found["skipped"], found["tested"]), (1, 2, [], False))

    def test_a_clean_folder_is_no_proof(self):
        code, out, _ = self.run_cmd("scan", self.box / "site" / "clean.md")
        self.assertEqual(code, 0)
        self.assertIn("No name of the list was found. That is no proof", out)

    def test_it_says_what_it_passed_over(self):
        photos = self.box / "photos"
        photos.mkdir()
        (photos / "ingrid-solheim-2019.jpg").write_bytes(b"\xff\xd8\xff\xe0 Ingrid Solheim")
        (photos / "scan.bin").write_bytes(b"\x00\x01 Ingrid Solheim")
        (photos / "big.txt").write_bytes(b"Ingrid Solheim\n" + b"x" * living.MOST)
        (photos / ".git").mkdir()
        (photos / ".git" / "config").write_text("Ingrid Solheim", encoding="utf-8")
        if os.name == "posix":
            (photos / "link.txt").symlink_to(self.box / "site" / "index.html")
        code, out, _ = self.run_cmd("scan", photos)
        self.assertEqual(code, 1, "the name of a file can name a person too")
        self.assertRegex(out, r"ingrid-solheim-2019\.jpg \(the name of the file\)\s+I\.\.\. S\.\.\.")
        self.assertIn("1 place(s) in 1 file(s)", out)
        self.assertIn("0 file(s) read", out)
        self.assertIn("2 file(s) not text", out)
        self.assertIn("1 file(s) more than 4 MB", out)
        self.assertRegex(out, r"Look at these yourself: .*big\.txt")
        self.assertNotIn(".git", out)
        found = json.loads(self.run_cmd("scan", photos, "--json")[1])
        self.assertIn({"file": str(photos / "scan.bin"), "why": "not text"}, found["skipped"])
        if os.name == "posix":
            self.assertIn({"file": str(photos / "link.txt"), "why": "a link"}, found["skipped"])

    def test_an_initial_only_on_request(self):
        (self.box / "site" / "list.txt").write_text("I. Solheim, Bergen\n", encoding="utf-8")
        self.assertEqual(self.run_cmd("scan", self.box / "site" / "list.txt")[0], 0)
        code, out, _ = self.run_cmd("scan", self.box / "site" / "list.txt", "--initials")
        self.assertEqual(code, 1)
        self.assertIn("(only an initial)", out)

    def test_no_list_and_no_path(self):
        code, _, err = self.run_cmd("scan", self.box / "nothing")
        self.assertEqual(code, 2)
        self.assertIn("There is no", err)
        for name in (living.LIST, living.SEEN):
            (self.shared / name).unlink(missing_ok=True)
        code, out, err = self.run_cmd("scan", self.box / "site")
        self.assertEqual((code, out), (2, ""), "no list is no clean result")
        self.assertIn('living.py add "Given Surname"', err)


class CanaryTests(Case):
    def test_it_passes_and_touches_nothing(self):
        self.run_cmd("add", "Ingrid Solheim")
        before = (self.shared / living.LIST).read_bytes()
        (self.box / "page.md").write_text("Ingrid Solheim\n", encoding="utf-8")
        self.assertIn("Nobody has tested the scan here", self.run_cmd("scan", self.box)[1])
        with mock.patch.object(living, "names", wraps=living.names) as asked:
            code, out, _ = self.run_cmd("canary")
            self.assertNotIn(self.shared, [call.args[0] for call in asked.call_args_list], "it does not read the real list")
        self.assertEqual(code, 0)
        self.assertIn("all three forms", out)
        self.assertEqual((self.shared / living.LIST).read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.box.iterdir()), ["page.md"])
        self.assertIn("The scan passed its test on 20", self.run_cmd("scan", self.box)[1])
        self.assertTrue(json.loads(self.run_cmd("scan", self.box, "--json")[1])["tested"])

    def test_a_scan_that_finds_nothing_fails(self):
        with mock.patch.object(living, "find", return_value=[]):
            code, out, _ = self.run_cmd("canary")
        self.assertEqual(code, 1)
        for form in ("the plain name (plain.txt)", "Surname, Given (index.csv)", "the name inside HTML (page.html)"):
            self.assertIn(f"The scan did not find {form}.", out)
        self.assertIn("FAILED", out)
        self.run_cmd("add", "Ingrid Solheim")
        self.assertIn("The last test of the scan failed", self.run_cmd("scan", self.box)[1])

    def test_a_scan_that_finds_everything_fails(self):
        with mock.patch.object(living, "find", return_value=[(1, 0, "name")]):
            problems = living.canary()
        self.assertEqual(problems, ["The scan found a name in the clean file."])

    def test_a_scan_without_the_step_for_web_pages_fails(self):
        with mock.patch.object(living, "TAG", living.re.compile(r"(?!)")):
            self.assertEqual(living.canary(), ["The scan did not find the name inside HTML (page.html)."])

    def test_a_test_of_another_version_does_not_count(self):
        self.assertEqual(self.run_cmd("canary")[0], 0)
        self.assertTrue(living.tested(self.shared)[0])
        with mock.patch.object(living, "tool", return_value="another"):
            ok, said = living.tested(self.shared)
        self.assertEqual((ok, "since the tool changed" in said), (False, True))
        self.assertFalse(living.tested(self.box)[0])


if __name__ == "__main__":
    unittest.main()
