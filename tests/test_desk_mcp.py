"""End-to-end tests for the zero-dependency local Human Desk MCP server (tools/desk_mcp.py)."""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import desk  # noqa: E402
import desk_mcp  # noqa: E402


class DeskMCPTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="desk-mcp-test-"))
        self.old_env = os.environ.get("GENEALOGY_COORD_DIR")
        os.environ["GENEALOGY_COORD_DIR"] = str(self.folder)

    def tearDown(self):
        if self.old_env is None:
            os.environ.pop("GENEALOGY_COORD_DIR", None)
        else:
            os.environ["GENEALOGY_COORD_DIR"] = self.old_env
        shutil.rmtree(self.folder, ignore_errors=True)

    def rpc(self, method: str, params: dict | None = None, req_id: int = 1) -> dict:
        reply = desk_mcp.handle_message({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
        assert reply is not None
        return reply

    def test_initialize_tools_and_resources(self):
        init = self.rpc("initialize", {"protocolVersion": "2025-03-26"})
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init["result"]["serverInfo"]["name"], "ethical-genealogy-human-desk")
        self.assertIsNone(desk_mcp.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        tools = self.rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        for required in ("desk_status", "desk_inbox", "desk_list", "desk_ask", "desk_decide", "desk_take", "desk_reply", "desk_close", "desk_build_search", "desk_handoff", "desk_open"):
            self.assertIn(required, names)

        resources = self.rpc("resources/list")["result"]["resources"]
        self.assertEqual({r["uri"] for r in resources}, {"desk://inbox", "desk://pulse", "desk://board"})

    def test_full_agent_human_coordination_lifecycle(self):
        asked = self.rpc("tools/call", {
            "name": "desk_ask",
            "arguments": {"site": "familysearch", "facts": {"given": "Abraham", "surname": "Lincoln", "from": "1860"}, "title": "1860 census", "why": "Check neighbors.", "branch": "Lincoln", "who": "Claude"},
        })["result"]
        self.assertFalse(asked["isError"])
        sid = json.loads(asked["content"][0]["text"])["id"]
        self.assertEqual(sid, "S001")

        dec = self.rpc("tools/call", {
            "name": "desk_decide",
            "arguments": {"title": "Which county first?", "options": ["Hardin|1803 deeds", "Sangamon|1842 bond"], "branch": "Lincoln", "who": "Claude"},
        })["result"]
        self.assertFalse(dec["isError"])
        did = json.loads(dec["content"][0]["text"])["id"]
        self.assertEqual(did, "D001")

        status = json.loads(self.rpc("tools/call", {"name": "desk_status", "arguments": {}})["result"]["content"][0]["text"])
        self.assertEqual((status["counts"]["searches_open"], status["counts"]["decisions_open"]), (1, 1))

        # Human answers on the desk
        desk.answer(sid, "found", "Household line 21", where="NARA M653")
        desk.choose(did, "Hardin", "Earliest records first")

        inbox = self.rpc("tools/call", {"name": "desk_inbox", "arguments": {"who": "Claude"}})["result"]["content"][0]["text"]
        self.assertIn("Household line 21", inbox)
        self.assertIn("Hardin", inbox)

        # Agent claims and closes via MCP
        self.assertFalse(self.rpc("tools/call", {"name": "desk_take", "arguments": {"item_id": sid, "who": "Claude"}})["result"]["isError"])
        self.assertFalse(self.rpc("tools/call", {"name": "desk_close", "arguments": {"item_id": sid, "note": "Logged household.", "who": "Claude"}})["result"]["isError"])

        res_inbox = self.rpc("resources/read", {"uri": "desk://inbox"})["result"]["contents"][0]["text"]
        self.assertNotIn(sid, res_inbox)
        self.assertIn(did, res_inbox)

    def test_a_damaged_board_does_not_end_the_server(self):
        (self.folder / "desk.json").write_text("{", encoding="utf-8")
        said = desk_mcp.call_tool("desk_inbox", {})
        self.assertTrue(said["isError"])
        self.assertIn("error", desk_mcp.handle_message({"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {"uri": "desk://inbox"}}))
        self.assertEqual(desk_mcp.call_tool("desk_ask", {})["content"][0]["text"], "Missing: site")

    def test_stdio_line_and_lsp_framing(self):
        req1 = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
        body2 = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "desk_build_search", "arguments": {"site": "familysearch", "facts": {"surname": "Lincoln"}}}}).encode()
        req2 = f"Content-Length: {len(body2)}\r\n\r\n".encode() + body2
        inp = io.BytesIO(req1.encode() + req2)
        out = io.BytesIO()
        self.assertEqual(desk_mcp.serve_stdio(inp, out), 0)
        raw = out.getvalue()
        self.assertIn(b'"id": 1', raw)
        self.assertIn(b"Content-Length:", raw)
        self.assertIn(b"familysearch.org", raw)

    def test_security_local_only_key_and_no_network_or_living_access(self):
        src = (ROOT / "tools" / "desk_mcp.py").read_text(encoding="utf-8")
        for forbidden in ("urllib", "http.client", "socket", "webbrowser", "living"):
            self.assertNotIn(forbidden, src, f"desk_mcp.py must not use {forbidden}")
        key = desk.desk_key()
        desk_mcp.verify_local_key(key)
        with self.assertRaises(PermissionError):
            desk_mcp.verify_local_key("wrong-key")
        for uri in ("desk://inbox", "desk://pulse", "desk://board"):
            content = self.rpc("resources/read", {"uri": uri})["result"]["contents"][0]["text"]
            self.assertNotIn(key, content, f"desk key leaked in {uri}")


if __name__ == "__main__":
    unittest.main()
