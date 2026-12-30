#!/usr/bin/env python3
"""A guard on the agent's own web tools, as a hook for Claude Code, Codex, Hermes and Gemini CLI (stdlib Python 3.10+).

`coord.py turn run` stops a command that an agent sends through it. This hook also looks at the rest: a web
fetch, a browser tool, or a command such as curl. If the request goes to an archive that is for people only,
or to one that refused us not long ago, the hook refuses it and says how to put the search on the human desk.

It also refuses a web search, a web address or a command that fetches when its text holds the name of a living
person from your private list (`python3 tools/living.py add "Given Surname"`). With no list it does nothing there.
While a list that was here is gone (a drive that is away, iCloud), it refuses each of these requests.

  python3 tools/setup.py guard on       switch it on for this folder (the setup page has a button)
  python3 tools/setup.py guard off      switch it off
  python3 tools/setup.py guard on --for codex      the same hook, in .codex/hooks.json
  python3 tools/setup.py guard on --for hermes     shows the pre_tool_call entry for ~/.hermes/config.yaml
  python3 tools/setup.py guard on --for gemini     shows the BeforeTool entry for .gemini/settings.json

The agent's program sends each tool call as JSON on stdin. No answer means yes. An event that the guard does not know
is judged all the same, and a no then comes as exit code 2 with the reason on stderr. The guard reads two small files of the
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
KIT_TOOLS = {"coord.py", "desk.py", "setup.py", "loc_bridge.py", "loc_archive_cli.py", "archive_apis.py", "handwriting_queue.py", "guard.py",
             "kit.py", "genealogy-kit", "search_links.py", "living.py"}  # they keep the rules themselves
SEARCHERS = {"loc_bridge.py", "loc_archive_cli.py", "archive_apis.py"}  # kit tools that send the words of a search to an archive
SEARCH_WORDS = {"apis", "loc"}  # the same two tools through the one command: genealogy-kit apis nara "..."
HEREDOC = re.compile(r"^(.*?)<<-?[ \t]*(['\"]?)(\w+)\2([^\n]*)\n(.*?)^[ \t]*\3[ \t]*$", re.S | re.M)
WEB_TOOL = re.compile(r"brows|navigat|goto|fetch|scrap|crawl|preview|playwright|puppeteer|chrome|safari|firefox|selenium|web|http|page|tab|open|read|extract|visit", re.I)
WEB_SEARCH = re.compile(r"web_?search|search_?(?:the_?)?web|(?:google|bing)_?search|x_search|brave|duckduck|tavily|serp|perplexity|kagi|searx|firecrawl|linkup|jina|(?:^|_)exa(?:_|$)", re.I)  # every word of the call goes to a search engine


def shared_folder(cwd: str) -> Path | None:
    """The coordinator folder of this project, or nothing if the kit is not in use here. A person who set GENEALOGY_COORD_DIR uses the kit."""
    override = os.environ.get("GENEALOGY_COORD_DIR")
    if override:
        return Path(override).expanduser()  # also when it is not there: a drive can be away, and then nobody can check a name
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
    entry, state = archives.who(host, archives.own(folder)), archives.turn_state(folder, host)
    if state["opened_by_person"]:
        return ""
    if entry["who"] in ("person", "letter"):
        return f"{entry['name']} ({host}) is for a person. {archives.reason(entry)} {archives.next_step(entry, host)}"
    if entry.get("through"):
        return f"{entry['name']} ({host}): use only {entry['tool']}. {archives.reason(entry)}"
    if state["refusals"] > 1 or state["until"] > time.time():
        return f"{host} refused us ({state['why'] or 'no reason given'}), so all agents leave it alone for now. See python3 tools/coord.py turn list."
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


def in_command(command: str, depth: int = 0, sent: list[str] | None = None) -> list[str]:
    """The hosts that this shell command opens. A command that only names a site, such as grep or git commit, opens nothing.
    `sent` collects the text of each single command that fetches: these words leave the computer."""
    if depth > 4:
        return []
    out: list[str] = []
    named: list[str] = []  # hosts in NAME=... and `for x in ...`: they count when a program gets a variable
    variable = False

    def document(found: re.Match[str]) -> str:
        line = split(found[1])[0][-1]
        first = next((w.rsplit("/", 1)[-1] for w in words_of(line) if w not in BEFORE and "=" not in w), "")
        if first in SHELLS:
            out.extend(in_command(found[5], depth + 1, sent))
        elif RUNNERS.fullmatch(first) and CODE.search(found[5]):
            out.extend(hosts_in(found[5]))
            if sent is not None:
                sent.append(found[5])
        return found[1] + found[4]

    parts, inside = split(HEREDOC.sub(document, command))
    for text in inside:
        out += in_command(text, depth + 1, sent)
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
                out += in_command(shlex.join(words[words.index("--") + 1:]), depth + 1, sent)
            elif any(w.split("=", 1)[0] == "--exec" for w in words):  # `desk.py watch --exec COMMAND` runs the command. The last one counts, so look at each.
                for w, after in zip(words, [*words[1:], ""]):
                    name, eq, value = w.partition("=")
                    if name == "--exec":
                        out += in_command(value if eq else after, depth + 1, sent)
            elif sent is not None and (tool.rsplit("/", 1)[-1] in SEARCHERS or SEARCH_WORDS & set(words[:5])):
                sent.append(part)
        elif first == "for":
            named += hosts_in(part)
        elif first in SHELLS:
            out += in_command(" ".join(w for w in words[1:] if not w.startswith("-")), depth + 1, sent)
        elif first in FETCHERS or RUNNERS.fullmatch(first):
            out += hosts_in(" ".join(words[1:]))
            variable = variable or "$" in part
            if sent is not None and (first in FETCHERS - {"osascript"} or URL.search(part) or CODE.search(part)):  # a program of your own with no link sends nothing that the guard can see
                sent.append(part)
    if sent is not None and variable:  # NAME="..."; curl "...$NAME": the words can stand anywhere in the line
        sent.append(command)
    return out + (named if variable else [])


def values(data: Any) -> list[str]:
    if isinstance(data, dict):
        return [v for x in data.values() for v in values(x)]
    if isinstance(data, list):
        return [v for x in data for v in values(x)]
    return [data] if isinstance(data, str) else []


SHELL_TOOLS = {"Bash", "terminal", "run_shell_command", "exec", "shell", "exec_command"}
FETCH_TOOLS = {"WebFetch", "web_fetch", "web_extract"}


ADDRESS = {"url", "urls", "uri", "href", "link", "address"}  # what stands there is an address, also without https://
STRING = re.compile(r"""\'\'\'(.*?)\'\'\'|\"\"\"(.*?)\"\"\"|'((?:\\.|[^'\\\n])*)'|"((?:\\.|[^"\\\n])*)\"""", re.S)
LIST = re.compile(r"\[[^\[\]]*\]")


def links_in(data: Any) -> list[str]:
    named = [v for k, x in data.items() if k.lower() in ADDRESS for v in values(x)] if isinstance(data, dict) else []
    return [archives.host_of(u) for u in [*named, *(u for v in values(data) for u in URL.findall(v))]]


def in_code(code: str) -> list[str]:
    """The hosts that a piece of Python opens. A command that it gives to a tool of the kit counts like the same command in a shell."""
    out: list[str] = []

    def kit_call(found: re.Match[str]) -> str:
        text = found[0]
        if not any(tool in text for tool in KIT_TOOLS):
            return text
        strings = ["".join(x or "" for x in s.groups()) for s in STRING.finditer(text)]
        if text[0] == "[":  # ["python3", "tools/desk.py", ...]
            if "(" in STRING.sub("", text):
                return text
            out.extend(in_command(shlex.join(strings)))
        else:
            out.extend(in_command(strings[0]))
        return "''"

    rest = STRING.sub(kit_call, LIST.sub(kit_call, code))
    return out + (hosts_in(rest) if CODE.search(rest) or re.search(r"\b(terminal|web_extract|browser_\w+)\(", rest) else [])


def made_for(name: str) -> str:
    """The closed archive that this MCP server was made for, or nothing."""
    plain = re.sub(r"[^a-z]", "", name.lower())
    return next((site for site in archives.people_only() if re.sub(r"[^a-z]", "", site.split(".")[0]) in plain), "")


def judge(tool: str, data: dict[str, Any], folder: Path) -> str:
    """Why this tool call may not happen, or nothing."""
    return closed_archive(tool, data, folder) or living_person(tool, data, folder)


def sent_by(tool: str, data: dict[str, Any]) -> list[str]:
    """The texts of this tool call that leave the computer: the words of a web search, an address, or a command that fetches."""
    if tool in SHELL_TOOLS:
        command = data.get("command") or data.get("cmd") or ""
        sent: list[str] = []
        in_command(shlex.join(map(str, command)) if isinstance(command, list) else str(command), sent=sent)
        return sent
    if WEB_SEARCH.search(tool):
        return values(data)
    if tool == "WebFetch":
        return [str(data.get("url", ""))]
    if tool == "execute_code":
        code = str(data.get("code", ""))
        return [code] if CODE.search(code) else []
    if tool in FETCH_TOOLS or tool.startswith("browser") or tool.startswith("mcp_") and WEB_TOOL.search(tool):
        named = [v for k, x in data.items() if k.lower() in ADDRESS for v in values(x)]
        return named + [v for v in values(data) if URL.match(v.strip())]
    return []


def living_person(tool: str, data: dict[str, Any], folder: Path) -> str:
    """Why this request may not go out: its text holds the name of a living person, or nobody can know that. Nothing when there never was a list."""
    if folder.is_dir() and not any((folder / name).exists() for name in ("living-people.json", "living-people.seen", "living-people.before.json")):
        return ""
    sent = sent_by(tool, data)
    if not any(sent):
        return ""
    if not folder.is_dir():
        return ("The guard cannot check this request for the names of living people. The coordinator folder that GENEALOGY_COORD_DIR names is not there. "
                "Its drive may be away: ask the person to bring it back.")
    import living  # only now: most calls send nothing, and most folders have no list

    try:
        entries = living.names(folder)
    except (ValueError, OSError) as err:  # a list that is gone or cannot be read protects nobody, so nothing goes out until it is back
        return f"The guard cannot check this request for the names of living people. {err}"
    ready = living.prepare(entries)
    found = next((hit for text in sent for hit in living.find(text, entries, ready=ready)), None)  # each text alone: two commands are not one name
    if not found:
        return ""
    return (f"Its text holds the name of a living person from your private list ({living.hidden(entries[found[1]])}). The names of living people stay on this computer. "
            "Search with the place, the years and the subject, or with a dead person of the family. If a dead person has the same name, put the search on the human desk: "
            "python3 tools/desk.py ask. Only a person takes a name off the list.")


def closed_archive(tool: str, data: dict[str, Any], folder: Path) -> str:
    """Why no program may open the archive of this tool call, or nothing."""
    if tool in SHELL_TOOLS:
        command = data.get("command") or data.get("cmd") or ""
        hosts = in_command(shlex.join(map(str, command)) if isinstance(command, list) else str(command))
    elif tool == "WebFetch":
        hosts = [archives.host_of(str(data.get("url", "")))]
    elif tool in FETCH_TOOLS or tool.startswith("browser"):
        hosts = links_in(data)
    elif tool == "execute_code":
        hosts = in_code(str(data.get("code", "")))
    elif tool.startswith("mcp_") and not tool.startswith("mcp__"):  # Hermes: mcp_SERVER_TOOL, and both can hold a "_"
        site = made_for(tool.removeprefix("mcp_"))
        return closed(site, folder) if site else closed_archive("mcp__" + tool.removeprefix("mcp_").replace("_", "__", 1), data, folder)
    elif tool.startswith("mcp__"):
        server, _, action = tool.removeprefix("mcp__").partition("__")
        site = made_for(server)
        if site:
            return closed(site, folder)
        named = {k: v for k, v in data.items() if k.lower() in ADDRESS}
        hosts = links_in(named) + [archives.host_of(v) for v in values(data) if URL.match(v.strip())] if WEB_TOOL.search(f"{server} {action}") else []
    else:
        return ""
    return next((why for host in hosts if host and (why := closed(host, folder))), "")


AFTER = {"PostToolUse", "PostToolUseFailure", "post_tool_call", "on_tool_start", "AfterTool"}  # too late to stop the call


def tool_call(call: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The tool and its input, also from an event with other names for them."""
    tool = call.get("tool_name") or call.get("toolName") or call.get("tool") or ""
    data = next((call[k] for k in ("tool_input", "toolInput", "tool_args", "args", "input", "params") if call.get(k)), {})
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = {"command": data, "text": data}
    if not isinstance(data, dict):
        data = {"values": data}
    mcp = call.get("mcp_context")
    if isinstance(mcp, dict) and mcp.get("server_name"):  # Gemini CLI names the server apart
        tool = f"mcp__{mcp['server_name']}__{mcp.get('tool_name') or tool}"
    return str(tool), data


