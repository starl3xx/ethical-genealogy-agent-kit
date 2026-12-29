"""The setup page: places and skills, the keys in .env, the rules, and its part of the desk's server. No network."""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archive_apis  # noqa: E402
import desk  # noqa: E402
import desk_demo  # noqa: E402
import loc_bridge  # noqa: E402
import setup  # noqa: E402

GOOD = "0123456789abcdef" * 2


class FactTests(unittest.TestCase):
    def test_every_place_leads_to_skills_that_have_a_title(self):
        used = {s for _, _, skills in setup.AREAS.values() for s in skills} | set(setup.ALWAYS)
        self.assertEqual(used, set(setup.SKILLS))
        self.assertLessEqual({a for k in setup.KEYS.values() for a in k["areas"]} | {a for d in setup.DOORS for a in d[2]}, set(setup.AREAS))
        for name in used:
            source = setup.bootstrap.UPSTREAM_SOURCES[setup.NOT_CUTH.get(name, "cuth")]
            self.assertEqual(source.get("skill_name", name), name)
            self.assertRegex(setup.skill_link(name), r"^https://github\.com/[\w./-]+/tree/[0-9a-f]{40}")

    def test_the_keys_are_the_ones_that_the_tools_read(self):
        theirs = {s["env"] for s in archive_apis.KEY_SPECS} | {"HF_TOKEN"}
        self.assertEqual({k["env"] for k in setup.KEYS.values()}, theirs)
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for key, spec in setup.KEYS.items():
            with self.subTest(key=key):
                self.assertIn(spec["env"], example)
                self.assertIn(key, setup.PROBES)
                self.assertTrue(setup.PROBES[key][0].startswith("https://"))
                blanks = re.findall(r"\{(\w+)\}", json.dumps([spec.get("body", ""), spec.get("fields", [])]))
                self.assertLessEqual(set(blanks), {"first", "last", "name", "email", "use"})
                self.assertEqual("to" in spec, spec["how"] == "mail")

    def test_every_key_has_real_links(self):
        for key, spec in setup.KEYS.items():
            with self.subTest(key=key):
                self.assertTrue(spec["home"].startswith("https://"))
                self.assertTrue(spec["url"].startswith("https://") if "url" in spec else "@" in spec["to"])
                self.assertTrue(spec.get("other", ["", "https://"])[1].startswith("https://"))
        self.assertIn("other", setup.KEYS["loc"], "the form of the Library, beside the email")
        self.assertIn("other", setup.KEYS["europeana"], "the account, beside the key page")

    def test_places_by_name(self):
        self.assertEqual([setup.area_of(w) for w in ("NL", "netherlands", "Old newspapers")], ["nl", "nl", "news"])
        for word in ("Atlantis", "an"):
            with self.assertRaises(setup.SetupError):
                setup.area_of(word)
        with self.assertRaisesRegex(setup.SetupError, "more than one"):
            setup.area_of("america")

    def test_the_matricula_commands_get_a_warning(self):
        for name in ("german-austrian-swiss-dach-genealogy", "polish-ukrainian-czech-central-european-genealogy", "hungarian-romanian-moldovan-and-carpathian-genealogy"):
            self.assertIn("Matricula", setup.facts()["skills"][name]["note"])


