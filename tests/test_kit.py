"""genealogy-kit: one command for every agent, the remembered folder, cloud agents and the skill that works alone."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archives  # noqa: E402
import guard  # noqa: E402
import kit  # noqa: E402
import setup  # noqa: E402


class KitCase(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="kit-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.family, self.away = self.home / "family", self.home / "away"
        self.family.mkdir()
        self.away.mkdir()
        drop = {"GENEALOGY_COORD_DIR", "GENEALOGY_PROJECT", "GENEALOGY_CLOUD", "XDG_CONFIG_HOME", "DESK_DEMO", "ARCHIVE_ENV_FILE", "ARCHIVE_KEYS_BY_PROXY"}
        self.env = {**{k: v for k, v in os.environ.items() if k not in drop}, "HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"}

    def kit(self, *args: str, cwd: Path | None = None, script: Path = ROOT / "tools" / "kit.py", **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), *args], cwd=cwd or self.away, env={**self.env, **env}, capture_output=True, text=True, check=False)

    def ask(self, **kw) -> subprocess.CompletedProcess:
        return self.kit("desk", "ask", "--site", "familysearch", "--given", "Anna", "--surname", "Keller", "--from", "1880", "--why", "Who lived with her?", **kw)


class CommandTests(KitCase):
    def test_connect_puts_the_command_on_this_computer(self):
        done = self.kit("connect", "--project", str(self.family))
        self.assertEqual(done.returncode, 0, done.stderr)
        command = self.home / ".local" / "bin" / "genealogy-kit"
        self.assertTrue(os.access(command, os.X_OK))
        self.assertEqual(self.kit("where", script=command).stdout.strip(), str(ROOT))
        self.assertIn(str(self.family), self.kit("project").stdout)
        self.assertEqual(self.kit("connect").returncode, 0, "a second time is fine")

    def test_another_program_with_that_name_stays(self):
        folder = self.home / "bin"
        folder.mkdir()
        (folder / "genealogy-kit").write_text("mine", encoding="utf-8")
        self.assertEqual(self.kit("connect", "--bin", str(folder)).returncode, 2)
        self.assertEqual((folder / "genealogy-kit").read_text(encoding="utf-8"), "mine")

    def test_the_command_follows_a_plugin_update(self):
        cache = self.home / "plugins" / "cache" / "kit"
        for version in ("1.0.9", "1.0.10"):
            (cache / version / "tools").mkdir(parents=True)
            (cache / version / "tools" / "kit.py").write_text(f"print('{version}')", encoding="utf-8")
        command = self.home / "genealogy-kit"
        command.write_text(kit.launcher(cache / "1.0.8"), encoding="utf-8")
        self.assertEqual(self.kit(script=command).stdout.strip(), "1.0.10")

    def test_skills_for_any_agent(self):
        mine = self.home / ".agents" / "skills" / "ethical-genealogy"
        mine.mkdir(parents=True)
        (mine / "SKILL.md").write_text("mine", encoding="utf-8")
        for _ in range(2):
            self.assertEqual(self.kit("connect", "--skills").returncode, 0)
        self.assertEqual((mine / "SKILL.md").read_text(encoding="utf-8"), "mine")
        self.assertTrue((self.home / ".agents" / "skills" / "genealogy-search-links" / "scripts" / "search_links.py").is_file())


class ProjectTests(KitCase):
    def test_an_agent_elsewhere_reaches_the_same_desk(self):
        self.kit("project", str(self.family))
        self.assertEqual(self.ask().returncode, 0)
        self.assertTrue((self.family / ".genealogy-coord" / "desk.json").is_file())
        self.assertFalse((self.away / ".genealogy-coord").exists())
        said = self.kit("chat").stdout
        self.assertIn("[S001]", said)
        self.assertIn("Who lived with her?", said)
        self.assertIn("https://www.familysearch.org/", said)

    def test_a_folder_that_uses_the_kit_wins(self):
        self.kit("project", str(self.family))
        (self.away / ".genealogy-coord").mkdir()
        self.assertIn(str(self.away), self.kit("coord", "where").stdout)
        self.assertIn(str(self.family), self.kit("--project", str(self.family), "coord", "where").stdout)
        self.assertIn(str(self.family), self.kit("coord", "where", GENEALOGY_PROJECT=str(self.family)).stdout)

    def test_files_keep_their_place(self):
        self.kit("project", str(self.family))
        self.ask()
        done = self.kit("desk", "export", "--out", "desk.html")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.away / "desk.html").is_file())
        (self.away / "tree.ged").write_text("0 HEAD", encoding="utf-8")
        there = str(self.away / "tree.ged")
        self.assertEqual(kit.keep_paths(["check", "tree.ged", "--", "tree.ged"], self.away), ["check", there, "--", "tree.ged"])
        self.assertEqual(kit.keep_paths(["--file=tree.ged", "--out=new.html", "--place=Iowa"], self.away), [f"--file={there}", f"--out={self.away / 'new.html'}", "--place=Iowa"])

    def test_the_projects_own_tools_come_first(self):
        (self.family / "tools").mkdir()
        (self.family / "tools" / "coord.py").write_text("print('own')", encoding="utf-8")
        self.assertEqual(self.kit("--project", str(self.family), "coord", "status").stdout.strip(), "own")

    def test_the_log_can_stay_inside_the_folder(self):
        subprocess.run(["git", "init", "-q", str(self.family)], check=True)
        self.kit("project", str(self.family), "--keep-log")
        self.ask()
        self.assertTrue((self.family / "genealogy-log" / "desk.json").is_file())
        self.assertIn("genealogy-log", self.kit("project", str(self.family)).stdout, "the same folder keeps its log")
        self.kit("setup", "guard", "on", "--for", "codex")
        self.assertTrue((self.family / ".codex" / "hooks.json").is_file())
        said = subprocess.run(["git", "status", "--short", "--untracked-files=all"], cwd=self.family, capture_output=True, text=True, check=True).stdout
        self.assertNotIn(".codex", said, "it names a folder of this computer")
        subprocess.run(["git", "add", "-f", ".codex/hooks.json"], cwd=self.family, check=True)
        self.assertIn("git rm --cached", self.kit("setup", "guard", "on", "--for", "codex").stdout)
        self.assertNotIn("genealogy-log", self.kit("project", str(self.away)).stdout)
        self.kit("project", "--forget")
        self.assertIn("No folder", self.kit("project").stdout)


class CloudTests(KitCase):
    def test_no_page_on_a_cloud_computer(self):
        for args in (("desk", "open"), ("setup", "open"), ("coord", "desk", "open"), ("desk", "demo")):
            done = self.kit(*args, GENEALOGY_CLOUD="1")
            self.assertEqual(done.returncode, 2, args)
            self.assertIn("genealogy-kit chat", done.stderr)

    def test_skydive(self):
        repo = self.home / ".self"
        repo.mkdir()
        (repo / "soul.md").write_text("I am Vera.\n", encoding="utf-8")
        (repo / "Dockerfile").write_text("FROM base\n", encoding="utf-8")
        for _ in range(2):
            done = self.kit("cloud", "skydive")
            self.assertEqual(done.returncode, 0, done.stderr)
        soul = (repo / "soul.md").read_text(encoding="utf-8")
        self.assertTrue(soul.startswith("I am Vera."))
        self.assertEqual(soul.count(setup.RULES_START), 1)
        self.assertEqual((repo / "Dockerfile").read_text(encoding="utf-8").count(kit.MARK), 1)
        self.assertTrue((repo / "skills" / "ethical-genealogy" / "SKILL.md").is_file())
        inside = repo / "genealogy-kit" / "tools" / "kit.py"
        self.assertEqual(self.kit("desk", "open", script=inside).returncode, 2)
        self.kit("project", str(self.family), "--keep-log", script=inside)
        self.assertEqual(self.ask(script=inside).returncode, 0)
        self.kit("cloud", "skydive")
        self.assertIn(str(self.family), self.kit("project", script=inside).stdout, "an update keeps the folder")
        self.assertEqual(self.kit("loc", "doctor", script=inside).returncode, 0)

    def test_any_cloud_computer(self):
        done = self.kit("cloud", "here")
        self.assertEqual(done.returncode, 0, done.stderr)
        command = self.home / ".local" / "bin" / "genealogy-kit"
        self.assertEqual(self.kit("where", script=command).stdout.strip(), str(self.home / "genealogy-kit"))
        self.assertEqual(self.kit("setup", "open", script=command).returncode, 2)
        place = self.home / "genealogy-kit"
        self.assertEqual(self.ask(script=place / "tools" / "kit.py", cwd=place).returncode, 0)
        (place / ".env").write_text("X=1", encoding="utf-8")
        (place / "tools" / "old.py").write_text("", encoding="utf-8")
        self.assertEqual(self.kit("cloud", "here").returncode, 0)
        self.assertTrue((place / ".genealogy-coord" / "desk.json").is_file(), "an update never loses research")
        self.assertTrue((place / ".env").is_file())
        self.assertFalse((place / "tools" / "old.py").exists())
        self.assertFalse((self.home / "genealogy-kit.new").exists())
        self.assertIn("familysearch.org", self.kit("link", "--site", "familysearch", "--surname", "Lincoln", script=command).stdout)

    def test_a_message_for_each_cloud_agent(self):
        text = self.kit("cloud").stdout
        for name in ("claude-duet", "openai-dots", "skydive", "muse"):
            self.assertIn(name, text)


class AloneTests(KitCase):
    def test_the_skill_carries_exact_copies_of_the_tools(self):
        self.assertEqual(kit.stale(), [], "run: python3 tools/kit.py package refresh")
        carrier = self.home / "scripts"
        carrier.mkdir()
        (carrier / "archives.json").write_text("{}", encoding="utf-8")
        (carrier / "old.py").write_text("", encoding="utf-8")
        with mock.patch.object(kit, "CARRIER", carrier):
            self.assertIn("archives.json", kit.stale())
            kit.refresh()
            self.assertEqual(kit.stale(), [])
        self.assertEqual(sorted(f.name for f in carrier.iterdir()), sorted(kit.CARRIED))
        self.assertEqual((carrier / "archives.json").read_bytes(), (ROOT / "tools" / "archives.json").read_bytes())

    def test_the_skill_works_alone(self):
        alone = self.home / "skill"
        shutil.copytree(ROOT / "skills" / "genealogy-search-links", alone)
        script = alone / "scripts" / "search_links.py"
        self.assertIn("familysearch.org", self.kit("link", "--site", "familysearch", "--surname", "Keller", script=script).stdout)
        self.assertIn("Fill in:", self.kit("link", "--site", "freebmd", "--surname", "Keller", script=script).stdout)
        self.assertEqual(self.kit("who", "www.findagrave.com", script=script).returncode, 2)
        self.assertEqual(self.kit("who", "archive.org", script=script).returncode, 0)
        self.assertEqual(self.kit("who", "nobody.example", script=script).returncode, 3)
        sites = self.kit("sites", "--place", "Leiden, Netherlands", script=script).stdout
        self.assertIn("dutch-records", sites)
        self.assertNotIn("california-papers", sites)
        self.assertEqual(list(self.away.iterdir()), [], "nothing is saved")
        text = (alone / "SKILL.md").read_text(encoding="utf-8")
        for entry in archives.people_only().values():
            self.assertIn(entry["name"].removeprefix("The "), text)

    def test_packages_have_no_hooks(self):
        for kind in ("openai", "claude", "skill"):
            with zipfile.ZipFile(kit.package(kind, self.home / f"{kind}.zip")) as z:
                names = z.namelist()
                self.assertFalse([n for n in names if "hooks" in n or n.startswith("bin/")])
                if kind == "openai":
                    self.assertNotIn("hooks", json.loads(z.read("plugin.json"))["extensions"]["com.openai"])
                    self.assertIn("skills/genealogy-search-links/scripts/search_links.py", names)
                if kind == "claude":
                    self.assertNotIn("hooks", json.loads(z.read(".claude-plugin/plugin.json")))
                if kind == "skill":
                    self.assertIn("genealogy-search-links/SKILL.md", names)


class OtherAgentTests(KitCase):
    def test_the_guard_knows_the_command(self):
        folder = self.home / "c"
        folder.mkdir()
        url = "https://www.familysearch.org/x"
        self.assertFalse(guard.judge("terminal", {"command": f"genealogy-kit desk ask --site other --way 'x={url}'"}, folder))
        self.assertTrue(guard.judge("terminal", {"command": f"genealogy-kit coord turn run archive.org -- curl {url}"}, folder))
        self.assertFalse(guard.judge("Bash", {"command": f"python3 tools/kit.py who {url}"}, folder))

    def test_guard_and_rules_for_other_agents(self):
        subprocess.run(["git", "init", "-q", str(self.family)], check=True)
        run = lambda *a: self.kit("--project", str(self.family), "setup", *a)  # noqa: E731
        said = run("guard", "on", "--for", "codex").stdout
        self.assertIn("Codex is on", said)
        self.assertIn("web search of Codex itself", said, "it says what it cannot see")
        self.assertIn("guard.py", (self.family / ".codex" / "hooks.json").read_text(encoding="utf-8"))
        run("guard", "on")
        self.assertIn("Removed", run("guard", "off", "--for", "codex").stdout)
        self.assertNotIn("guard.py", (self.family / ".codex" / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("off", run("guard", "status", "--for", "codex").stdout)
        self.assertIn("The guard is on", run("guard", "status").stdout, "Claude Code keeps its guard")
        self.assertIn("config.yaml", run("guard", "status", "--for", "hermes").stdout)
        self.assertIn("pre_tool_call", run("guard", "on", "--for", "hermes").stdout)
        self.assertIn("BeforeTool", run("guard", "on", "--for", "gemini").stdout)
        (self.family / "AGENTS.md").write_text("# Mine\n", encoding="utf-8")
        for _ in range(2):
            self.assertEqual(run("rules", "--add").returncode, 0)
        text = (self.family / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Mine\n"))
        self.assertEqual(text.count(setup.RULES_START), 1)


if __name__ == "__main__":
    unittest.main()
