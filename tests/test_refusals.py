#!/usr/bin/env python3
"""Offline tests for tools/refusals.py, and for the search log and the breaker of tools/coord.py that use it."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import coord  # noqa: E402
import refusals  # noqa: E402

RESULTS = b"<html><title>Search results</title><body>" + b"<p>Abraham Lincoln, 51, lawyer, Springfield</p>" * 200
CHALLENGE = b"<html><head><title>Just a moment...</title></head><body><div id='cf-challenge-running'></div></body></html>"


class MarkTests(unittest.TestCase):
    def test_each_kind_has_its_marks(self):
        for kind, status, page in (
            ("captcha", 403, CHALLENGE), ("captcha", 200, CHALLENGE), ("captcha", 503, b"<title>Just a moment...</title>"),
            ("captcha", 200, b"<title>Making sure you're not a bot!</title>"), ("captcha", None, b"<p>Please complete the CAPTCHA to go on.</p>"),
            ("captcha", 200, b"<html><iframe src='/_Incapsula_Resource?x=1'>Request unsuccessful. Incapsula incident ID: 1-2</iframe></html>"),
            ("captcha", 200, b"<script src='https://challenges.cloudflare.com/turnstile/v0/api.js'></script><p>One moment</p>"),
            ("login", 401, b""), ("login", 200, b"<form><input type='password' name='p'></form>"), ("login", 200, b"<p>Please sign in to continue.</p>"),
            ("too-many", 429, b""), ("too-many", 429, CHALLENGE), ("too-many", 200, b"<h1>Too Many Requests</h1>"),
            ("blocked", 403, b""), ("blocked", 451, b""), ("blocked", 200, b"<title>Access Denied</title>You don't have permission to access this server."),
            ("blocked", 200, "<title>Toegang geweigerd</title>"), ("blocked", 200, b"<p>Zugriff verweigert</p>"),
            ("error", 500, b""), ("error", 503, b""), ("error", 504, b"<p>upstream</p>"), ("error", 200, b"<title>502 Bad Gateway</title>"),
            ("paywall", 402, b""), ("paywall", 200, b"<p>Subscribe to view this record.</p>"),
        ):
            with self.subTest(kind=kind, status=status, page=page[:40]):
                self.assertEqual(refusals.name(status, page), kind)

    def test_a_real_answer_is_no_refusal(self):
        long_page = RESULTS + b"<a href='/login'>Sign in to continue</a><script src='https://www.google.com/recaptcha/api.js'></script><input type='password'></body></html>"
        for status, page in ((200, long_page), (200, b'{"results": []}'), (200, b"<title>0 results</title><p>No records found for Dinkel.</p>"), (200, b""), (None, b""),
                             (404, b"<title>Not found</title>"), (404, CHALLENGE), (301, b""),
                             (200, RESULTS + b"<p>ACCESS DENIED TO THE PRESS, says the Journal of 1860. Too many requests for pardon.</p>")):
            with self.subTest(status=status, page=page[-60:]):
                self.assertEqual(refusals.name(status, page), "")

    def test_only_the_first_part_of_a_page_is_read(self):
        self.assertEqual(refusals.name(200, b" " * refusals.LOOK + CHALLENGE), "")

    def test_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.html"
            page.write_bytes(CHALLENGE)
            for argv, code, word in ((["--status", "403", "--body-file", str(page)], 1, "captcha: this answer looks like a check for humans"),
                                     (["--status", "200"], 0, "No mark of a refusal"), ([], 2, ""), (["--body-file", str(page) + ".missing"], 2, "")):
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    self.assertEqual(refusals.main(argv), code, argv)
                self.assertIn(word, out.getvalue())
                self.assertTrue(code != 2 or err.getvalue(), "a refusal of the tool says what to do")


class LogTests(unittest.TestCase):
    """A refused search has its own result, and it is never `none`."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = os.environ.get("GENEALOGY_COORD_DIR")
        os.environ["GENEALOGY_COORD_DIR"] = self.tmp.name
        self.addCleanup(lambda: os.environ.pop("GENEALOGY_COORD_DIR", None) if old is None else os.environ.__setitem__("GENEALOGY_COORD_DIR", old))
        self.search = ["log", "search", "Illinois State Archives", "Springfield, IL", "Dinkel 1860"]

    def run_cmd(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = coord.main(list(argv))
            except SystemExit as stop:  # argparse refuses a wrong choice
                code = int(stop.code or 0)
        return code, out.getvalue(), err.getvalue()

    def logged(self) -> list[dict]:
        path = Path(self.tmp.name) / "research-log" / "searches.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []

    def test_a_refused_search_needs_a_kind_and_no_control(self):
        code, _, err = self.run_cmd(*self.search, "--result", "refused")
        self.assertEqual(code, 2)
        self.assertIn("--kind captcha | login | too-many | blocked | error | paywall", err)
        self.assertEqual(self.run_cmd(*self.search, "--result", "refused", "--kind", "a-guess")[0], 2)
        code, out, _ = self.run_cmd(*self.search, "--result", "refused", "--kind", "captcha", "--note", "a page with a box to tick")
        self.assertEqual(code, 0)
        self.assertIn("no \"not found\"", out)
        self.assertIn("python3 tools/desk.py ask", out, "the message says what to do next")
        self.assertEqual([(r["result"], r["kind"], r["control"]) for r in self.logged()], [("refused", "captcha", "")])

    def test_the_status_or_the_page_can_name_the_kind(self):
        page = Path(self.tmp.name) / "page.html"
        page.write_bytes(CHALLENGE)
        self.assertEqual(self.run_cmd(*self.search, "--result", "refused", "--status", "429")[0], 0)
        self.assertEqual(self.run_cmd(*self.search, "--result", "refused", "--body-file", str(page))[0], 0)
        self.assertEqual(self.run_cmd(*self.search, "--result", "refused", "--kind", "login", "--status", "403")[0], 0, "the agent saw more than the status says")
        self.assertEqual([r["kind"] for r in self.logged()], ["too-many", "captcha", "login"])

    def test_a_refusal_is_never_logged_as_none(self):
        """The rule that this file is for. Each line here tries to break it."""
        page = Path(self.tmp.name) / "page.html"
        page.write_bytes(CHALLENGE)
        old_control = ["--control", "Abraham Lincoln found last week"]
        for more in (["--status", "403"], ["--status", "429"], ["--status", "503"], ["--status", "401"], ["--body-file", str(page)], ["--status", "200", "--body-file", str(page)]):
            for result in ("none", "not searchable"):
                code, _, err = self.run_cmd(*self.search, "--result", result, *old_control, *more)
                self.assertEqual(code, 2, more)
                self.assertIn("--result refused --kind", err)
                self.assertIn("turn refused", err)
        code, _, err = self.run_cmd(*self.search, "--result", "none", *old_control, "--kind", "captcha")
        self.assertEqual(code, 2)
        self.assertIn("--kind goes with --result refused", err)
        self.assertEqual(self.run_cmd(*self.search, "--result", "none", *old_control, "--body-file", str(page) + ".missing")[0], 2)
        self.assertEqual(self.logged(), [], "nothing of this reached the log")

    def test_a_search_that_worked_is_logged_as_before(self):
        page = Path(self.tmp.name) / "page.html"
        page.write_bytes(RESULTS)
        self.assertEqual(self.run_cmd(*self.search, "--result", "none", "--control", "Lincoln found, dwelling 336", "--status", "200", "--body-file", str(page))[0], 0)
        self.assertEqual(self.run_cmd(*self.search, "--result", "found", "--status", "200")[0], 0)
        self.assertEqual(self.run_cmd(*self.search, "--result", "none")[0], 2, "`none` still needs a control")
        self.assertEqual([r["result"] for r in self.logged()], ["none", "found"])

    def test_the_lists_show_a_refusal_as_a_refusal(self):
        self.run_cmd(*self.search, "--result", "refused", "--kind", "login")
        self.run_cmd("log", "search", "Illinois State Archives", "Springfield, IL", "Lincoln 1860", "--result", "none", "--control", "Todd found")
        for argv in (("log", "seen", "Dinkel"), ("log", "recent")):
            out = self.run_cmd(*argv)[1]
            self.assertIn("Dinkel 1860 -> REFUSED (login: a login page; no answer", out)
            self.assertNotIn("Dinkel 1860 -> none", out)
        self.assertIn("Lincoln 1860 -> none", self.run_cmd("log", "recent")[1])

    def test_a_refused_search_is_no_basis_for_a_dead_end(self):
        dead_end = ["dead-end", "Dinkel", "Phillip Dinkel b. 1846 Illinois", "--control", "Abraham Lincoln found, dwelling 336", "--summary", "Not in the index."]
        self.run_cmd(*self.search, "--result", "refused", "--kind", "captcha")
        code, _, err = self.run_cmd(*dead_end, "--archive", "illinois state  archives")
        self.assertEqual(code, 2)
        self.assertIn("was refused (captcha", err)
        self.assertIn("python3 tools/desk.py ask", err)
        self.assertFalse((Path(self.tmp.name) / "dead-ends.json").exists())
        self.assertEqual(self.run_cmd(*dead_end, "--archive", "Another Archive")[0], 0, "another name: the check does not guess")
        self.assertEqual(self.run_cmd("dead-end", "Todd", "Mary Todd b. 1818", "--archive", "Illinois State Archives", "--control", "x", "--summary", "y")[0], 0, "another surname")
        self.run_cmd(*self.search, "--result", "none", "--control", "Abraham Lincoln found, dwelling 336")
        self.assertEqual(self.run_cmd(*dead_end, "--archive", "Illinois State Archives")[0], 0, "the search worked in the end")

    def test_the_breaker_says_the_kind(self):
        code, out, _ = self.run_cmd("turn", "refused", "archive.example.org", "--kind", "captcha")
        self.assertEqual((code, out.strip()), (0, "archive.example.org: CLOSED (1x: captcha: a check for humans)"))
        self.run_cmd("turn", "refused", "archive.example.org", "--kind", "too-many", "--why", "HTTP 429 after three pages")
        self.assertIn("LOCKED (2x: too-many: HTTP 429 after three pages)", self.run_cmd("turn", "status", "archive.example.org")[1])
        self.assertIn("too-many: HTTP 429 after three pages", self.run_cmd("turn", "list")[1])
        state = json.loads((Path(self.tmp.name) / "research-log" / "turns" / "archive.example.org.json").read_text(encoding="utf-8"))
        self.assertEqual(state["kind"], "too-many")
        self.assertEqual(self.run_cmd("turn", "refused", "archive.example.org", "--kind", "tired")[0], 2)
        self.assertIn("CLOSED (1x: HTTP 403)", self.run_cmd("turn", "refused", "other.example.org", "--why", "HTTP 403")[1], "the old form still works")


if __name__ == "__main__":
    unittest.main()
