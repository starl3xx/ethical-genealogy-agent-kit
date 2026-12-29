#!/usr/bin/env python3
"""Offline tests for tools/run.py: a limit, a reason for every stop, and a switch that only the person sets."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import run  # noqa: E402

REPORT = {"--found": "The household of Abraham Lincoln on page 3.", "--checked": "Pages 1 to 3 of ward 4, each read in full.",
          "--not-checked": "Pages 4 to 14 of ward 4.", "--limits": "None.", "--decide": "Nothing."}


class RunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "coord"
        self.time = 1_000_000.0
        for patch in (mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": str(self.folder)}), mock.patch.object(run, "now", side_effect=lambda: self.time)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_tool(self, *argv: str, person: bool = False) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(run, "person_here", return_value=True) if person else contextlib.nullcontext():
            code = run.main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def report(self, **change: str | None) -> tuple[int, str]:
        parts = {**REPORT, **{"--" + key.replace("_", "-"): value for key, value in change.items()}}
        return self.run_tool("report", *(word for key, value in parts.items() if value is not None for word in (key, value)))

    def minutes(self, number: float) -> None:
        self.time += number * 60

    def test_no_run_without_both_limits(self):
        code, said = self.run_tool("tick")
        self.assertEqual(code, 2)
        self.assertIn("nothing runs without a limit", said)
        for argv in (("--minutes", "60"), ("--requests", "10"), ("--minutes", "0", "--requests", "10"), ("--minutes", "721", "--requests", "10"), ("--minutes", "60", "--requests", "-1")):
            with self.subTest(argv):
                code, said = self.run_tool("start", *argv)
                self.assertEqual(code, 2)
                self.assertIn("A run needs both limits", said)
        self.assertEqual(self.run_tool("tick")[0], 2, "a start that was refused starts nothing")
        self.assertEqual(self.run_tool("start", "--minutes", "720", "--requests", "10")[0], 0)

    def test_the_limit_of_requests(self):
        self.run_tool("start", "--minutes", "60", "--requests", "3", "--label", "1860 census, Sangamon County")
        code, said = self.run_tool("tick", "--requests", "1")
        self.assertEqual((code, said), (0, "GO: 0 of 60 minutes, 1 of 3 requests.\n"))
        self.assertEqual(self.run_tool("tick")[0], 0, "a step without a request")
        for _ in range(3):  # and it says so every time
            code, said = self.run_tool("tick", "--requests", "2" if _ == 0 else "0")
            self.assertEqual(code, 2)
            self.assertIn("STOP: the limit of 3 requests is reached (0 of 60 minutes, 3 of 3 requests)", said)
        self.assertEqual(self.run_tool("tick", "--requests", "-5")[0], 2, "nobody counts backwards")

    def test_the_limit_of_time(self):
        self.run_tool("start", "--minutes", "60", "--requests", "10")
        self.minutes(59.5)
        self.assertEqual(self.run_tool("tick")[0], 0)
        self.minutes(0.5)
        code, said = self.run_tool("tick")
        self.assertEqual(code, 2)
        self.assertIn("STOP: the limit of 60 minutes is reached", said)
        self.assertIn("python3 tools/run.py stop --why", said, "a refusal says what to do next")

    def test_a_run_that_asks_no_archive(self):
        self.run_tool("start", "--minutes", "60", "--requests", "0")
        self.assertEqual(self.run_tool("tick")[0], 0)
        self.assertEqual(self.run_tool("tick", "--requests", "1")[0], 2)

    def test_the_switch(self):
        self.run_tool("start", "--minutes", "60", "--requests", "10")
        self.assertEqual(self.run_tool("switch", "wait", person=True)[0], 0)
        code, said = self.run_tool("tick")
        self.assertEqual(code, 2)
        self.assertTrue(said.startswith("WAIT: the person set the switch to wait."))
        self.run_tool("switch", "go", person=True)
        self.assertEqual(self.run_tool("tick")[0], 0)
        self.run_tool("switch", "stop", person=True)
        code, said = self.run_tool("tick", "--json")
        got = json.loads(said)
        self.assertEqual((code, got["go"], got["word"]), (2, False, "stop"))
        self.assertIn("the switch on stop", got["run"]["reached"])

    def test_a_switch_that_nobody_can_read_means_stop(self):
        self.run_tool("start", "--minutes", "60", "--requests", "10")
        for text, word in (("go\n", "go"), ("wait", "wait"), ("STOP", "stop"), ("perhaps", "stop"), ("", "stop"), ("go on", "go")):
            (self.folder / "run-switch").write_text(text, encoding="utf-8")
            self.assertEqual(run.switch(), word, repr(text))
        (self.folder / "run-switch").write_bytes(b"\xff\xfe\x00")
        self.assertEqual((run.switch(), self.run_tool("tick")[0]), ("stop", 2))
        (self.folder / "run-switch").unlink()
        self.assertEqual((run.switch(), self.run_tool("tick")[0]), ("go", 0), "no file: the person has said nothing")

    def test_only_a_person_sets_the_switch(self):
        code, said = self.run_tool("switch", "stop")
        self.assertEqual(code, 2, "a command of an agent has no terminal")
        self.assertIn("Only the person sets the switch", said)
        self.assertFalse((self.folder / "run-switch").exists())
        self.assertEqual(self.run_tool("switch")[0], 0, "everybody may read it")
        self.assertEqual(self.run_tool("switch", "stop", person=True), (0, "The switch says stop. Agents end the run and hand over. No run starts.\n"))
        # The person said stop. An agent cannot say go, and cannot start a run around it.
        self.assertEqual(self.run_tool("switch", "go")[0], 2)
        code, said = self.run_tool("start", "--minutes", "5", "--requests", "5")
        self.assertEqual((code, run.switch()), (2, "stop"))
        self.assertIn("Only the person sets it back", said)
        self.run_tool("switch", "wait", person=True)
        self.assertEqual(self.run_tool("start", "--minutes", "5", "--requests", "5")[0], 2, "wait is no go")
        with mock.patch.object(sys.stdin, "isatty", return_value=True, create=True), mock.patch.object(sys, "stdout", io.StringIO()):
            self.assertFalse(run.person_here(), "a terminal on one side only is no person")

    def test_every_stop_has_a_reason(self):
        self.run_tool("start", "--minutes", "60", "--requests", "10")
        for why in ((), ("--why", ""), ("--why", "   ")):
            code, said = self.run_tool("stop", *why)
            self.assertEqual(code, 2)
            self.assertIn("Every stop has a reason", said)
        self.assertEqual(self.run_tool("tick")[0], 0, "the run still goes")
        code, said = self.run_tool("stop", "--why", "The last page of ward 4 is read.")
        self.assertEqual(code, 0)
        self.assertIn("Reason: The last page of ward 4 is read.", said)
        self.assertEqual(self.run_tool("stop", "--why", "again")[0], 2)
        self.assertEqual(self.run_tool("tick")[0], 2, "after the end, no step")

    def test_the_hand_over_needs_all_five_parts(self):
        self.run_tool("start", "--minutes", "60", "--requests", "10", "--label", "ward 4")
        code, said = self.report()
        self.assertEqual(code, 2)
        self.assertIn("End the run first", said)
        self.run_tool("stop", "--why", "The last page is read.")
        for key, title in run.PARTS:
            for value in (None, "  "):
                with self.subTest(part=title, value=value):
                    code, said = self.report(**{key: value})
                    self.assertEqual(code, 2)
                    self.assertIn(f"Missing: {title}.", said)
        code, said = self.report()
        self.assertEqual(code, 0)
        self.assertIn("Hand-over of RUN001 (ward 4)", said)
        for title, text in (("Found", REPORT["--found"]), ("Not checked", REPORT["--not-checked"]), ("For the person to decide", "Nothing.")):
            self.assertIn(f"\n{title}\n  - {text}\n", said + "\n")
        code, said = self.report(found="Something else.")
        self.assertEqual(code, 2)
        self.assertIn("it stays as it is", said)
        self.assertIn(REPORT["--found"], self.run_tool("status")[1])

    def test_not_checked_may_not_be_empty(self):
        self.run_tool("start", "--minutes", "60", "--requests", "10")
        self.run_tool("stop", "--why", "The last page is read.")
        for text in ("none", "None.", "nothing", "N/A", "-", "all checked", "Everything was checked.", "Nothing was left", "no"):
            with self.subTest(text):
                code, said = self.report(not_checked=text)
                self.assertEqual(code, 2)
                self.assertIn("write what \"everything\" was", said)
        self.assertEqual(self.report(not_checked="Nothing: I read all 14 pages of ward 4, and each line of them.")[0], 0)

    def test_limits_reached_may_not_say_none(self):
        self.run_tool("start", "--minutes", "60", "--requests", "2")
        self.run_tool("tick", "--requests", "2")
        self.run_tool("stop", "--why", "The requests are used up.")
        code, said = self.report()
        self.assertEqual(code, 2)
        self.assertIn("This run reached the limit of 2 requests. Say so under \"Limits reached\"", said)
        self.assertEqual(self.report(limits="The 2 requests, after page 3.")[0], 0)
        # A run that went over its time, and that no tick saw.
        self.run_tool("start", "--minutes", "60", "--requests", "2")
        self.minutes(200)
        self.run_tool("stop", "--why", "I forgot the clock.")
        self.assertEqual(self.report()[0], 2)
        self.assertEqual(self.report(limits="The 60 minutes: the run took 200.")[0], 0)
        # And a run that reached no limit may say so.
        self.run_tool("start", "--minutes", "60", "--requests", "2")
        self.run_tool("stop", "--why", "The last page is read.")
        self.assertEqual(self.report()[0], 0)

    def test_the_next_run_waits_for_the_reason_and_the_hand_over(self):
        self.assertIn("RUN001 started", self.run_tool("start", "--minutes", "60", "--requests", "10")[1])
        code, said = self.run_tool("start", "--minutes", "60", "--requests", "10")
        self.assertEqual(code, 2)
        self.assertIn("RUN001 is still going", said)
        self.run_tool("stop", "--why", "The last page is read.")
        code, said = self.run_tool("start", "--minutes", "60", "--requests", "10")
        self.assertEqual(code, 2)
        self.assertIn("RUN001 has no hand-over yet", said)
        self.report()
        self.assertIn("RUN002 started", self.run_tool("start", "--minutes", "60", "--requests", "10")[1])
        self.assertEqual([r["id"] for r in json.loads((self.folder / "runs.json").read_text(encoding="utf-8"))], ["RUN001", "RUN002"])

    def test_status_and_json(self):
        self.assertEqual(self.run_tool("status"), (0, "No run yet. The switch says go.\n"))
        self.run_tool("start", "--minutes", "60", "--requests", "10", "--label", "ward 4")
        self.minutes(7)
        self.run_tool("tick", "--requests", "4")
        code, said = self.run_tool("status", "--json")
        got = json.loads(said)
        self.assertEqual((code, got["switch"], got["run"]["requests_used"], got["run"]["ticks"]), (0, "go", 4, 1))
        self.assertIn("RUN001 (ward 4) is going", self.run_tool("status")[1])
        self.assertIn("7 of 60 minutes, 4 of 10 requests", self.run_tool("status")[1])
        code, said = self.run_tool("stop", "--json")
        self.assertEqual((code, "refused" in json.loads(said)), (2, True))

    def test_a_broken_file_is_never_written_over(self):
        self.folder.mkdir(parents=True)
        (self.folder / "runs.json").write_text('[{"id": "RUN001", "label": "the computer stopped in the mid', encoding="utf-8")
        for argv in (("start", "--minutes", "5", "--requests", "5"), ("tick",), ("stop", "--why", "x")):
            code, said = self.run_tool(*argv)
            self.assertEqual(code, 2)
            self.assertIn("runs.json cannot be read", said)
        self.assertIn("the computer stopped in the mid", (self.folder / "runs.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