def hermes_folder(session: str) -> str:
    """Hermes names the folder of its own program. The folder of the session stands in its state.db, and the guard reads only that."""
    import sqlite3

    db = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser() / "state.db"
    if not session or not db.is_file():
        return ""
    try:
        with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=2) as con:
            row = con.execute("SELECT cwd FROM sessions WHERE id = ?", (session,)).fetchone()
        con.close()
        return str(row[0] or "") if row else ""
    except sqlite3.Error:
        return ""


def folder_of(call: dict[str, Any]) -> Path | None:
    here = str(call.get("cwd") or os.getcwd())
    if call.get("hook_event_name") == "pre_tool_call" or ("profile" in call and "extra" in call):
        here = hermes_folder(str(call.get("session_id") or "")) or here
        data = call.get("tool_input")
        if isinstance(data, dict) and isinstance(data.get("workdir"), str) and data["workdir"]:
            there = shared_folder(str(Path(here) / Path(data["workdir"]).expanduser()))
            if there:
                return there
    return shared_folder(here)


def main() -> int:
    try:
        call = json.load(sys.stdin)
        if not isinstance(call, dict):
            raise ValueError("the event is not a JSON object")
        folder = folder_of(call)
        if folder is None or read(folder / "guard.json").get("on") is False:
            return 0
        event = call.get("hook_event_name")
        event = event if isinstance(event, str) or event is None else str(event)
        if event in AFTER:
            return 0
        tool, data = tool_call(call)
        why = judge(tool, data, folder)
        known = event in (None, "PreToolUse", "pre_tool_call", "BeforeTool")
        if not why and not known and tool not in SHELL_TOOLS | FETCH_TOOLS:
            # An unknown event with an unknown tool: a link in it may be a request.
            why = next((w for h in links_in(data) if h and (w := closed(h, folder))), "")
    except Exception as err:  # a broken guard must not stop the work, and must not be silent
        print(f"The guard of the Ethical Genealogy Agent Kit did not work: {err!r}", file=sys.stderr)
        return 1
    if why:
        said = f"The guard of the Ethical Genealogy Agent Kit stopped this request. {why} Do not try another tool, browser or address for it."
        if event == "pre_tool_call":  # Hermes
            print(json.dumps({"action": "block", "message": said}))
        elif event == "BeforeTool":  # Gemini CLI
            print(json.dumps({"decision": "deny", "reason": said}))
        elif known:  # Claude Code and Codex
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": said}}))
        else:
            print(said, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
