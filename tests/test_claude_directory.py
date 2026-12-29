#!/usr/bin/env python3
"""The edition of the kit for Claude's plugin directory."""
from __future__ import annotations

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
import claude_directory as directory  # noqa: E402
import setup  # noqa: E402


class ClaudeDirectoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.tmp.name).resolve()
        cls.out = cls.home / "synced" / "kit"
        with mock.patch("builtins.print"):
            directory.build(cls.out)
        cls.files = directory.edition()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_manifest_has_what_the_listing_needs(self):
        manifest = json.loads(self.files[".claude-plugin/plugin.json"])
        root = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["name"], manifest["version"]), (root["name"], root["version"]))
        self.assertNotIn("hooks", manifest)
        self.assertIn(manifest["icon"].removeprefix("./"), self.files)
        for key in ("documentationUrl", "supportUrl", "privacyPolicyUrl", "termsOfServiceUrl"):
            self.assertTrue(manifest[key].startswith("https://"), key)
        self.assertTrue((ROOT / "PRIVACY.md").is_file())

    def test_the_guard_is_one_plain_file(self):
        group = json.loads(self.files["hooks/hooks.json"])["hooks"]["PreToolUse"][0]
        hook = group["hooks"][0]
        self.assertEqual(group["matcher"], setup.HOOK_FOR)
        self.assertEqual((hook["command"], hook["args"]), ("bash", ["${CLAUDE_PLUGIN_ROOT}/hooks/guard.sh"]))
        with mock.patch.object(setup, "KIT", self.out):
            self.assertTrue(setup.is_plugin(), "the edition brings the guard, wherever Claude keeps it")

    def test_a_guard_that_is_gone_stops_nothing(self):
        family = self.home / "gone"
        (family / ".genealogy-coord").mkdir(parents=True)
        call = json.dumps({"cwd": str(family), "hook_event_name": "PreToolUse", "tool_name": "WebFetch", "tool_input": {"url": "https://www.familysearch.org/"}})

        def hook(plugin: Path) -> subprocess.CompletedProcess:
            env = {**{k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"}, "CLAUDE_PLUGIN_ROOT": str(plugin)}
            return subprocess.run(["bash", str(plugin / "hooks" / "guard.sh")], input=call, env=env, capture_output=True, text=True, check=False)

        self.assertIn('"deny"', hook(self.out).stdout)
        half = self.home / "half"
        (half / "hooks").mkdir(parents=True)
        (half / "hooks" / "guard.sh").write_bytes(self.files["hooks/guard.sh"])
        done = hook(half)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertNotIn(hook(self.home / "nothing").returncode, (0, 2), "Claude Code reads only 2 as a no")

    def test_only_what_the_plugin_uses(self):
        self.assertEqual(directory.problems(self.files), [])
        for rel in self.files:
            self.assertFalse(rel.startswith(("tests/", "ui/", ".github/", ".cursor-plugin/", "docs/assets/")), rel)
            self.assertNotIn("/tests/", rel)
        self.assertNotIn("plugin.json", self.files)
        self.assertNotIn(".env.example", self.files)
        self.assertEqual([r for r in self.files if r.endswith((".png", ".jpg", ".webp", ".svg"))], [".claude-plugin/icon.png"])

    def test_links_and_tools_are_there(self):
        for rel, data in self.files.items():
            if not rel.endswith(".md"):
                continue
            text = data.decode("utf-8")
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if not re.match(r"(https?:|mailto:|#)", target):
                    self.assertTrue((self.out / rel).parent.joinpath(target.split("#")[0]).exists(), f"{rel}: {target}")
            if rel.startswith(("skills/", "commands/")):
                for tool in re.findall(r"tools/([a-z_]+\.py)", text):
                    self.assertIn(f"tools/{tool}", set(self.files), f"{rel} names {tool}")
        for command in (self.out / "commands").glob("*.md"):
            self.assertIn(directory.IN_CHAT, command.read_text(encoding="utf-8"))

    def test_the_tools_run_from_the_edition(self):
        family = self.home / "family"
        family.mkdir(exist_ok=True)
        env = {**os.environ, "HOME": str(self.home), "GENEALOGY_COORD_DIR": str(self.home / "coord"), "XDG_CONFIG_HOME": str(self.home / "config")}

        def run(*args, given=""):
            return subprocess.run([sys.executable, "-B", str(self.out / args[0]), *args[1:]], cwd=family, env=env, input=given,
                                  capture_output=True, text=True, check=False)

        self.assertEqual(run("tools/coord.py", "status").returncode, 0)
        self.assertEqual(run("tools/setup.py", "status").returncode, 0)
        self.assertEqual(run("tools/setup.py", "rules").returncode, 0)
        self.assertTrue((family / "AGENTS.md").is_file())
        self.assertEqual(run("skills/genealogy-search-links/scripts/search_links.py", "link", "--site", "familysearch", "--surname", "Lincoln").returncode, 0)
        call = json.dumps({"cwd": str(family), "hook_event_name": "PreToolUse", "tool_name": "WebFetch", "tool_input": {"url": "https://www.familysearch.org/"}})
        self.assertIn('"deny"', run("tools/guard.py", given=call).stdout)

    def test_the_workflow_publishes_it(self):
        flow = (ROOT / ".github" / "workflows" / "plugin.yml").read_text(encoding="utf-8")
        self.assertIn("tools/claude_directory.py build", flow)
        self.assertIn("refs/heads/claude-directory", flow)


if __name__ == "__main__":
    unittest.main()
