#!/usr/bin/env python3
"""A guard on the agent's own web tools, as a hook for Claude Code (stdlib Python 3.10+).

`coord.py turn run` stops a command that an agent sends through it. This hook also looks at the rest: a web
fetch, a browser tool, or a command such as curl. If the request goes to an archive that is for people only,
or to one that refused us not long ago, the hook refuses it and says how to put the search on the human desk.

  python3 tools/setup.py guard on       switch it on for this folder (the setup page has a button)
  python3 tools/setup.py guard off      switch it off

Claude Code sends each tool call as JSON on stdin. No answer means yes. The guard reads two small files of the
kit, sends nothing anywhere and writes nothing. It works only in a folder where the kit is in use.

It is a reminder and not a wall: a script that an agent wrote before can still open any site. The rules in
AGENTS.md stay the rules.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archives  # noqa: E402

URL = re.compile(r"""https?://[^\s'"<>\\)\]]+""", re.I)
HOST = re.compile(r"(?<![\w@.-])(?:[a-z0-9-]+\.)+[a-z]{2,}(?![\w-])", re.I)
FETCHERS = {"curl", "wget", "wget2", "http", "https", "httpie", "xh", "aria2c", "axel", "lynx", "w3m", "links", "elinks", "httrack", "yt-dlp",
            "gallery-dl", "scrapy", "playwright", "puppeteer", "chromium", "chrome", "google-chrome", "firefox", "safari", "osascript", "agent-browser"}
RUNNERS = re.compile(r"python[\d.]*|node|deno|bun|ruby|perl|uv|uvx|npx|pipx|java")  # a program that gets the address
SHELLS = {"sh", "bash", "zsh", "eval"}
BEFORE = {"sudo", "time", "nohup", "env", "xargs", "command", "exec", "nice", "timeout", "gtimeout", "do", "then", "else", "if", "while", "until", "!", "{", "("}  # words before the command itself
CODE = re.compile(r"\burllib|\brequests\.|\bhttpx\b|\baiohttp\b|\bfetch\(|\baxios\b|\bplaywright\b|\bpuppeteer\b|\bselenium\b|\bwebdriver\b|http\.client|"
                  r"Net::HTTP|\bLWP\b|cloudscraper|curl_cffi|\bmechanize\b|URI\.open|URLSession", re.I)
KIT_TOOLS = {"coord.py", "desk.py", "setup.py", "loc_bridge.py", "loc_archive_cli.py", "archive_apis.py", "handwriting_queue.py", "guard.py"}  # they keep the rules themselves
HEREDOC = re.compile(r"^(.*?)<<-?[ \t]*(['\"]?)(\w+)\2([^\n]*)\n(.*?)^[ \t]*\3[ \t]*$", re.S | re.M)
WEB_TOOL = re.compile(r"brows|navigat|goto|fetch|scrap|crawl|preview|playwright|puppeteer|chrome|safari|firefox|selenium|web|http|page|tab|open|read|extract|visit", re.I)


def shared_folder(cwd: str) -> Path | None:
    """The coordinator folder of this project, or nothing if the kit is not in use here."""
    override = os.environ.get("GENEALOGY_COORD_DIR")
    if override:
        folder = Path(override).expanduser()
        return folder if folder.is_dir() else None
    here = Path(cwd or ".").resolve()
    for top in (here, *here.parents):
        git = top / ".git"
        if git.is_file():  # a worktree: `gitdir: ...`, and there the file `commondir`
            git = (top / git.read_text(encoding="utf-8").partition("gitdir:")[2].strip()).resolve()
            common = git / "commondir"
            git = (git / common.read_text(encoding="utf-8").strip()).resolve() if common.is_file() else git
        for folder in (git / "genealogy-coord", top / ".genealogy-coord"):
            if folder.is_dir():
                return folder
        if git.is_dir():
            return None
    return None


