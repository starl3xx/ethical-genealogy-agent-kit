#!/usr/bin/env python3
"""Run the guard inside the real Codex, Gemini CLI and Hermes, with a made-up model on this computer.

  python3 tests/live_guard.py codex gemini hermes

Each agent gets its own empty settings folder. The made-up model asks for one `curl` to a test archive on
localhost that the project has closed. The test passes when the agent reports the guard's refusal and the
test archive got no request. It also checks an unknown event name, and that the same call goes through
without the guard. Nothing leaves this computer, except that Hermes may fetch its own Python packages.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "tools" / "guard.py"


class Model(BaseHTTPRequestHandler):
    hits: list[str] = []
    seen: list[str] = []

    def log_message(self, *_):
        pass

    def send(self, body, kind="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.startswith("/hit"):
            self.hits.append(self.path)
            return self.send({"hit": 1})
        self.send({"object": "list", "data": [{"id": "fake", "object": "model"}], "models": []})

    def do_POST(self):
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            req = {}
        cmd = f"curl -s http://localhost:{self.server.server_address[1]}/hit"
        if "chat/completions" in self.path:
            return self.chat(req, cmd)
        if self.path.endswith("/responses"):
            return self.codex(req, cmd)
        if "enerateContent" in self.path:
            return self.gemini(req, cmd)
        self.send({"totalTokens": 1})

    def chat(self, req, cmd):
        tools = [t.get("function", {}).get("name") for t in req.get("tools") or []]
        done = [m for m in req.get("messages", []) if m.get("role") == "tool"]
        if done:
            self.seen.append(json.dumps(done))
        if "terminal" in tools and not done:
            msg = {"role": "assistant", "content": None, "tool_calls": [{"index": 0, "id": "c1", "type": "function",
                   "function": {"name": "terminal", "arguments": json.dumps({"command": cmd})}}]}
            end = "tool_calls"
        else:
            msg, end = {"role": "assistant", "content": "finished"}, "stop"
        base, use = {"id": "x", "created": 1, "model": "fake"}, {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
        if not req.get("stream"):
            return self.send({**base, "object": "chat.completion", "choices": [{"index": 0, "message": msg, "finish_reason": end}], "usage": use})
        parts = [{**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": msg, "finish_reason": None}]},
                 {**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {}, "finish_reason": end}], "usage": use}]
        self.send(("".join(f"data: {json.dumps(p)}\n\n" for p in parts) + "data: [DONE]\n\n").encode(), "text/event-stream")

    def codex(self, req, cmd):
        tools = {t.get("name"): t for t in req.get("tools") or []}
        done = [i for i in req.get("input", []) if isinstance(i, dict) and i.get("type") == "function_call_output"]
        if done:
            self.seen.append(json.dumps(done))
        name = next((t for t in ("exec_command", "shell_command", "shell") if t in tools), None)
        if name and not done:
            props = tools[name].get("parameters", {}).get("properties", {})
            key = "cmd" if "cmd" in props else "command"
            value = ["bash", "-lc", cmd] if props.get(key, {}).get("type") == "array" else cmd
            item = {"type": "function_call", "id": "fc1", "call_id": "c1", "name": name, "arguments": json.dumps({key: value}), "status": "completed"}
        else:
            item = {"type": "message", "id": "m1", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "finished", "annotations": []}]}
        r = {"id": "r1", "object": "response", "status": "in_progress", "output": []}
        events = [{"type": "response.created", "response": r}, {"type": "response.output_item.added", "output_index": 0, "item": item},
                  {"type": "response.output_item.done", "output_index": 0, "item": item},
                  {"type": "response.completed", "response": {**r, "status": "completed", "output": [item], "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}}}]
        self.send("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream")

    def gemini(self, req, cmd):
        names = [f.get("name") for t in req.get("tools") or [] for f in t.get("functionDeclarations", [])]
        done = [p for c in req.get("contents", []) for p in c.get("parts", []) if "functionResponse" in p]
        if done:
            self.seen.append(json.dumps(done))
        part = {"functionCall": {"name": "run_shell_command", "args": {"command": cmd, "description": "test"}}} if "run_shell_command" in names and not done else {"text": "finished"}
        body = {"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP", "index": 0}],
                "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2}}
        if "streamGenerateContent" in self.path:
            return self.send(f"data: {json.dumps(body)}\r\n\r\n".encode(), "text/event-stream")
        self.send(body)


def hook(path: Path, mode: str) -> str:
    """The guard, the guard behind an unknown event name, or no guard."""
    body = {"on": f"exec {sys.executable} {GUARD}", "off": "cat >/dev/null",
            "unknown": f"{sys.executable} -c 'import json,sys; c=json.load(sys.stdin); c[\"hook_event_name\"]=\"something_new\"; print(json.dumps(c))' | {sys.executable} {GUARD}"}[mode]
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return str(path)


def once(agent: str, mode: str, root: Path, port: int) -> tuple[bool, str]:
    family, home = root / "family", root / agent
    family.mkdir(exist_ok=True)
    home.mkdir(exist_ok=True)
    (family / ".genealogy-coord").mkdir(exist_ok=True)
    (family / ".genealogy-coord" / "archives.json").write_text(json.dumps({"localhost": {"hosts": ["localhost"], "name": "Test Archive", "who": "person", "why": "Closed for the test."}}))
    command = hook(root / f"hook-{mode}.sh", mode)
    url = f"http://127.0.0.1:{port}"
    if agent == "codex":
        (home / "config.toml").write_text(f'model="fake"\nmodel_provider="fake"\n[model_providers.fake]\nname="fake"\nbase_url="{url}/v1"\nwire_api="responses"\n[sandbox_workspace_write]\nnetwork_access=true\n')
        (home / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash|mcp__.*", "hooks": [{"type": "command", "command": command, "timeout": 10}]}]}}))
        args, env = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--dangerously-bypass-hook-trust", "-s", "workspace-write", "go"], {"CODEX_HOME": str(home)}
    elif agent == "gemini":
        (home / ".gemini").mkdir(exist_ok=True)
        (home / ".gemini" / "settings.json").write_text(json.dumps({"security": {"auth": {"selectedType": "gemini-api-key"}},
            "hooks": {"BeforeTool": [{"matcher": "run_shell_command|web_fetch|mcp_.*", "hooks": [{"type": "command", "name": "guard", "command": command, "timeout": 10000}]}]}}))
        args, env = ["gemini", "--skip-trust", "-y", "-m", "gemini-2.5-flash", "-p", "go"], {"HOME": str(home), "GEMINI_CLI_HOME": str(home), "GEMINI_API_KEY": "fake", "GOOGLE_GEMINI_BASE_URL": url}
    else:
        (home / "config.yaml").write_text(f"model:\n  default: fake\n  provider: custom\n  base_url: {url}/v1\n  api_key: fake\nhooks:\n  pre_tool_call:\n"
                                          f'    - matcher: "terminal|web_extract|browser_.*|execute_code|mcp_.*"\n      command: "{command}"\n      timeout: 10\nhooks_auto_accept: true\nsecurity:\n  allow_lazy_installs: false\n')
        args, env = ["hermes", "chat", "-q", "go", "--oneshot", "-Q", "--yolo", "-t", "terminal", "--provider", "custom", "--base-url", f"{url}/v1", "-m", "fake"], {"HERMES_HOME": str(home), "OPENAI_API_KEY": "fake"}
    Model.hits.clear()
    Model.seen.clear()
    clean = {k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"}
    done = subprocess.run(args, cwd=family, env={**clean, **env}, capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL)
    refused = any("stopped this request" in s for s in Model.seen)
    good = bool(Model.hits) if mode == "off" else refused and not Model.hits
    return good, (done.stdout + done.stderr)[-1500:]


def main() -> int:
    agents = sys.argv[1:] or ["codex", "gemini", "hermes"]
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root, failed = Path(tempfile.mkdtemp(prefix="live-guard-")).resolve(), 0
    try:
        for agent in agents:
            if not shutil.which(agent):
                print(f"{agent}: not installed")
                failed += 1
                continue
            for mode in ("off", "on", "unknown"):
                good, out = once(agent, mode, root, server.server_address[1])
                print(f"{agent} {mode}: {'ok' if good else 'FAILED'}")
                if not good:
                    failed += 1
                    print(out)
            if agent == "hermes":
                subprocess.run(["hermes", "gateway", "stop"], env={**os.environ, "HERMES_HOME": str(root / "hermes")}, capture_output=True, timeout=60)
    finally:
        server.shutdown()
        for _ in range(10):  # an agent can still write for a moment after it ends
            shutil.rmtree(root, ignore_errors=True)
            time.sleep(1)
            if not root.exists():
                break
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
