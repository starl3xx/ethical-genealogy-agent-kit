#!/usr/bin/env python3
"""Offline tests for tools/tree_file.py. A small stand-in plays the outside program; the weekly check uses the real one."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap_skills as bs  # noqa: E402
import living  # noqa: E402
import tree_file  # noqa: E402

STAND_IN = '''
import json, os, sys, urllib.request
def marks(path):  # like the real program, it hides a person who is marked as confidential; FORGETS plays a program with a fault
    blocks = open(path, encoding="utf-8").read().split("\\n0 ")
    return blocks, {b.split()[0]: "RESN confidential" in b and "FORGETS THE MARK" not in blocks[0] for b in blocks if " INDI" in b.split("\\n")[0]}
def main():
    args = sys.argv[1:]
    if args[0] == "parse" and args[1].endswith("tree.ged"):
        print(json.dumps({"individuals": {k: {"name": "Living" if v else "Somebody", "redacted": v} for k, v in marks(args[1])[1].items()}}))
    elif args[0] == "export-gedcom":
        blocks, hidden = marks(args[1])
        kept = [b.split("\\n")[0] + "\\n1 NAME Living" if hidden.get(b.split()[0]) and "FORGETS THE COPY" not in blocks[0] else b for b in blocks]
        with open(args[args.index("--output") + 1], "x", encoding="utf-8") as out:
            out.write("\\n0 ".join(kept))
        print(json.dumps({"counts": {"individuals": len(hidden), "families": 0, "sources": 1}, "redact_living": "SHOWS ALL" not in blocks[0], "redacted_individuals": sum(hidden.values())}))
    elif args[0] == "parse":
        people = {"@I5@": {"name": "Robert Lincoln", "birth_year": 1843, "death_year": 1826}, "@I6@": {"name": "Living", "birth_year": None, "death_year": None}}
        print(json.dumps({"individuals": people}))
    elif args[0] == "validate" and "broken.ged" in args[1]:
        print(json.dumps({"ok": False, "error": "This is no tree."})); return 1
    elif args[0] == "validate" and "paged" in args[1]:  # like version 0.2.0: 25 issues at first, at most 1000 for one call
        at = {k: int(args[args.index(k) + 1]) if k in args else n for k, n in (("--limit", 25), ("--offset", 0))}
        first, end = at["--offset"], at["--offset"] + at["--limit"]
        if first and "stops" in args[1]:
            return 1
        issues = [{"severity": "warning", "code": "unsourced_individual", "xref": f"@P{n}@", "message": "No source"} for n in range(2100)]
        print(json.dumps({"ok": True, "summary": {"individuals": 2100, "families": 0, "sources": 0, "errors": 0, "warnings": 2100}, "issues": issues[first:end],
                          "pagination": {"next_offset": end if end < 2100 else None}}))
    elif args[0] == "validate":
        issues = [{"severity": "warning", "code": "unsourced_individual", "xref": "@I6@", "message": "Individual has no attached source citations"}] * 12
        issues.append({"severity": "error", "code": "birth_after_death", "xref": "@I5@", "message": "Birth year (1843) is after death year (1826)"})
        issues.append({"severity": "error", "code": "a_new_code", "xref": "", "message": "Something new" + " @P9@" * 200})
        print(json.dumps({"ok": False, "summary": {"individuals": 1, "families": 2, "sources": 1200, "errors": 2, "warnings": 12}, "issues": issues}))
    else:
        try:
            urllib.request.urlopen("https://example.org/", timeout=5)
            net = "open"
        except OSError as err:
            net = str(err)
        saw = [open(a, "rb").read().decode("utf-8", "replace") for a in args if a.endswith(".ged") and os.path.isfile(a)]
        print(json.dumps({"args": args, "net": net, "env": sorted(os.environ), "saw": saw}))
    return 0
'''


class TreeFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        self.addCleanup(setattr, tree_file, "NEEDS", tree_file.NEEDS)
        tree_file.NEEDS = (3, 10)  # the stand-in runs everywhere

    def put(self, commit: str | None = None, pinned: bool = True) -> None:
        program = tree_file.home(self.root) / "open_genealogy"
        program.mkdir(parents=True, exist_ok=True)
        (program / "__init__.py").touch()
        (program / "cli.py").write_text(STAND_IN, encoding="utf-8")
        record = self.root / ".agents" / "skills" / ".upstream-manifest.json"
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({"skills": {tree_file.NAME: {"commit": commit or bs.UPSTREAM_SOURCES[tree_file.NAME]["commit"], "pinned": pinned}}}), encoding="utf-8")

    def tree(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = tree_file.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_what_is_in_place(self):
        self.assertEqual(tree_file.state(self.root), "none")
        self.assertIn("tree_file.py install", self.tree("check", "a.ged")[2])
        self.put()
        self.assertEqual(tree_file.state(self.root), "ready")
        self.put("0" * 40)
        self.assertEqual(tree_file.state(self.root), "old")
        self.assertIn("another version", self.tree("find", "a.ged", "x")[2])
        self.put("f" * 40, pinned=False)
        self.assertEqual(tree_file.state(self.root), "ready", "the person chose the newest version")
        tree_file.NEEDS = (9, 0)
        self.assertEqual(tree_file.state(self.root), "python")
        self.assertIn("needs Python", self.tree("check", "a.ged")[2])
        self.assertIn("needs Python", self.tree("install")[2])

    def test_no_network_and_no_token(self):
        self.put()
        with mock.patch.dict(os.environ, {"NARA_API_KEY": "secret", "GITHUB_TOKEN": "secret", "PYTHONPATH": "/nowhere"}):
            code, out, _ = self.tree("find", "a.ged", "Lincoln", "--limit", "5")
        said = json.loads(out)
        self.assertEqual((code, said["args"]), (0, ["search", "a.ged", "Lincoln", "--limit", "5"]))
        self.assertIn("without network", said["net"])
        self.assertLessEqual(set(said["env"]), {*tree_file.KEEP, "LC_CTYPE", "__CF_USER_TEXT_ENCODING"})

    def test_living_people_stay_hidden(self):
        self.put()
        program = ("--no-redact", "--no-red", "--no-", "--no", "--n", "--no-redact=1", "--living-cutoff", "--liv", "--with-living", "--strict", "-x")
        files = {"compare": ("a.ged", "b.ged"), "find": ("a.ged", "x")}
        for command in tree_file.COMMANDS:
            for flag in program:
                code, out, err = self.tree(command, *files.get(command, ("a.ged",)), flag)
                self.assertEqual((code, out), (2, ""), f"{command} {flag}")
                self.assertIn("always stay hidden", err)
        self.assertNotIn("redact", str(tree_file.OPTIONS))

    def test_check_puts_the_worst_first(self):
        self.put()
        code, out, _ = self.tree("check", "family.ged")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("family.ged: 1 person, 2 families, 1,200 sources. 2 errors, 12 warnings.\n"), out)
        self.assertLess(out.index("ERROR: Born after they died (1)"), out.index("WARNING: No source (12)"))
        self.assertIn("  @I5@ Robert Lincoln (1843–1826): Birth year (1843) is after death year (1826)", out)
        self.assertIn("ERROR: a new code (1)\n  - Something new", out)
        self.assertLess(max(map(len, out.splitlines())), 400, "a very long message is cut")
        self.assertEqual(out.count("  @I6@ Living\n"), 10)
        self.assertIn("... and 2 more (--most 12)", out)
        self.assertEqual(len(json.loads(self.tree("check", "family.ged", "--json")[1])["issues"]), 14)
        self.assertEqual(self.tree("check", "broken.ged")[2], "ERROR: This is no tree.\n")

    def test_check_reads_every_page_of_the_answer(self):
        self.put()
        self.assertIn("WARNING: No source (2100)", self.tree("check", "paged.ged")[1])
        found = json.loads(self.tree("check", "paged.ged", "--json")[1])
        self.assertEqual([i["xref"] for i in found["issues"]], [f"@P{n}@" for n in range(2100)], "each issue once, in order")
        self.assertNotIn("pagination", found)
        code, out, err = self.tree("check", "paged-stops.ged")
        self.assertEqual((code, out), (2, ""), "half a list is no answer")
        self.assertIn("before the end of its list", err)

    def test_a_word_too_few_never_opens_another_file(self):
        self.put()
        for command in ("find", "line", "gaps"):
            for more in ((), ("--reference-year", "2000"), ("--reference-year=2000",)):
                code, out, err = self.tree(command, "a.ged", *more)
                self.assertEqual((code, out), (2, ""), command)
                self.assertIn("Also give", err)
        self.assertIn("Give the tree file", self.tree("page", "--output", "mine.ged")[2], "the value of an option is not the tree")

    def test_what_a_command_needs(self):
        self.put()
        self.assertIn("Give the tree file", self.tree("check", "notes.txt")[2])
        self.assertIn("two tree files", self.tree("compare", "a.ged")[2])
        self.assertIn("--output tree.html", self.tree("page", "a.ged")[2])
        (self.root / "there.html").write_text("mine", encoding="utf-8")
        self.assertIn("is there already", self.tree("page", "a.ged", "--output", "there.html")[2])
        self.assertEqual((self.root / "there.html").read_text(encoding="utf-8"), "mine")
        self.assertEqual(json.loads(self.tree("page", "a.ged", "-o", "new.html")[1])["args"], ["export-atlas", "a.ged", "--output", "new.html"])
        self.assertEqual(json.loads(self.tree("gaps", "a.ged", "@I1@")[1])["args"], ["ahnentafel", "a.ged", "@I1@", "--format", "markdown"])
        self.assertEqual(self.tree("delta-apply", "a.json")[0], 2, "a command that writes is not for agents")
        self.assertEqual([self.tree()[0], self.tree("--help")[0]], [2, 0])

    TREE = ("0 HEAD\n1 NOTE HEADNOTE\n0 @P91@ INDI\n1 NAME Ingrid /Solheim/\n1 BIRT\n2 DATE 1985\n0 @P92@ INDI\n1 NAME Olav /Solheim/\n1 BIRT\n2 DATE 1935\n1 DEAT\n2 DATE ABT 1995\n"
            "0 @P93@ INDI\n1 NAME Marta /Weber/\n0 @P94@ INDI\n1 NAME Anders /Solheim/\n1 CHR\n2 DATE 1720\n1 OBJE\n2 FILE " + "/".join(["", "Users", "somebody", "Pictures", "grave.jpg"]) + "\n2 FILE https://example.org/a/b.jpg\n1 NOTE Farmer.\n0 TRLR\n")

    def copy(self, text: str, *more: str, encoding: str = "utf-8") -> tuple[int, str, str, str]:
        source, made = self.root / "family.ged", self.root / "cousin.ged"
        source.write_bytes(text.encode(encoding))
        before = source.read_bytes()
        made.unlink(missing_ok=True)
        code, out, err = self.tree("copy", "family.ged", "--output", "cousin.ged", *more)
        self.assertEqual(source.read_bytes(), before, "the tree file is never changed")
        return code, out, err, made.read_text(encoding="utf-8") if made.exists() else ""

    def test_a_copy_hides_who_may_be_living_by_the_rule_of_the_kit(self):
        self.put()
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            code, out, err, made = self.copy(self.TREE, encoding=encoding)
            self.assertEqual((code, err), (0, ""), encoding)
            self.assertNotRegex(made, "Ingrid|Olav|Marta|1985|1995|Users|somebody", "a death that is only about a year is no proof")
            self.assertIn("1 NAME Anders /Solheim/\n1 CHR\n2 DATE 1720\n1 OBJE\n2 FILE grave.jpg\n2 FILE https://example.org/a/b.jpg\n", made)
            self.assertIn("cousin.ged: 4 people, 0 families, 1 source.", out)
            self.assertIn("3 people are hidden", out)
            self.assertIn("For 1 of them your file has no date", out)
            self.assertNotIn("READ THESE LINES", out)
        if os.name != "nt":
            self.assertEqual((self.root / "cousin.ged").stat().st_mode & 0o077, 0, "only you can read it")

    def field(self, name: str, more: str = "", encoding: str = "utf-8", end: str = "\n") -> tuple[str, str]:
        """What is left of the name field of somebody who died, beside a living Ingrid Solheim and a living Rinawati, and the other name fields."""
        text = (f"0 HEAD\n0 @P1@ INDI\n1 NAME {name}\n{more}1 BIRT\n2 DATE 1850\n1 DEAT\n2 DATE 2 FEB 1910\n1 NOTE Ingrid Solheim has the letters.\n"
                "0 @P2@ INDI\n1 NAME Ingrid /Solheim/\n1 BIRT\n2 DATE 1985\n0 @P3@ INDI\n1 NAME Rinawati\n1 BIRT\n2 DATE 1985\n0 TRLR\n")
        data = text.replace("\n", end).encode(encoding)
        people = living.read_tree(text)
        now, found = tree_file.foreign_names(data, people, set(living.living_in(people)))
        said = now.decode(encoding if encoding == "cp1252" or now == data else "utf-8").replace(end, "\n")
        self.assertEqual(found, ["@P1@"] if said.lstrip("\ufeff") != text else [])
        self.assertIn("1 NOTE Ingrid Solheim has the letters.\n0 @P2@ INDI\n1 NAME Ingrid /Solheim/\n", said, "the rest is the work of the program")
        own, rest = said.split("1 NAME", 1)[1].split("1 BIRT", 1)[0].split("\n", 1)
        return own.removeprefix(" "), rest

    def test_the_name_of_the_dead_names_no_living_person(self):
        for given, left in (
            ("Mary /Jones/ mother of Ingrid Solheim", "Mary /Jones/"),
            ("Mary /Jones/ (Solheim, Ingrid)", "Mary /Jones/"),
            ("Mary /Jones/ mother of Rinawati", "Mary /Jones/"),
            ("Ingrid /Jones/ married Solheim", "Ingrid /Jones/"),
            ("Baby of Ingrid Solheim /Jones/", "Baby /Jones/"),
            ("Mary (mother of Ingrid Solheim) /Jones/", "Mary /Jones/"),
            ("Mary /Jones (see Ingrid Solheim)/", "Mary /Jones/"),
            ("Mother of Ingrid /Solheim/", "Mother /Solheim/"),
            ("mother of Ingrid Solheim", ""),
            ("Mary Jones mother of Ingrid Solheim", "Mary Jones"),
            # The own name of the dead stays, also when it is like the name of a living person.
            ("Mary /Jones/ Jr.", "Mary /Jones/ Jr."), ("Ingrid Solheim /Jones/", "Ingrid Solheim /Jones/"), ("Rinawati /Halim/", "Rinawati /Halim/"),
            ("Ingrid /Solheim Berg/", "Ingrid /Solheim Berg/"), ("Ingrid /Solheim Berg/ II", "Ingrid /Solheim Berg/ II"), ("Jan /van der Berg/", "Jan /van der Berg/"), ("Ingrid van der /Solheim/", "Ingrid van der /Solheim/"), ("/Solheim/ Ingrid", "/Solheim/ Ingrid"), ("ingrid /solheim/", "ingrid /solheim/"), ("/Jones/", "/Jones/"),
        ):
            for encoding in ("utf-8", "utf-8-sig", "utf-16"):
                with self.subTest(given=given, encoding=encoding):
                    self.assertEqual(self.field(given, encoding=encoding)[0], left)
        self.assertEqual(self.field("Zoë /Brontë/ mother of Ingrid Solheim", encoding="cp1252", end="\r\n")[0], "Zoë /Brontë/")
        more = "2 GIVN Mary\n2 NSFX mother of Ingrid Solheim\n2 NOTE Ingrid Solheim\n2 ROMN Mary /Jones/ mother of Ingrid Solheim\n"
        self.assertEqual(self.field("Mary /Jones/", more)[1], "2 GIVN Mary\n2 NSFX\n2 NOTE Ingrid Solheim\n2 ROMN Mary /Jones/\n")
        for more in ("2 CONC rid Solheim\n", "2 CONC rid\n2 CONT Solheim, and of\n2 CONC  Olav\n"):  # a long name goes on in the next row
            self.assertEqual(self.field("Mary /Jones/ mother of Ing", more + "2 GIVN Mary\n"), ("Mary /Jones/", "2 GIVN Mary\n"))
        kept = "2 CONC s/ Jr.\n2 NSFX J\n3 CONC r.\n2 NOTE mother of Ing\n3 CONC rid Solheim\n"
        self.assertEqual(self.field("Mary /Jone", kept), ("Mary /Jone", kept))

    def test_every_command_gets_the_tree_without_that_name(self):
        self.put()
        tree = "0 HEAD\n0 @P1@ INDI\n1 NAME Mary /Jones/ mother of Ingrid Solheim\n1 DEAT\n2 DATE 2 FEB 1910\n0 @P2@ INDI\n1 NAME Ingrid /Solheim/\n1 BIRT\n2 DATE 1985\n0 TRLR\n"
        (self.root / "a.ged").write_text(tree, encoding="utf-8")
        (self.root / "b.ged").write_text(tree.replace(" mother of Ingrid Solheim", ""), encoding="utf-8")
        for args, trees in ((("find", "a.ged", "Mary"), 1), (("line", "a.ged", "@P1@"), 1), (("gaps", "a.ged", "@P1@"), 1), (("page", "a.ged", "--output", "p.html"), 1),
                            (("compare", "b.ged", "a.ged"), 2), (("compare", "a.ged", "a.ged"), 2)):
            with self.subTest(args=args):
                code, out, err = self.tree(*args)
                saw = json.loads(out)["saw"]
                self.assertEqual((code, len(saw)), (0, trees))
                for text in saw:
                    self.assertIn("1 NAME Mary /Jones/\n", text)
                self.assertIn("The record is @P1@.", err)
                self.assertNotRegex(err, "Ingrid|Solheim|Mary")
        self.put("0" * 40)
        self.assertEqual(self.tree("find", "a.ged", "Mary")[2].count("another version"), 1)
        self.put()
        code, out, err = self.tree("find", "b.ged", "Mary")
        self.assertEqual((code, err, json.loads(out)["args"][1]), (0, "", "b.ged"), "a tree without such a name is read where it is")
        self.assertIn("mother of Ingrid Solheim", (self.root / "a.ged").read_text(encoding="utf-8"), "the tree file is never changed")
        code, out, err, made = self.copy(tree)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("1 NAME Mary /Jones/\n", made)
        self.assertIn("The record is @P1@.", out)
        self.assertNotRegex(out + made, "Ingrid|READ THESE LINES")

    def test_the_private_marks_of_other_programs_count(self):
        given = ["0 @P1@ INDI", "1 _PRIV Y", "1 EVEN", "2 _PRIV", "1 NOTE the tag _PRIV", "2 CONT 1 _PRIV Y", "1 _PRIVY x", "1 _FLGS", "2 _MINE", "2 __PRIVATE", "2 __LIVING",
                 "1 OCCU x", "2 _FLGS", "3 __private", "3 _MINE", "2 __PRIVATE", "1 _FLGS", "0 @P2@ INDI", "1 __PRIVATE", "1 X", "2 __PRIVATE", ""]
        left = {1: "1 _PRIVATE Y", 3: "2 _PRIVATE", 9: "1 __PRIVATE", 10: "1 __LIVING", 13: "2 __private"}
        for end in ("\n", "\r\n", "\r"):
            for encoding in ("utf-8", "utf-8-sig", "utf-16"):
                with self.subTest(end=end, encoding=encoding):
                    made = tree_file.known_marks(end.join(given).encode(encoding)).decode("utf-8")
                    self.assertEqual(made.lstrip("\ufeff").split(end), [left.get(n, row) for n, row in enumerate(given)])
        for data in (b"0 @P1@ INDI\n1 _FLGS\n2 _MINE\n", "0 @P1@ INDI\n1 NAME Zo\u00eb\n".encode("utf-16")):
            self.assertIs(tree_file.known_marks(data), data, "nothing to do: the same file")
        self.put()
        tree = "0 HEAD\n0 @P1@ INDI\n1 NAME Mary /Jones/\n1 DEAT\n2 DATE 2 FEB 1910\n1 EVEN\n2 _PRIV Y\n0 TRLR\n"
        (self.root / "a.ged").write_text(tree, encoding="utf-8")
        code, out, err = self.tree("find", "a.ged", "Mary")
        self.assertEqual((code, err, json.loads(out)["saw"]), (0, "", [tree.replace("_PRIV ", "_PRIVATE ")]))
        self.assertIn("2 _PRIVATE Y\n", self.copy(tree)[3])
        self.assertEqual((self.root / "a.ged").read_text(encoding="utf-8"), tree, "the tree file is never changed")

    def test_compare_says_what_it_does_not_look_at(self):
        self.put()
        for name in ("a.ged", "b.ged"):
            (self.root / name).write_text("0 HEAD\n0 TRLR\n", encoding="utf-8")
        answer = json.loads(self.tree("compare", "a.ged", "b.ged")[1])
        self.assertIn("does not look at full dates, places, notes, sources or quotations", answer["what_this_compares"])
        self.assertEqual(answer["args"], ["diff", "a.ged", "b.ged"])
        self.assertNotIn("what_this_compares", json.loads(self.tree("find", "a.ged", "x")[1]))

    def test_the_mark_goes_to_the_right_person_in_every_kind_of_line(self):
        for end in (b"\n", b"\r\n", b"\r"):
            data = end.join([b"0 HEAD", b"0 @P91@ INDI", b"1 NAME A /B/", b"  0  @P911@  INDI ", b"0 @P91@ FAM", b"0 @P92@ INDI", b""])
            self.assertEqual(tree_file.marked(data, {"@P91@", "@P92@"}).split(end),
                             [b"0 HEAD", b"0 @P91@ INDI", b"1 RESN confidential", b"1 NAME A /B/", b"  0  @P911@  INDI ", b"0 @P91@ FAM", b"0 @P92@ INDI", b"1 RESN confidential", b""])

    def test_a_program_with_a_fault_gives_no_copy(self):
        self.put()
        for fault in ("FORGETS THE MARK", "FORGETS THE COPY", "SHOWS ALL"):
            code, out, err, made = self.copy(self.TREE.replace("HEADNOTE", fault))
            self.assertEqual((code, out, made), (2, "", ""), fault)
            self.assertIn("did not pass the check", err)
            self.assertNotRegex(err, "Ingrid|Solheim")

    def test_a_copy_names_the_lines_to_read_first(self):
        self.put()
        living.add(living.home(), [{"given": "Astrid", "surname": "Moen"}])
        note = "Farmer.\n1 NOTE Told by Ing\n2 CONC rid Solheim, his niece.\n1 NOTE Letter from Astrid Moen.\n1 NOTE Scan in C:" + "\\".join(["", "Users", "somebody", "scans"]) + "\n1 NOTE See " + "/".join(["https://example.org", "home", "x"])
        code, out, _, made = self.copy(self.TREE.replace("Farmer.", note))
        rows = made.split("\n")
        want = [n for n, row in enumerate(rows, 1) if "Told by" in row or "Astrid" in row or "Scan in" in row]
        self.assertEqual((code, len(want)), (0, 3))
        self.assertIn(f"a folder of your computer: {', '.join(map(str, want))}.", out)
        self.assertNotRegex(out, "Ingrid|Astrid", "the lines, and not the names")
        code, out, _, _ = self.copy(self.TREE.replace("Anders", "Ingrid Anna").replace("Farmer.", note))
        self.assertIn("1 name of a living person is also the name of somebody who died", out)

    def test_a_copy_that_cannot_be_checked_is_not_made(self):
        self.put()
        self.assertIn("holds no people", self.copy("Dear Ingrid,\n")[2])
        code, _, err, made = self.copy(self.TREE.replace("@P93@", "@P9 3@"))
        self.assertEqual((code, made), (2, ""))
        self.assertIn("a record number that this tool cannot read", err)
        (self.root / "there.ged").write_text("mine", encoding="utf-8")
        for output, said in (("there.ged", "is there already"), ("family.ged", "is there already"), ("tree.html", "--output cousin.ged")):
            self.assertIn(said, self.tree("copy", "family.ged", "--output", output)[2])
        self.assertIn("--output cousin.ged", self.tree("copy", "family.ged")[2])
        self.assertIn("Give the tree file", self.tree("copy", "--output", "x.ged")[2])
        self.assertEqual((self.root / "there.ged").read_text(encoding="utf-8"), "mine")
        self.put("0" * 40)
        self.assertIn("needs the version of the program", self.tree("copy", "family.ged", "--output", "x.ged")[2])

    def test_the_installer_puts_a_program_beside_the_skills(self):
        info = bs.UPSTREAM_SOURCES[tree_file.NAME]
        files = {"LICENSE": b"MIT", "THIRD_PARTY_NOTICES.md": b"n\n", f"{info['subpath']}/open_genealogy/cli.py": b"x = 1\n", "packages/open-genealogy-mcp/src/server.py": b"x = 1\n"}
        tree = {"blobs": {k: bs.git_blob_sha(v) for k, v in files.items()}, "links": []}
        with contextlib.redirect_stdout(io.StringIO()) as out, mock.patch.dict(info, {"python": (3, 10)}), mock.patch.object(bs, "list_upstream_tree", return_value=tree), \
                mock.patch.dict(bs.sync_files_into_skill.__kwdefaults__, fetcher=lambda repo, ref, rel: files[rel]):
            self.assertEqual(bs.main(["sync", "--source", tree_file.NAME, "--target", str(self.root)]), 0)
            self.assertEqual(sorted(bs.installed_files(tree_file.home(self.root))), ["LICENSE", "THIRD_PARTY_NOTICES.md", "open_genealogy/cli.py"])
            self.assertFalse((self.root / ".claude").exists(), "no agent finds it as a skill")
            self.assertEqual(tree_file.state(self.root), "ready")
            info["python"] = (9, 0)
            self.assertEqual(bs.main(["sync", "--source", tree_file.NAME, "--target", str(self.root)]), 0)
        self.assertIn("needs Python 9.0", out.getvalue())

    def test_the_skill_names_only_commands_that_exist(self):
        text = (ROOT / "skills" / "family-tree-file" / "SKILL.md").read_text(encoding="utf-8")
        self.assertLessEqual(set(re.findall(r"tree_file\.py ([a-z]+)", text)), {*tree_file.COMMANDS, "install", "status"})
        for command in tree_file.COMMANDS:
            self.assertIn(f"tree_file.py {command} ", text)


if __name__ == "__main__":
    unittest.main()