def read(path: Path) -> dict[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def closed(host: str, folder: Path) -> str:
    """Why no program may open this host now, or nothing. A site that nobody has checked is not stopped here."""
    entry = archives.who(host, read(folder / "archives.json"))
    state = read(folder / "research-log" / "turns" / f"{archives.lock_name(host)}.json")
    if state.get("opened_by_person"):
        return ""
    if entry["who"] in ("person", "letter"):
        return f"{entry['name']} ({host}) is for a person. {archives.reason(entry)} {archives.next_step(entry, host)}"
    if entry.get("through"):
        return f"{entry['name']} ({host}): use only {entry['tool']}. {archives.reason(entry)}"
    if int(state.get("refusals", 0) or 0) > 1 or float(state.get("until", 0) or 0) > time.time():
        return f"{host} refused us ({state.get('why') or 'no reason given'}), so all agents leave it alone for now. See python3 tools/coord.py turn list."
    return ""


def hosts_in(text: str) -> list[str]:
    """Hosts of links, and bare names such as www.ancestry.com."""
    links = URL.findall(text)
    rest = URL.sub(" ", text)
    return list(dict.fromkeys(h for h in (archives.host_of(x) for x in [*links, *HOST.findall(rest)]) if h))


def split(command: str) -> tuple[list[str], list[str]]:
    """The single commands of a line, and the commands inside $(...) or `...`. Quotation marks keep a text together."""
    parts, inside, now, mark, i = [], [], "", "", 0
    while i < len(command):
        c = command[i]
        if c == "\\" and mark != "'":
            now += command[i:i + 2]
            i += 2
            continue
        if mark != "'" and (c == "`" or command.startswith("$(", i)):
            found = re.compile(r"`([^`]*)`|\$\(([^()]*)\)").match(command, i)
            if found:
                inside.append(found[1] or found[2] or "")
                now += "$_"
                i = found.end()
                continue
        if c in "'\"" and mark in ("", c):
            mark = "" if mark else c
        if c in ";|&\n" and not mark:
            parts.append(now)
            now = ""
        else:
            now += c
        i += 1
    return [*parts, now], inside


def words_of(part: str) -> list[str]:
    try:
        return shlex.split(part, comments=True)
    except ValueError:  # a quotation mark without its partner
        return part.split()


def in_command(command: str, depth: int = 0) -> list[str]:
    """The hosts that this shell command opens. A command that only names a site, such as grep or git commit, opens nothing."""
    if depth > 4:
        return []
    out: list[str] = []
    named: list[str] = []  # hosts in NAME=... and `for x in ...`: they count when a program gets a variable
    variable = False

    def document(found: re.Match[str]) -> str:
        line = split(found[1])[0][-1]
        first = next((w.rsplit("/", 1)[-1] for w in words_of(line) if w not in BEFORE and "=" not in w), "")
        if first in SHELLS:
            out.extend(in_command(found[5], depth + 1))
        elif RUNNERS.fullmatch(first) and CODE.search(found[5]):
            out.extend(hosts_in(found[5]))
        return found[1] + found[4]

    parts, inside = split(HEREDOC.sub(document, command))
    for text in inside:
        out += in_command(text, depth + 1)
    for part in parts:
        words = words_of(part)
        while words and (words[0].lower() in BEFORE or re.match(r"\w+=|-|\d+[smh]?$", words[0])):
            named += hosts_in(words.pop(0))
        if not words:
            continue
        first = words[0].rsplit("/", 1)[-1].lower().lstrip("(")
        tool = next((w for w in words[:4] if w.rsplit("/", 1)[-1] in KIT_TOOLS), "")
        if tool:
            if "turn" in words and "--" in words:  # `turn run SITE -- COMMAND` opens what the command opens
                out += in_command(shlex.join(words[words.index("--") + 1:]), depth + 1)
        elif first == "for":
            named += hosts_in(part)
        elif first in SHELLS:
            out += in_command(" ".join(w for w in words[1:] if not w.startswith("-")), depth + 1)
        elif first in FETCHERS or RUNNERS.fullmatch(first):
            out += hosts_in(" ".join(words[1:]))
            variable = variable or "$" in part
    return out + (named if variable else [])


def values(data: Any) -> list[str]:
    if isinstance(data, dict):
        return [v for x in data.values() for v in values(x)]
    if isinstance(data, list):
        return [v for x in data for v in values(x)]
    return [data] if isinstance(data, str) else []


def judge(tool: str, data: dict[str, Any], folder: Path) -> str:
    """Why this tool call may not happen, or nothing."""
    if tool == "Bash":
        hosts = in_command(str(data.get("command", "")))
    elif tool == "WebFetch":
        hosts = [archives.host_of(str(data.get("url", "")))]
    elif tool.startswith("mcp__"):
        server, _, action = tool.removeprefix("mcp__").partition("__")
        plain = re.sub(r"[^a-z]", "", server.lower())
        for site in archives.people_only():  # a server that was made for one closed archive
            if re.sub(r"[^a-z]", "", site.split(".")[0]) in plain:
                return closed(site, folder)
        hosts = [archives.host_of(v) for v in values(data) if URL.match(v.strip())] if WEB_TOOL.search(f"{server} {action}") else []
    else:
        return ""
    return next((why for host in hosts if host and (why := closed(host, folder))), "")


def main() -> int:
    try:
        call = json.load(sys.stdin)
        folder = shared_folder(str(call.get("cwd") or os.getcwd()))
        if folder is None or read(folder / "guard.json").get("on") is False:
            return 0
        why = judge(str(call.get("tool_name", "")), call.get("tool_input") or {}, folder)
    except Exception as err:  # a broken guard must not stop the work, and must not be silent
        print(f"The guard of the Ethical Genealogy Agent Kit did not work: {err!r}", file=sys.stderr)
        return 1
    if why:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"The guard of the Ethical Genealogy Agent Kit stopped this request. {why} Do not try another tool, browser or address for it."}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