class FamilyCase(unittest.TestCase):
    """A family folder with Git, and none of this computer's own keys."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="setup-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.family = self.home / "family"
        self.git("init", "-q", str(self.family), cwd=self.home)
        clean = {k: v for k, v in os.environ.items() if k not in {"GENEALOGY_COORD_DIR", "DESK_DEMO", "ARCHIVE_ENV_FILE", "LOC_ENV_FILE", "DATA_GOV_API_KEY"} | {k["env"] for k in setup.KEYS.values()}}
        patch = mock.patch.dict(os.environ, {**clean, "HOME": str(self.home)}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.family)
        self.env = self.family / ".env"
        setup.LAST_TRY.clear()

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd or self.family, check=True, capture_output=True, text=True).stdout

    def run_setup(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup.main(list(args))
        return code, out.getvalue(), err.getvalue()


class GuardSwitchTests(FamilyCase):
    def hooks(self, name: str = "settings.local.json") -> dict:
        return json.loads((self.family / ".claude" / name).read_text(encoding="utf-8"))

    def test_on_and_off_leave_the_other_settings_alone(self):
        (self.family / ".claude").mkdir()
        mine = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine.sh"}]}], "Stop": []}}
        (self.family / ".claude" / "settings.local.json").write_text(json.dumps(mine), encoding="utf-8")
        self.assertEqual(setup.guard_state(), "off")
        for _ in range(2):  # twice is once
            self.assertIn("The guard is on.", self.run_setup("guard", "on")[1])
        now = self.hooks()
        self.assertEqual([len(now["hooks"]["PreToolUse"]), now["model"]], [2, "x"])
        self.assertEqual(setup.view()["guard"], "on")
        self.assertIn("Guard for Claude Code: on.", self.run_setup("status")[1])
        self.assertNotIn("settings.local.json", self.git("status", "--porcelain", "-uall"), "the way to the kit on this computer stays out of Git")
        self.run_setup("guard", "off")
        self.assertEqual(self.hooks()["hooks"], {"PreToolUse": mine["hooks"]["PreToolUse"]})
        self.assertEqual(setup.guard_state(), "off")

    def test_the_command_says_yes_when_the_kit_is_gone(self):
        self.run_setup("guard", "on")
        command = self.hooks()["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        call = json.dumps({"cwd": str(self.family), "tool_name": "WebFetch", "tool_input": {"url": "https://www.familysearch.org/"}})
        run = lambda text: subprocess.run(["sh", "-c", text], input=call, capture_output=True, text=True, check=False)  # noqa: E731
        done = run(command)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        gone = run(command.replace("guard.py", "gone.py"))
        self.assertEqual((gone.returncode, gone.stdout), (0, ""))

    def test_a_kit_inside_the_folder_goes_into_the_shared_settings(self):
        shutil.copytree(ROOT / "tools", self.family / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        done = subprocess.run([sys.executable, "tools/setup.py", "guard", "on"], capture_output=True, text=True, check=False)
        self.assertIn("is on", done.stdout, done.stderr)
        self.assertIn('"$CLAUDE_PROJECT_DIR/tools/guard.py"', self.hooks("settings.json")["hooks"]["PreToolUse"][0]["hooks"][0]["command"].replace("f=", ""))
        self.assertFalse((self.family / ".claude" / "settings.local.json").exists())

    def test_a_broken_settings_file_is_not_touched(self):
        (self.family / ".claude").mkdir()
        path = self.family / ".claude" / "settings.json"
        path.write_text("{oops", encoding="utf-8")
        self.assertIn("Cannot read .claude/settings.json", self.run_setup("guard", "on")[2])
        self.assertEqual(path.read_text(encoding="utf-8"), "{oops")
        self.assertEqual(setup.guard_state(), "off")


class KeyTests(FamilyCase):
    def test_a_key_is_saved_for_every_tool_and_hidden_from_git(self):
        self.assertEqual(setup.save_key("dpla", f'  export DPLA_API_KEY="{GOOD}" \n'), "")
        self.assertEqual(stat.S_IMODE(self.env.stat().st_mode), 0o600)
        self.assertEqual(archive_apis.load_config()["DPLA_API_KEY"], GOOD)
        self.assertEqual(loc_bridge.loc_cli.load_config()["DPLA_API_KEY"], GOOD)
        self.assertNotIn(".env", self.git("status", "--porcelain"))
        self.assertIn(".env", (self.family / ".git" / "info" / "exclude").read_text(encoding="utf-8"))
        self.assertEqual([p.name for p in self.family.iterdir() if p.name.startswith(".env")], [".env"])
        setup.save_key("loc", "ann@example.com a1b2")
        self.assertEqual(archive_apis.load_config()["LOC_USER_AGENT"], "ann@example.com a1b2")

    def test_the_rest_of_the_file_stays(self):
        self.env.write_text("# mine\nOTHER='x y'\nNARA_API_KEY=old\n# NYPL_API_TOKEN=\nDATA_GOV_API_KEY=older", encoding="utf-8")
        setup.save_key("nara", "new-key")
        setup.save_key("govinfo", "k" * 40)  # the second name of this key is there already
        self.assertEqual(self.env.read_text(encoding="utf-8"),
                         f"# mine\nOTHER='x y'\nNARA_API_KEY=\"new-key\"\n# NYPL_API_TOKEN=\nDATA_GOV_API_KEY=\"{'k' * 40}\"\n")

    def test_worktrees_share_one_file(self):
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        self.git("worktree", "add", "-q", str(self.home / "side"), "-b", "side")
        os.chdir(self.home / "side")
        setup.save_key("dpla", GOOD)
        self.assertTrue(self.env.is_file())
        self.assertFalse((self.home / "side" / ".env").exists())
        (self.home / "side" / ".env").write_text("DPLA_API_KEY=near\n", encoding="utf-8")
        setup.save_key("dpla", "f" * 32)  # the nearer file wins when a tool reads it, so the new key goes there
        self.assertEqual(setup.value_of("dpla"), "f" * 32)

    def test_a_file_that_git_has_gets_no_key(self):
        self.env.write_text("A=1\n", encoding="utf-8")
        self.git("add", "-f", ".env")
        with self.assertRaisesRegex(setup.SetupError, "could become public"):
            setup.save_key("dpla", GOOD)
        self.assertEqual(self.env.read_text(encoding="utf-8"), "A=1\n")

    def test_what_is_not_a_key(self):
        for text in ("", "   ", "two words", "a\nb", "x" * 401, "https://example.com/key", "a'b\"c", "DPLA_API_KEY="):
            with self.subTest(text=text), self.assertRaises(setup.SetupError):
                setup.save_key("dpla", text)
        with self.assertRaises(setup.SetupError):
            setup.save_key("familysearch", GOOD)
        self.assertFalse(self.env.exists())
        doubt = setup.save_key("dpla", "short")
        self.assertIn("5 characters", doubt)
        self.assertNotIn("short", doubt)
        with mock.patch.dict(os.environ, {"DPLA_API_KEY": "from-the-shell"}):
            self.assertIn("another DPLA_API_KEY", setup.save_key("dpla", GOOD))

    def try_key(self, key: str, result: object = None, body: bytes = b"{}", **headers: str) -> tuple[bool | None, str]:
        setup.LAST_TRY.clear()
        answer = io.BytesIO(body)
        answer.headers = {k.replace("_", "-"): v for k, v in headers.items()}  # type: ignore[attr-defined]
        self.asked = mock.Mock(side_effect=result if isinstance(result, Exception) else None, return_value=answer)
        with mock.patch.object(setup, "OPEN", self.asked), mock.patch.object(setup, "site_turn") as self.turned:
            return setup.check(key)

    def refusal(self, code: int) -> urllib.error.HTTPError:
        return urllib.error.HTTPError("https://example.com/?wskey=" + GOOD, code, GOOD, {}, io.BytesIO(b""))  # type: ignore[arg-type]

    def test_one_question_to_the_archive(self):
        setup.save_key("europeana", GOOD)
        for result, works, state in ((None, True, "works"), (self.refusal(401), False, "refused"), (self.refusal(429), None, "saved"), (self.refusal(500), None, "saved"),
                                     (urllib.error.URLError(GOOD), None, "saved"), (None, True, "works")):
            got, words = self.try_key("europeana", result)
            self.assertEqual((got, setup.view()["keys"]["europeana"]["state"]), (works, state))
            self.assertNotIn(GOOD, words)
            self.assertEqual(self.asked.call_count, 1)
        self.assertIn(GOOD, self.asked.call_args[0][0].full_url)
        with self.assertRaisesRegex(setup.SetupError, "Wait"):
            setup.check("europeana")
        setup.save_key("europeana", "b" * 9)
        self.assertEqual(setup.view()["keys"]["europeana"]["state"], "saved", "a new key has no result yet")
        with self.assertRaisesRegex(setup.SetupError, "no key"):
            setup.check("nypl")

    def test_a_key_does_not_follow_a_redirect(self):
        self.assertIsNone(setup._Stay().redirect_request(None, None, 302, "", {}, "https://elsewhere.example"))

    def test_the_library_of_congress_opens_when_it_accepts_the_line(self):
        setup.save_key("loc", "ann@example.com a1b2")
        self.assertTrue(self.try_key("loc", None)[0])
        self.assertEqual(self.asked.call_args[0][0].get_header("User-agent"), "ann@example.com a1b2")
        self.assertEqual([c[0] for c in self.turned.call_args_list], [("clear", "www.loc.gov"), ("clear", "loc.gov")])

    def test_a_web_page_is_no_proof_that_a_key_works(self):
        setup.save_key("nara", "wrong")
        self.assertIs(self.try_key("nara", body=b"<!doctype html>", x_cache="Error from cloudfront")[0], False)
        self.assertEqual(setup.view()["keys"]["nara"]["state"], "refused")
        setup.save_key("nara", "other")
        self.assertIsNone(self.try_key("nara", body=b"<!doctype html>")[0])
        self.assertEqual(setup.view()["keys"]["nara"]["state"], "saved")

    def test_a_refusal_closes_the_site_for_everybody(self):
        setup.save_key("dpla", GOOD)
        turn = setup.site_turn
        self.try_key("dpla", self.refusal(403))
        self.assertEqual(self.turned.call_args[0][:2], ("refused", "api.dp.la"))
        turn("refused", "api.dp.la", "--why", "HTTP 403")
        with self.assertRaisesRegex(setup.SetupError, "leave it alone for an hour"):
            self.try_key("dpla")
        self.asked.assert_not_called()
        setup.save_key("dpla", "f" * 32)  # a new key gets one try
        self.assertTrue(self.try_key("dpla")[0])
        self.assertEqual(self.turned.call_args[0], ("clear", "api.dp.la"))

    def test_a_result_belongs_to_one_key(self):
        setup.save_key("dpla", GOOD)
        self.try_key("dpla")
        self.assertEqual(setup.view()["keys"]["dpla"]["state"], "works")
        self.env.write_text("DPLA_API_KEY=changed-by-hand\n", encoding="utf-8")
        self.assertEqual(setup.view()["keys"]["dpla"]["state"], "saved")

    def test_only_a_person_types_a_key(self):
        with mock.patch.object(sys, "stdin", io.StringIO(GOOD)):
            code, out, err = self.run_setup("key", "dpla")
        self.assertEqual(code, 2)
        self.assertIn("Only a person", err)
        self.assertFalse(self.env.exists())


class SetupTests(FamilyCase):
    def test_the_commands_fit_the_folder(self):
        def kit_in(folder: Path, base: Path | None = None) -> str:
            with mock.patch.object(setup, "KIT", folder):
                return setup.tools(base)

        beside = self.home / "ethical-genealogy-agent-kit"
        (self.family / "notes").mkdir()
        self.assertEqual(kit_in(self.family), "python3 tools/")
        self.assertEqual(kit_in(self.family, self.family / "notes"), "python3 ../tools/")
        self.assertEqual(kit_in(beside), "python3 ../ethical-genealogy-agent-kit/tools/")
        self.assertEqual(kit_in(beside, self.family / "notes"), "python3 ~/ethical-genealogy-agent-kit/tools/")
        self.assertEqual(kit_in(self.home / "my kit's copy") + "setup.py", "python3 " + shlex.quote(f"{self.home}/my kit's copy/tools/") + "setup.py")
        with mock.patch.object(Path, "home", return_value=self.home / "me"):
            self.assertEqual(kit_in(self.home / "me" / ".claude" / "plugins" / "kit"), "python3 ~/.claude/plugins/kit/tools/")
        with mock.patch.object(setup.os.path, "relpath", side_effect=ValueError("another drive")):
            self.assertEqual(kit_in(beside), "python3 ~/ethical-genealogy-agent-kit/tools/")
        with mock.patch.object(setup, "KIT", beside):
            self.assertIn("python3 ../ethical-genealogy-agent-kit/tools/setup.py areas", setup.view()["agents"])
            self.assertIn("../ethical-genealogy-agent-kit/tools/setup.py areas", self.run_setup("choose", "Atlantis")[2])

    def test_a_command_with_a_space_in_the_way_works(self):
        kit = self.home / "my kit"
        (kit / "tools").mkdir(parents=True)
        (kit / "tools" / "x.py").write_text("print('here')", encoding="utf-8")
        with mock.patch.object(setup, "KIT", kit):
            self.assertEqual(subprocess.run(setup.tools() + "x.py", shell=True, capture_output=True, text=True, check=True).stdout, "here\n")

    def test_the_rules_name_the_tools_once(self):
        with mock.patch.object(setup, "KIT", ROOT):
            setup.write_rules()
        self.assertEqual((self.family / "AGENTS.md").read_text(encoding="utf-8").count("has no `tools/`"), 1)

    def test_a_skill_from_an_older_kit_is_not_in_place(self):
        setup.choose(["nl"])
        skills = self.family / ".agents" / "skills"
        for name in setup.wanted(["nl"]):
            (skills / name).mkdir(parents=True)
            (skills / name / "SKILL.md").touch()
        self.assertTrue(all(there for _, there in setup.view()["skills"]))
        pinned = setup.bootstrap.UPSTREAM_SOURCES["paper-trail"]["commit"]
        now = setup.bootstrap.rules_mark("paper-trail")
        for commit, by_kit, rules, there in (("0" * 40, True, now, False), (pinned, True, now, True), (pinned, True, "older", False), ("f" * 40, False, now, True)):  # the last one: --latest
            (skills / ".upstream-manifest.json").write_text(json.dumps({"skills": {"paper-trail": {"commit": commit, "pinned": by_kit, "rules": rules}}}), encoding="utf-8")
            self.assertEqual(dict(setup.view()["skills"])["paper-trail"], there)

    def test_choose_and_status(self):
        self.assertIn("not chosen yet", self.run_setup("status")[1])
        code, out, _ = self.run_setup("choose", "Netherlands,us", "news")
        self.assertEqual(code, 0)
        self.assertIn("Places and subjects: United States, Netherlands and Belgium, Old newspapers", out)
        self.assertIn("0 of 9 in place", out)
        self.assertNotIn("New York Public Library", out)
        for name in ("paper-trail", "dutch-flemish-benelux-genealogy"):
            (self.family / ".agents" / "skills" / name).mkdir(parents=True)
            (self.family / ".agents" / "skills" / name / "SKILL.md").touch()
        self.assertIn("2 of 9 in place", self.run_setup("status")[1])
        self.assertEqual(self.run_setup("choose", "Atlantis")[0], 2)
        self.assertEqual(setup.view()["areas"], ["us", "nl", "news"])
        setup.asked("nara", True)
        self.assertRegex(self.run_setup("status")[1], r"National Archives \(NARA_API_KEY\): asked for on \d{4}-\d\d-\d\d, no key yet")
        self.assertEqual(self.run_setup("areas")[0], 0)

    def test_nobody_sees_a_key_or_an_address(self):
        setup.save_key("dpla", GOOD)
        setup.save_key("loc", "ann@example.com a1b2")
        seen = json.dumps(setup.view()) + self.run_setup("status")[1] + self.run_setup("status", "--json")[1] + "".join(p.read_text(encoding="utf-8") for p in setup.coord_dir().glob("setup*"))
        for secret in (GOOD, "ann@", "a1b2", str(self.home)):
            self.assertNotIn(secret, seen)

    def test_a_damaged_file_says_so(self):
        (setup.coord_dir() / "setup.json").write_text("[1", encoding="utf-8")
        self.assertIn("damaged", self.run_setup("status")[2])
        (setup.coord_dir() / "setup.json").write_text('{"areas": ["us", "gone"], "asked": 3}', encoding="utf-8")
        self.assertEqual(setup.view()["areas"], ["us"])

    def test_the_installer_gets_pinned_skills_only(self):
        kit = self.home / "kit"
        (kit / "tools").mkdir(parents=True)
        (kit / "skills").mkdir()
        (kit / "tools" / "bootstrap_skills.py").write_text("import sys\nprint(' '.join(sys.argv[1:]))\nprint('  [UPDATE] cuth/thai-lineage-genealogy (2 file(s))')\n"
                                                            "if 'cuth' in sys.argv: print('REFUSED cuth/x: no', file=sys.stderr); sys.exit(1)\n", encoding="utf-8")
        lines: list[str] = []
        with mock.patch.object(setup, "KIT", kit):
            problems = setup.install(["paper-trail", "archive-checklists", "thai-lineage-genealogy"], lines.append)
            self.assertEqual(problems, ["REFUSED cuth/x: no"])
            here = str(self.family)
            self.assertEqual([x for x in lines if x.startswith(("install", "sync"))],
                             [f"install-local --target {here}", f"sync --source cuth --skill thai-lineage-genealogy --target {here}",
                              f"sync --source paper-trail --target {here}", f"sync --source autoresearch-genealogy --target {here}"])
            setup.choose(["th"])
            setup.JOB.update(running=True, done=0, of=6, now="", problems=[])
            setup.install_job(["thai-lineage-genealogy"])
            self.assertEqual((setup.JOB["running"], setup.JOB["now"], setup.JOB["problems"]), (False, "Thailand", ["REFUSED cuth/x: no"]))
            setup.JOB.update(done=0, of=0, now="", problems=[])
        self.assertNotIn("--latest", " ".join(lines))

    def test_the_rules_never_replace_a_file(self):
        self.assertEqual(self.run_setup("rules")[1], "Wrote AGENTS.md and CLAUDE.md.\n")
        text = (self.family / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("tools/desk.py inbox", text)
        self.assertNotIn("(Template)", text)
        self.assertEqual(setup.rules_state(), "kit")
        self.assertEqual(self.run_setup("rules")[0], 2)
        (self.family / "AGENTS.md").write_text("mine", encoding="utf-8")
        self.assertEqual(setup.rules_state(), "own")
        (self.family / "AGENTS.md").unlink()
        (self.family / "CLAUDE.md").write_text("My rules", encoding="utf-8")
        self.assertIn("Run this command again", self.run_setup("rules")[1])
        self.assertIn("Claude does not read them", self.run_setup("status")[1])
        self.assertEqual(self.run_setup("rules")[0], 0)
        self.assertEqual((self.family / "CLAUDE.md").read_text(encoding="utf-8"), "\n".join(["My rules", "", "@AGENTS.md", ""]))
        self.assertEqual(setup.rules_state(), "kit")
        (self.family / "AGENTS.md").unlink()
        with mock.patch.object(setup, "KIT", self.home):  # only the tools were copied
            self.assertIn("Get AGENTS.template.md from https://github.com/", self.run_setup("rules")[2])
        (self.family / "AGENTS.md").write_text("mine", encoding="utf-8")
        self.assertEqual(self.run_setup("rules")[0], 2)
        self.assertEqual((self.family / "AGENTS.md").read_text(encoding="utf-8"), "mine")


class PageTests(FamilyCase):
    def setUp(self):
        super().setUp()
        self.server = desk.start()
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method: str, path: str, body: object = None, **headers: str) -> tuple[int, str, dict[str, str]]:
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        link.request(method, path, json.dumps(body) if body is not None else None, {"Cookie": f"desk_{self.port}={desk.desk_key()}", "X-Desk": "1", **headers})
        got = link.getresponse()
        out = got.status, got.read().decode(), dict(got.getheaders())
        link.close()
        return out

    def test_a_key_goes_in_and_never_comes_out(self):
        self.assertEqual(self.call("POST", "/setup/key", {"id": "dpla", "value": GOOD}, **{"X-Desk": "0"})[0], 403)
        self.assertEqual(self.call("GET", "/setup", Cookie="")[0], 401)
        self.assertFalse(self.env.exists())
        code, said, _ = self.call("POST", "/setup/key", {"id": "dpla", "value": GOOD})
        self.assertEqual((code, json.loads(said)["setup"]["keys"]["dpla"]["state"]), (200, "saved"))
        everything = said + self.call("GET", "/")[1] + self.call("GET", "/setup")[1] + self.call("GET", "/board")[1] + self.call("GET", "/copy")[1]
        self.assertNotIn(GOOD, everything)
        code, said, _ = self.call("POST", "/setup/key", {"id": "nara", "value": "two words"})
        self.assertEqual(code, 400)
        self.assertNotIn("two words", said)

    def test_the_other_buttons(self):
        self.assertEqual(json.loads(self.call("POST", "/setup/choose", {"areas": ["nl", "us"]})[1])["setup"]["areas"], ["us", "nl"])
        self.assertEqual(self.call("POST", "/setup/choose", {"areas": ["<b>"]})[0], 400)
        self.assertEqual(json.loads(self.call("POST", "/setup/asked", {"id": "nara", "yes": True})[1])["setup"]["keys"]["nara"]["state"], "asked")
        self.assertEqual(json.loads(self.call("POST", "/setup/rules", {})[1])["setup"]["rules"], "kit")
        self.assertEqual(self.call("POST", "/setup/other", {})[0], 400)
        with mock.patch.object(setup, "install", return_value=[]) as install:
            self.call("POST", "/setup/skills", {})
            for _ in range(100):
                if not setup.JOB["running"]:
                    break
                threading.Event().wait(0.02)
        self.assertIn("dutch-flemish-benelux-genealogy", install.call_args[0][0])

    def test_a_damaged_choice_does_not_close_the_desk(self):
        (setup.coord_dir() / "setup.json").write_text("[1", encoding="utf-8")
        self.assertEqual(self.call("GET", "/")[0], 200)
        self.assertIn("damaged", json.loads(self.call("GET", "/setup")[1])["setup"]["problem"])

    def test_the_page_opens_in_the_worktree_that_asks(self):
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        self.git("worktree", "add", "-q", str(self.home / "side"), "-b", "side")
        here = desk.running()
        os.chdir(self.home / "side")
        self.assertEqual(desk.running()["url"], here["url"])
        with mock.patch.object(desk, "stop") as stop, mock.patch.object(desk, "start", side_effect=desk.DeskError("a new one")):
            self.assertIn("a new one", self.run_setup("open", "--no-browser")[2])
            stop.assert_called_once()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(desk.main(["open", "--no-browser"]), 0, "the desk itself is the same for all worktrees")

    def test_the_page_may_send_a_form_to_one_archive_only(self):
        code, page, headers = self.call("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("form-action https://api.dp.la;", headers["Content-Security-Policy"])
        self.assertIn("function drawSetup", page)
        self.assertNotIn("__SETUP__", page)
        copy = self.call("GET", "/copy")[1]
        self.assertNotIn("function drawSetup", copy)
        self.assertIn("form-action &#x27;none&#x27;", copy)

    def test_the_demo_touches_nothing(self):
        with mock.patch.dict(os.environ, {"DESK_DEMO": "1", "GENEALOGY_COORD_DIR": str(self.home / "demo"), "NARA_API_KEY": "real"}):
            (self.home / "demo").mkdir()
            desk_demo.fill()
            now = setup.view()
            self.assertEqual((now["keys"]["dpla"]["state"], now["keys"]["nara"]["state"], now["demo"]), ("works", "asked", True))
            for button in (lambda: setup.save_key("dpla", GOOD), lambda: setup.check("dpla"), setup.write_rules, setup.start_install, lambda: setup.asked("nara", False)):
                with self.assertRaisesRegex(setup.SetupError, "demo"):
                    button()
        self.assertEqual(sorted(p.name for p in self.family.iterdir()), [".git"])


if __name__ == "__main__":
    unittest.main()
