"""The guard for Codex, Hermes and Gemini CLI, and archive keys that a platform adds. No network.

tests/live_guard.py runs the same guard inside the real programs of those agents.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archive_apis  # noqa: E402
import guard  # noqa: E402

URL = "https://www.familysearch.org/x"


class GuardAgentTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="guard-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.family = self.home / "family"
        self.folder = self.family / ".genealogy-coord"
        self.folder.mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items() if k not in ("GENEALOGY_COORD_DIR", "HERMES_HOME")}

    def hook(self, call, **env) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "tools" / "guard.py")], input=json.dumps(call), capture_output=True, text=True,
                              env={**self.env, **env}, check=False)

    def test_the_tools_of_each_agent(self):
        for tool, data in (("terminal", {"command": f"curl {URL}"}), ("run_shell_command", {"command": f"curl {URL}"}), ("shell", {"command": ["bash", "-lc", f"curl {URL}"]}),
                           ("web_extract", {"urls": [URL]}), ("web_fetch", {"prompt": f"Read {URL}"}), ("browser_exec", {"code": f"go('{URL}')"}),
                           ("execute_code", {"code": f"import requests\nrequests.get('{URL}')"}), ("mcp_playwright_navigate", {"url": URL}),
                           ("mcp_family_search_find_person", {"name": "Abraham Lincoln"}), ("mcp_familysearch_tree_read", {})):
            self.assertTrue(guard.judge(tool, data, self.folder), tool)
        self.assertFalse(guard.judge("terminal", {"command": f"python3 tools/desk.py ask --site other --way 'x={URL}'"}, self.folder))
        self.assertFalse(guard.judge("execute_code", {"code": f"print('{URL}')"}, self.folder))
        self.assertFalse(guard.judge("web_extract", {"urls": ["https://archive.org/x"]}, self.folder))
        self.assertFalse(guard.judge("mcp_obsidian_read_note", {"path": "Lincoln.md"}, self.folder))

    def test_no_way_around_by_accident(self):
        bare = URL.removeprefix("https://")
        for tool, data in (("browser_navigate", {"url": bare}), ("web_extract", {"urls": ["archive.org/x", bare]}), ("mcp__playwright__navigate", {"url": bare}),
                           ("execute_code", {"code": f'terminal("python3 tools/coord.py log seen X; curl {URL}")'}),
                           ("execute_code", {"code": f'requests.get("{URL}")  # then tools/coord.py'}),
                           ("execute_code", {"code": f'x = ["tools/coord.py", requests.get("{URL}")]'}),
                           ("execute_code", {"code": f'terminal("""python3 tools/coord.py turn run x -- curl {URL}""")'})):
            self.assertTrue(guard.judge(tool, data, self.folder), (tool, data))
        ask = f"python3 tools/desk.py ask --site other --way 'x={URL}'"
        for tool, data in (("execute_code", {"code": f'import requests\nterminal("{ask}")\nrequests.get("https://archive.org/x")'}),
                           ("execute_code", {"code": f'import requests, subprocess, sys\nsubprocess.run([sys.executable, "tools/desk.py", "ask", "--way", "x={URL}"])'}),
                           ("mcp__notes__create_page", {"text": f"Look at {URL} later"}), ("browser_click", {"ref": "e12"}), ("browser_navigate", {"url": "about:blank"})):
            self.assertFalse(guard.judge(tool, data, self.folder), (tool, data))

    def test_the_human_desk_and_its_commands(self):
        for tool, data in (("mcp__human-desk__desk_ask", {"site": "other", "ways": [f"The page={URL}"]}), ("mcp__human-desk__desk_reply", {"item_id": "S001", "text": f"See {URL}"}),
                           ("mcp__human-desk__desk_open", {}), ("mcp_human_desk_desk_build_search", {"site": "familysearch", "facts": {"surname": "Lincoln"}}),
                           ("Bash", {"command": "python3 tools/desk.py watch --exec 'cat >> answers.txt'"}), ("Bash", {"command": "python3 tools/desk.py watch --exec"}), ("Bash", {"command": "python3 tools/desk.py watch --exec="})):
            self.assertFalse(guard.judge(tool, data, self.folder), tool)
        for command in (f"python3 tools/desk.py watch --exec 'curl {URL}'", f"genealogy-kit desk watch --exec='curl {URL}'",
                        f"python3 tools/desk.py watch --exec true --exec 'curl {URL}'"):
            self.assertTrue(guard.judge("Bash", {"command": command}, self.folder), command)

    def test_each_agent_gets_its_own_answer(self):
        call = {"cwd": str(self.family), "tool_name": "terminal", "tool_input": {"command": f"curl {URL}"}}
        self.assertEqual(json.loads(self.hook({**call, "hook_event_name": "PreToolUse", "tool_name": "Bash"}).stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(json.loads(self.hook({**call, "hook_event_name": "pre_tool_call"}, HERMES_HOME=str(self.home)).stdout)["action"], "block")
        self.assertEqual(json.loads(self.hook({**call, "hook_event_name": "BeforeTool"}).stdout)["decision"], "deny")
        mcp = {"cwd": str(self.family), "hook_event_name": "BeforeTool", "tool_name": "navigate", "tool_input": {"url": URL},
               "mcp_context": {"server_name": "playwright", "tool_name": "navigate"}}
        self.assertEqual(json.loads(self.hook(mcp).stdout)["decision"], "deny")

    def test_hermes_uses_the_folder_of_the_session(self):
        with contextlib.closing(sqlite3.connect(self.home / "state.db")) as db, db:
            db.execute("CREATE TABLE sessions (id TEXT, cwd TEXT)")
            db.execute("INSERT INTO sessions VALUES ('s1', ?)", (str(self.family),))
        call = {"hook_event_name": "pre_tool_call", "cwd": str(self.home), "session_id": "s1", "tool_name": "terminal", "tool_input": {"command": f"curl {URL}"}}
        self.assertEqual(json.loads(self.hook(call, HERMES_HOME=str(self.home)).stdout)["action"], "block")
        self.assertEqual(self.hook({**call, "session_id": "other"}, HERMES_HOME=str(self.home)).stdout, "")

    def test_an_unknown_event_still_says_no(self):
        for call in ({"hook_event_name": "something_new", "tool_name": "Bash", "tool_input": {"command": f"curl {URL}"}},
                     {"hook_event_name": "beforeTool", "toolName": "fetcher", "toolInput": json.dumps({"url": URL})},
                     {"hook_event_name": 7, "tool": "x", "args": [URL]},
                     {"hook_event_name": "new", "tool_name": "y", "input": f"open {URL}"}):
            done = self.hook({"cwd": str(self.family), **call})
            self.assertEqual(done.returncode, 2, call)
            self.assertIn("stopped this request", done.stderr)
        quiet = self.hook({"cwd": str(self.family), "hook_event_name": "something_new", "tool_name": None, "tool_input": None})
        self.assertEqual((quiet.returncode, quiet.stdout), (0, ""))
        after = self.hook({"cwd": str(self.family), "hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": f"curl {URL}"}})
        self.assertEqual(after.returncode, 0)
        self.assertEqual(self.hook([1, 2]).returncode, 1)


class ProxyKeyTests(unittest.TestCase):
    def test_keys_that_the_platform_adds(self):
        seen = []

        def transport(url, method="GET", headers=None, body=None, timeout=30):
            seen.append((url, headers))
            return 200, {"content-type": "application/json"}, b"{}"

        with tempfile.TemporaryDirectory() as tmp:
            names = ("NARA_API_KEY", "EUROPEANA_API_KEY", "NYPL_API_TOKEN", "GOVINFO_API_KEY", "DATA_GOV_API_KEY")
            env = {k: v for k, v in os.environ.items() if k not in names}
            env.update(ARCHIVE_KEYS_BY_PROXY=",".join(names), GENEALOGY_COORD_DIR=str(Path(tmp) / "c"))
            with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(io.StringIO()) as out:
                base = ["--env-file", str(Path(tmp) / "none"), "--cache-dir", str(Path(tmp) / "cache")]
                for cmd in ("nara", "europeana", "nypl", "govinfo"):
                    self.assertEqual(archive_apis.main([*base, cmd, "--query", "x"], transport=transport, sleeper=lambda _: None), 0, cmd)
                archive_apis.main([*base, "doctor"])
                self.assertEqual(archive_apis.with_proxy_keys({"NARA_API_KEY": "mine"})["NARA_API_KEY"], "mine")
        self.assertIn("added by the platform", out.getvalue())
        self.assertIn("/api/v2/", seen[0][0])
        for url, headers in seen:
            self.assertNotIn(archive_apis.BY_PROXY, url + json.dumps(headers))
            self.assertNotIn("wskey", url)


if __name__ == "__main__":
    unittest.main()
