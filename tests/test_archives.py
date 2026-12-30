#!/usr/bin/env python3
"""Offline tests for the register of archives (tools/archives.py) and the guard (tools/guard.py)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archives  # noqa: E402
import coord  # noqa: E402
import guard  # noqa: E402

RUN = [sys.executable, "-c", "raise SystemExit(7)"]


class SharedCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        patch = mock.patch.dict(os.environ, {"GENEALOGY_COORD_DIR": tmp.name})
        patch.start()
        self.addCleanup(patch.stop)

    def coord(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = coord.main(list(args))
        return code, out.getvalue(), err.getvalue()


class RegisterTests(unittest.TestCase):
    def test_every_entry_is_complete(self):
        rows = json.loads(archives.REGISTER.read_text(encoding="utf-8"))["archives"]
        hosts = [h for row in rows for h in row["hosts"]]
        self.assertEqual(len(hosts), len(set(hosts)), "a host has two entries")
        for row in rows:
            with self.subTest(host=row["hosts"][0]):
                self.assertIn(row["who"], archives.STRICT)
                self.assertRegex(row["read"], r"^20\d\d-\d\d-\d\d$")
                self.assertTrue(row["name"] and row["why"].endswith(".") and row["by"])
                self.assertEqual([archives.host_of(h) for h in row["hosts"]], row["hosts"])
                for key in ("terms", "site"):
                    self.assertRegex(row.get(key, "https://"), r"^https?://")
                if row.get("locked"):
                    self.assertEqual(row["who"], "person")
                    self.assertIn(row["hosts"][0].removeprefix("dam-"), row["terms"], "the terms are on the site itself")
        self.assertEqual(len(archives.people_only()), 14)

    def test_the_rules_for_agents_name_every_locked_archive(self):
        for name in ("rules/ethical-genealogy.mdc", "AGENTS.template.md", "skills/ethical-genealogy/SKILL.md", "README.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for entry in archives.people_only().values():
                self.assertIn(entry["name"].removeprefix("The "), text, f"{name} does not name it")

    def test_the_closest_entry_counts_and_the_stricter_one_wins(self):
        self.assertEqual(archives.who("tile.loc.gov")["who"], "program")
        self.assertEqual(archives.who("www.loc.gov")["through"], "loc_bridge.py")
        self.assertEqual([archives.who(h)["who"] for h in ("www.openarchieven.nl", "api.openarchieven.nl", "sub.www.digitalarkivet.no", "nobody.example")],
                         ["person", "program", "person", "unknown"])
        self.assertEqual(archives.who("ancestry.com", {"ancestry.com": {"who": "program"}})["who"], "person", "your entry cannot open it")
        self.assertEqual(archives.who("archive.org", {"archive.org": {"who": "person", "why": "x."}})["who"], "person", "your entry can close it")
        self.assertEqual(archives.who("archive.org", {"archive.org": {"who": "program", "closed": ["/private"]}})["closed"], ["/private"])
        self.assertEqual(archives.lock_name("www.digitalarkivet.no"), "digitalarkivet.no")

    def test_robots_txt(self):
        def says(text: str) -> tuple[str, str]:
            found = archives.read_robots(text)
            return found["who"], found["why"]

        self.assertEqual(says("User-agent: *\nDisallow:\n")[0], "program")
        self.assertIn("closes the site", says("user-agent: *\ndisallow: /")[1])
        self.assertEqual(says("User-agent: *\nDisallow: /\nAllow: /$\n")[0], "program", "only the front page is open")
        for name in ("ClaudeBot", "Claude-User", "GPTBot"):
            who, why = says(f"User-agent: *\nAllow: /\n\nUser-agent: Bingbot\nUser-agent: {name}\nDisallow: / # no\n")
            self.assertEqual(who, "person", name)
            self.assertIn(name.lower(), why)
        self.assertEqual(says("User-agent: GPTBot\nDisallow: /private\n")[0], "program", "one closed folder is not the site")
        found = archives.read_robots("User-agent: *\nCrawl-delay: 120\nDisallow: /search\nDisallow: /*.pdf$\nAllow: /search/help\n")
        self.assertEqual((found["gap"], found["closed"]), (120.0, ["/search", "/*.pdf$"]))
        closed = [archives.closed_path("https://x.example" + p, found) for p in ("/search?q=a", "/search/help", "/a/b.pdf", "/a/b.pdf?x", "/", "")]
        self.assertEqual(closed, [True, False, True, False, False, False])

    def test_a_look_needs_a_clear_answer(self):
        def seen(*answer) -> str:
            found = archives.look("x.example", lambda url: answer)
            return found["who"] if found else "nobody knows"

        self.assertEqual([seen(403, "", ""), seen(429, "", ""), seen(404, "", ""), seen(503, "", ""), seen(200, "text/plain", "User-agent: *\nDisallow: /")],
                         ["person", "person", "program", "nobody knows", "person"])
        self.assertEqual(seen(200, "text/html", "<title>Just a moment...</title>"), "person")
        self.assertEqual(seen(200, "text/html", "<html>Welcome</html>"), "program", "a front page in place of a missing file")
        with mock.patch.object(archives, "fetch", side_effect=urllib.error.URLError("down")) as get:
            self.assertIsNone(archives.look("x.example", get))


class CoordTests(SharedCase):
    def test_a_site_that_nobody_checked_waits_for_one_look(self):
        self.assertIn("NOT CHECKED", self.coord("turn", "status", "www.town.example")[1])
        code, _, err = self.coord("turn", "run", "www.town.example", "--gap", "0", "--", *RUN)
        self.assertEqual(code, 2)
        self.assertIn("who www.town.example --look", err)
        with mock.patch.object(archives, "fetch", return_value=(200, "text/plain", "User-agent: *\nDisallow: /search")) as get:
            code, out, _ = self.coord("who", "https://www.town.example/page", "--look")
        get.assert_called_once_with("https://www.town.example/robots.txt")
        self.assertEqual(code, 0)
        self.assertIn("only half of the rules", out)
        self.assertEqual(self.coord("turn", "run", "www.town.example", "--gap", "0", "--", *RUN)[0], 7)
        code, _, err = self.coord("turn", "run", "www.town.example", "--gap", "0", "--", *RUN, "https://www.town.example/search?q=todd")
        self.assertEqual(code, 2, "robots.txt closes this address")
        self.assertIn("/search?q=todd", err)
        self.assertEqual(self.coord("who", "www.town.example", "--says", "program", "--why", "Programs may read it.", "--terms", "https://www.town.example/terms")[0], 0)
        self.assertEqual(self.coord("turn", "run", "www.town.example", "--gap", "0", "--", *RUN, "https://www.town.example/search?q=todd")[0], 2, "the closed path stays closed")

    def test_the_terms_close_it_and_a_later_look_does_not_open_it(self):
        self.assertEqual(self.coord("who", "town.example", "--says", "person")[0], 2, "without the words and the page")
        self.assertEqual(self.coord("who", "town.example", "--says", "person", "--why", "No robots.", "--terms", "https://town.example/terms")[0], 2)
        with mock.patch.object(archives, "fetch") as get:
            code, out, _ = self.coord("who", "www.town.example", "--look")
        self.assertEqual((code, get.called), (2, False), "a closed site gets no request")
        self.assertIn("No robots.", out)
        self.assertIn("desk.py ask --site other", self.coord("turn", "run", "town.example", "--", *RUN)[2])

    def test_a_site_in_use_before_the_register_goes_on_with_a_note(self):
        turns = coord.coord_dir() / "research-log" / "turns"
        (turns / "town.example.json").write_text('{"site": "town.example", "refusals": 0, "last": 5}', encoding="utf-8")
        code, _, err = self.coord("turn", "run", "town.example", "--gap", "0", "--", *RUN)
        self.assertEqual(code, 7)
        self.assertIn("NOTE", err)

    def test_a_person_can_open_a_site_of_the_register(self):
        self.assertEqual(self.coord("turn", "status", "www.digitalarkivet.no")[0], 2)
        self.assertEqual(self.coord("turn", "run", "digitalarkivet.no", "--gap", "0", "--", *RUN)[0], 2)
        self.assertEqual(self.coord("turn", "clear", "digitalarkivet.no")[0], 2)
        self.assertEqual(self.coord("turn", "clear", "digitalarkivet.no", "--force")[0], 0)
        self.assertEqual(self.coord("turn", "run", "www.digitalarkivet.no", "--gap", "0", "--", *RUN)[0], 7)

    def test_the_library_of_congress_only_through_its_tool(self):
        code, _, err = self.coord("turn", "run", "www.loc.gov", "--gap", "0", "--", "curl", "https://www.loc.gov/")
        self.assertEqual(code, 2)
        self.assertIn("loc_bridge.py", err)

    def test_a_name_and_the_list(self):
        self.assertIn("ancestry.com", self.coord("who", "Ancestry")[1])
        self.assertEqual(self.coord("who", "Atlantis")[0], 3)
        self.assertGreater(len(self.coord("who")[1].splitlines()), 200)


class GuardTests(SharedCase):
    def stops(self, tool: str, **data) -> bool:
        return bool(guard.judge(tool, data, self.folder))

    def test_web_tools(self):
        self.assertTrue(self.stops("WebFetch", url="https://www.ancestry.co.uk/search"))
        self.assertFalse(self.stops("WebFetch", url="https://archive.org/details/x"))
        self.assertFalse(self.stops("WebFetch", url="https://docs.python.org/3/"), "a site that is no archive")
        self.assertTrue(self.stops("mcp__playwright__browser_navigate", url="https://data.matricula-online.eu/en/"))
        self.assertTrue(self.stops("mcp__my-FamilySearch-server__search_records", name="Todd"))
        self.assertTrue(self.stops("mcp__tools__fetch_many", urls=[{"to": "https://example.org"}, {"to": "https://www.findagrave.com/x"}]))
        self.assertFalse(self.stops("mcp__notes__append", text="See https://www.findagrave.com/memorial/1"))
        self.assertFalse(self.stops("Read", file_path="ancestry.com.md"))

    def test_shell_commands(self):
        for command in ("curl -s 'https://www.familysearch.org/a?b=1&c=2' | head", "cd x && LC_ALL=C wget www.ancestry.com/x", "sudo /usr/bin/curl https://www.archion.de/",
                        "python3 -c \"import urllib.request; urllib.request.urlopen('https://www.filae.com/')\"", "python3 grab.py https://www.freebmd.org.uk/cgi/search.pl",
                        "python3 - <<'E'\nimport requests\nrequests.get('https://www.geneanet.org/')\nE", "echo $(curl https://www.findagrave.com/)",
                        "python3 tools/coord.py turn run archive.org --gap 5 -- curl https://www.myheritage.com/",
                        "for u in https://www.archion.de/a https://www.archion.de/b; do curl -s \"$u\"; done", "U=https://www.geni.com/x; wget $U", "bash -c 'curl https://www.filae.com/'",
                        "bash <<E\ncurl https://www.filae.com/\nE", "if true; then timeout 5 curl https://www.filae.com/; fi", "cat a.txt | xargs -n1 curl https://www.filae.com/"):
            self.assertTrue(self.stops("Bash", command=command), command)
        for command in ("git commit -m 'curl is not for https://www.familysearch.org/'", "grep -rn familysearch.org notes | head", "curl https://archive.org/x", "ls",
                        "python3 tools/desk.py ask --site other --way 'x=https://www.familysearch.org/'", "python3 tools/coord.py who findagrave.com",
                        "cat > notes.md <<'E'\nSee https://www.ancestry.com/x\nE", "open https://www.findagrave.com/", "git commit -m \"Docs\n\nThe links to ancestry.com are for people; curl too\"",
                        "python3 tools/coord.py turn run www.loc.gov -- python3 tools/loc_bridge.py loc-api https://www.loc.gov/item/1/",
                        "gh pr create --body \"$(cat <<'E'\nNo curl of `https://www.ancestry.com/`\nE\n)\"", "python3 - <<'E'\nprint('https://www.ancestry.com/')\nE",
                        "git log --grep='curl' && echo done # https://www.ancestry.com/", "sed -i '' 's/curl https:..www.filae.com/x/' a.md", "'", "echo 'www.ancestry.com' >> a.txt && curl https://archive.org/"):
            self.assertFalse(self.stops("Bash", command=command), command)

    def test_a_refusal_and_the_choice_of_a_person_count(self):
        turns = self.folder / "research-log" / "turns"
        turns.mkdir(parents=True)
        (turns / "archive.org.json").write_text(json.dumps({"refusals": 1, "until": time.time() + 60, "why": "429"}), encoding="utf-8")
        self.assertTrue(self.stops("WebFetch", url="https://archive.org/x"))
        (turns / "freereg.org.uk.json").write_text(json.dumps({"opened_by_person": "2026-12-28"}), encoding="utf-8")
        self.assertFalse(self.stops("WebFetch", url="https://www.freereg.org.uk/"))
        (self.folder / "archives.json").write_text(json.dumps({"town.example": {"who": "person", "name": "Town", "why": "No."}}), encoding="utf-8")
        self.assertTrue(self.stops("WebFetch", url="https://www.town.example/"))

    def hook(self, call: dict, **env: str) -> subprocess.CompletedProcess:
        clean = {k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"}
        return subprocess.run([sys.executable, str(ROOT / "tools" / "guard.py")], input=json.dumps(call), env={**clean, **env}, capture_output=True, text=True, check=False)

    def test_it_works_only_where_the_kit_is_in_use(self):
        family, side = self.folder / "family", self.folder / "side"
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=family if family.is_dir() else self.folder, check=True, capture_output=True)  # noqa: E731
        git("init", "-q", str(family))
        git("commit", "-q", "--allow-empty", "-m", "x")
        git("worktree", "add", "-q", str(side), "-b", "side")
        (side / "deep").mkdir()
        for cwd in (family, side / "deep"):
            call = {"cwd": str(cwd), "tool_name": "WebFetch", "tool_input": {"url": "https://www.familysearch.org/"}}
            self.assertEqual(self.hook(call).stdout, "", "no kit here")
        shared = family / ".git" / "genealogy-coord"
        shared.mkdir()
        for cwd in (family, side / "deep"):
            said = json.loads(self.hook({**call, "cwd": str(cwd)}).stdout)["hookSpecificOutput"]
            self.assertEqual(said["permissionDecision"], "deny")
            self.assertIn("desk.py ask --site familysearch", said["permissionDecisionReason"])
        self.assertEqual(list(shared.iterdir()), [], "the guard writes nothing")
        (shared / "guard.json").write_text('{"on": false}', encoding="utf-8")
        self.assertEqual(self.hook(call).stdout, "")

    def test_a_problem_never_stops_the_work(self):
        done = subprocess.run([sys.executable, str(ROOT / "tools" / "guard.py")], input="no json", capture_output=True, text=True, check=False)
        self.assertEqual((done.returncode, done.stdout), (1, ""), "2 would be a no to every tool")

    def protect(self, *names: tuple[str, str]) -> None:
        """The private list of living people. Everybody here is invented."""
        (self.folder / "living-people.json").write_text(json.dumps({"names": [{"given": g, "surname": s} for g, s in names]}), encoding="utf-8")

    def test_a_search_for_a_living_person_is_stopped(self):
        search = {"query": "Ingrid Solheim Minneapolis"}
        self.assertFalse(self.stops("WebSearch", **search), "no list, so the guard does nothing")
        self.protect(("Ingrid", "Solheim"), ("Fiona Catriona", "MacRae"))
        self.assertTrue(self.stops("WebSearch", **search))
        why = guard.judge("WebSearch", search, self.folder)
        self.assertIn("I... S...", why)
        self.assertNotIn("Solheim", why, "the reason goes into the chat, so the name stays hidden")
        self.assertIn("python3 tools/desk.py ask", why, "it says what to do next")
        for query in ("Anders Solheim 1880 emigrant Norway", "Solheim family Bergen cooper", "Ingrid Weber 1915", "MacRae clan history", "Fiona Weber obituary 1950"):
            self.assertFalse(self.stops("WebSearch", query=query), query)
        for query in ("solheim, ingrid", '"MacRae, Catriona" Inverness', "INGRID M. SOLHEIM address"):
            self.assertTrue(self.stops("WebSearch", query=query), query)

    def test_a_request_with_the_name_of_a_living_person_is_stopped(self):
        self.protect(("Ingrid", "Solheim"))
        self.assertTrue(self.stops("WebFetch", url="https://archive.org/advancedsearch.php?q=Ingrid+Solheim", prompt="x"))
        self.assertTrue(self.stops("WebFetch", url="https://example.org/people/ingrid-solheim/"))
        self.assertFalse(self.stops("WebFetch", url="https://archive.org/details/x", prompt="Is Ingrid Solheim named on this page?"), "only the address goes to the site")
        self.assertTrue(self.stops("mcp__brave-search__brave_web_search", query="Ingrid Solheim"))
        self.assertTrue(self.stops("mcp__exa__search", query="Ingrid Solheim"))
        self.assertTrue(self.stops("mcp__firecrawl__firecrawl_search", query="Ingrid Solheim"))
        self.assertFalse(self.stops("mcp__hexagon__example_list", query="Ingrid Solheim"), "exa is a word of its own")
        self.assertTrue(self.stops("mcp__playwright__browser_navigate", url="https://example.org/?name=Solheim%2C%20Ingrid"))
        self.assertFalse(self.stops("mcp__notes__search_notes", query="Ingrid Solheim"), "the person's own notes are no web search")
        self.assertFalse(self.stops("mcp__playwright__browser_type", text="Ingrid Solheim"))
        self.assertFalse(self.stops("Read", file_path="people/ingrid-solheim.md"))
        self.assertFalse(self.stops("Write", file_path="notes.md", content="Ingrid Solheim"))
        for command in ("curl -s 'https://archive.org/advancedsearch.php?q=Ingrid+Solheim'", "wget https://example.org/ingrid_solheim.html", "safari search 'Ingrid Solheim Bergen'",
                        "Q='Ingrid Solheim'; curl \"https://archive.org/advancedsearch.php?q=$Q\"", "python3 tools/archive_apis.py nara 'Solheim, Ingrid'", "genealogy-kit apis nara 'Ingrid Solheim'", "genealogy-kit --project ~/family loc sru 'Solheim, Ingrid'",
                        "python3 tools/coord.py turn run archive.org --gap 5 -- curl 'https://archive.org/x?q=ingrid%20solheim'",
                        "python3 -c \"import urllib.request; urllib.request.urlopen('https://example.org/?q=Ingrid+Solheim')\"",
                        "python3 grab.py https://example.org/search 'Ingrid Solheim'", "echo $(curl 'https://example.org/?q=Ingrid Solheim')"):
            self.assertTrue(self.stops("Bash", command=command), command)
        for command in ("git commit -m 'A page for Ingrid Solheim'", "python3 tools/living.py add 'Ingrid Solheim'", "python3 tools/living.py remove 'Ingrid Solheim'",
                        "python3 tools/tree_file.py find family.ged 'Ingrid Solheim'", "grep -rn 'Ingrid Solheim' notes", "echo 'Ingrid Solheim' >> notes.md && curl https://archive.org/details/x",
                        "curl 'https://archive.org/advancedsearch.php?q=Anders+Solheim+1880'", "python3 tools/desk.py ask --site other --given Anders --surname Solheim", "genealogy-kit apis nara 'Anders Solheim 1880'", "genealogy-kit living add 'Ingrid Solheim'",
                        "python3 build.py --person 'Ingrid Solheim'", "wget https://example.org/ingrid.html; wget https://example.org/solheim.html", "osascript -e 'display notification \"Ingrid Solheim\"'", "'"):
            self.assertFalse(self.stops("Bash", command=command), command)

    def test_the_hook_stops_the_search_and_a_broken_list_stops_every_search(self):
        call = {"cwd": str(self.folder), "tool_name": "WebSearch", "tool_input": {"query": "Ingrid Solheim Minneapolis"}}
        self.assertEqual(self.hook(call, GENEALOGY_COORD_DIR=str(self.folder)).stdout, "", "no list")
        self.protect(("Ingrid", "Solheim"))
        said = json.loads(self.hook(call, GENEALOGY_COORD_DIR=str(self.folder)).stdout)["hookSpecificOutput"]
        self.assertEqual(said["permissionDecision"], "deny")
        self.assertIn("living person", said["permissionDecisionReason"])
        self.assertNotIn("Solheim", said["permissionDecisionReason"])
        before = sorted(p.name for p in self.folder.iterdir())
        fine = self.hook({**call, "tool_input": {"query": "Anders Solheim 1880"}}, GENEALOGY_COORD_DIR=str(self.folder))
        self.assertEqual((fine.returncode, fine.stdout), (0, ""))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), before, "the guard writes nothing")
        (self.folder / "living-people.json").write_text("{", encoding="utf-8")
        broken = json.loads(self.hook(call, GENEALOGY_COORD_DIR=str(self.folder)).stdout)["hookSpecificOutput"]
        self.assertEqual(broken["permissionDecision"], "deny", "a list that cannot be read protects nobody, so the search waits")
        self.assertIn("cannot be read", broken["permissionDecisionReason"])
        self.assertIn("Repair the file", broken["permissionDecisionReason"], "it says what to do next")
        other = self.hook({**call, "tool_name": "Read", "tool_input": {"file_path": "notes.md"}}, GENEALOGY_COORD_DIR=str(self.folder))
        self.assertEqual((other.returncode, other.stdout), (0, ""), "work that sends nothing goes on")
        archive = self.hook({**call, "tool_name": "WebFetch", "tool_input": {"url": "https://www.familysearch.org/"}}, GENEALOGY_COORD_DIR=str(self.folder))
        self.assertIn("deny", archive.stdout, "the first reason still works when the list is broken")

    def test_a_single_name_and_a_name_without_spaces_are_stopped(self):
        self.protect(("Rinawati", ""), ("小明", "王"))
        for query in ("rinawati jakarta 1998", "王小明 台北", "小明 王"):
            self.assertTrue(self.stops("WebSearch", query=query), query)
        self.assertTrue(self.stops("Bash", command="curl 'https://example.org/?q=%E7%8E%8B%E5%B0%8F%E6%98%8E'"))
        for query in ("rinawatis", "王大衛 1880", "Ingrid Solheim"):
            self.assertFalse(self.stops("WebSearch", query=query), query)

    def test_a_list_that_is_away_stops_every_search(self):
        self.protect(("Ingrid", "Solheim"))
        search = {"query": "Anders Solheim 1880"}
        import living
        living.remember(self.folder)
        self.assertFalse(self.stops("WebSearch", **search))
        (self.folder / "living-people.json").replace(self.folder / "away.json")
        before = sorted(p.name for p in self.folder.iterdir())
        for tool, data in (("WebSearch", search), ("WebFetch", {"url": "https://archive.org/details/x"}), ("Bash", {"command": "curl https://archive.org/details/x"})):
            why = guard.judge(tool, data, self.folder)
            self.assertRegex(why, "cannot check this request.*is not there", tool)
            self.assertIn("Only the person decides", why)
        for tool, data in (("Read", {"file_path": "notes.md"}), ("Bash", {"command": "git status"}), ("Bash", {"command": "python3 tools/living.py list"})):
            self.assertFalse(self.stops(tool, **data), "work that sends nothing goes on")
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), before, "the guard writes nothing")
        (self.folder / "away.json").replace(self.folder / "living-people.json")
        self.assertFalse(self.stops("WebSearch", **search), "the list is back, and so is the work")

    def test_a_coordinator_folder_that_is_away_stops_every_search(self):
        away = self.folder / "drive" / "genealogy-coord"
        call = {"cwd": str(self.folder), "tool_name": "WebSearch", "tool_input": {"query": "Anders Solheim 1880"}}
        said = json.loads(self.hook(call, GENEALOGY_COORD_DIR=str(away)).stdout)["hookSpecificOutput"]
        self.assertEqual(said["permissionDecision"], "deny")
        self.assertIn("GENEALOGY_COORD_DIR", said["permissionDecisionReason"])
        self.assertNotIn(str(away), said["permissionDecisionReason"])
        self.assertIn("deny", self.hook({**call, "tool_name": "WebFetch", "tool_input": {"url": "https://www.familysearch.org/"}}, GENEALOGY_COORD_DIR=str(away)).stdout)
        self.assertEqual(self.hook({**call, "tool_name": "Read", "tool_input": {"file_path": "x"}}, GENEALOGY_COORD_DIR=str(away)).stdout, "")
        self.assertFalse(away.parent.exists(), "the guard makes no folder")

    def test_the_plugin_brings_the_same_hook(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        hook = json.loads((ROOT / plugin["hooks"]).read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]
        import setup

        self.assertEqual(hook["matcher"], setup.HOOK_FOR)
        self.assertRegex(hook["hooks"][0]["command"], re.escape('[ ! -f "$f" ] || python3 "$f"'))


if __name__ == "__main__":
    unittest.main()
