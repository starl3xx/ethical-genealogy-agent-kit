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
import tree_file  # noqa: E402

STAND_IN = '''
import json, os, sys, urllib.request
def main():
    args = sys.argv[1:]
    if args[0] == "parse":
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
        print(json.dumps({"args": args, "net": net, "env": sorted(os.environ)}))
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
