#!/usr/bin/env python3
"""Who may search this archive: a program, or only a person? (stdlib Python 3.10+)

`archives.json` beside this file holds the answers: one entry for each archive, with the reason, the terms,
the day on which somebody read them, and who that was. coord.py, desk.py and guard.py all ask here, so a
rule stands in one place.

  python3 tools/coord.py who findagrave.com                 what the register says
  python3 tools/coord.py who example.org --look             read its robots.txt once, and keep the answer
  python3 tools/coord.py who example.org --says person --why "The terms prohibit robots" --terms https://...

Three rules:
  - An archive that nobody has checked is for a person. `--look` checks it with one request.
  - Your own entries are in `archives.json` in the shared coordinator folder, for all worktrees.
  - If two entries disagree, the stricter one wins. So your entry can close an archive, and never open one
    that the kit has closed. For that, a person with permission runs `coord.py turn clear HOST --force`.
"""
from __future__ import annotations

import functools
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

REGISTER = Path(__file__).resolve().with_name("archives.json")
STRICT = {"program": 0, "letter": 1, "person": 2}
AGENT = "ethical-genealogy-agent-kit/1.0 (+https://github.com/starl3xx/ethical-genealogy-agent-kit)"
# Programs of AI companies. A site that turns one of them away does not want an AI agent, whatever its name is.
AI_AGENTS = ("claude-user", "claudebot", "claude-searchbot", "claude-web", "anthropic-ai", "chatgpt-user", "gptbot", "oai-searchbot",
             "google-extended", "gemini-deep-research", "perplexitybot", "perplexity-user", "grokbot", "xai-grok", "ccbot", "bytespider", "meta-externalagent")

Entry = dict[str, Any]


def host_of(text: str) -> str:
    """The host of an address or a bare name, in small letters, or nothing."""
    text = text.strip()
    try:
        host = urllib.parse.urlsplit(text if "://" in text else f"//{text}").hostname or ""
    except ValueError:
        return ""
    return re.sub(r"[^a-z0-9._-]", "_", host.rstrip("."))


@functools.lru_cache(maxsize=1)
def register() -> dict[str, Entry]:
    """Every host of the kit's register, with its entry. A broken file stops everything: no rule is no permission."""
    rows = json.loads(REGISTER.read_text(encoding="utf-8"))["archives"]
    return {host: row for row in rows for host in row["hosts"]}


def nearest(host: str, table: dict[str, Entry]) -> Entry | None:
    """The entry of this host, or of the closest domain above it: tile.loc.gov comes before loc.gov."""
    parts = host.split(".")
    return next((table[name] for i in range(len(parts)) if (name := ".".join(parts[i:])) in table), None)


def lock_name(host: str) -> str:
    """All hosts of an archive that is closed to programs share one lock, with the name of its first host."""
    entry = nearest(host, register())
    return entry["hosts"][0] if entry and entry["who"] != "program" else host


def who(host: str, own: dict[str, Entry] | None = None) -> Entry:
    """The entry that counts for this host, or {"who": "unknown"}."""
    kit, mine = nearest(host, register()), nearest(host, own or {})
    if not (kit or mine):
        return {"who": "unknown", "name": host, "why": "Nobody has read its rules yet."}
    if kit and mine and STRICT[kit["who"]] == STRICT[mine["who"]]:  # what your look at robots.txt found still counts
        return {**kit, **{k: mine[k] for k in ("closed", "open", "gap") if k in mine}}
    return max((e for e in (kit, mine) if e), key=lambda e: STRICT[e["who"]])


def people_only() -> dict[str, Entry]:
    """The archives that coord.py locks from the start: their terms or their servers refuse programs."""
    return {e["hosts"][0]: e for e in register().values() if e.get("locked")}


def reason(entry: Entry) -> str:
    """Why, and who says so."""
    source = "" if entry.get("by", "kit") == "kit" else f" ({entry['by']}, {entry['read']})"
    return entry["why"] + source


def in_words(entry: Entry, host: str) -> list[str]:
    """For the terminal and for an agent."""
    verdict = {"person": "FOR A PERSON", "letter": "BY LETTER", "program": "A PROGRAM MAY", "unknown": "NOT CHECKED, so it is for a person"}[entry["who"]]
    lines = [f"{entry['name']} ({host}): {verdict}", f"  Why    : {reason(entry)}"]
    if entry.get("closed"):
        lines.append(f"  Closed : {', '.join(entry['closed'][:8])}{' ...' if len(entry['closed']) > 8 else ''}")
    lines += [f"  {label:<7}: {entry[key]}" for label, key in (("Rules", "terms"), ("Read on", "read"), ("Control", "control")) if entry.get(key)]
    if entry.get("gap"):
        lines.append(f"  Pause  : at least {entry['gap']} seconds between two requests")
    if entry.get("tool"):
        lines.append(f"  An agent uses {entry['tool']}.")
    return lines


def desk_name(host: str) -> str:
    """The name of this archive on the human desk, or `other`."""
    try:
        import desk_sites
    except ImportError:
        return "other"
    return next((key for key, site in desk_sites.SITES.items() if site["host"] and (host == site["host"] or host.endswith("." + site["host"]))), "other")


def next_step(entry: Entry, host: str) -> str:
    """What an agent does instead of the request."""
    if entry["who"] == "unknown":
        return (f"Read its rules first: python3 tools/coord.py who {host} --look (one request, for robots.txt). "
                f"If its terms keep programs out: python3 tools/coord.py who {host} --says person --why \"...\" --terms https://...")
    way = "--site other --task letter" if entry["who"] == "letter" else f"--site {desk_name(host)}"
    tool = f" An agent may use {entry['tool']}." if entry.get("tool") else ""
    return f"Put it on the human desk: python3 tools/desk.py ask {way}.{tool}"


# ---------------------------------------------------------------------------
# robots.txt
# ---------------------------------------------------------------------------
def groups(text: str) -> list[tuple[set[str], list[tuple[bool, str]], float]]:
    """(names of programs, (allowed?, path) rules, seconds to wait) for each group of a robots.txt."""
    out: list[tuple[set[str], list[tuple[bool, str]], float]] = []
    names: set[str] = set()
    rules: list[tuple[bool, str]] = []
    wait, open_group = 0.0, False
    for line in text.splitlines():
        key, _, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not open_group:  # the first name after some rules starts a new group
                if names:
                    out.append((names, rules, wait))
                names, rules, wait = set(), [], 0.0
            names.add(value.lower())
            open_group = True
        elif key in ("allow", "disallow", "crawl-delay"):
            open_group = False
            if key == "crawl-delay":
                wait = float(value) if re.fullmatch(r"\d+(\.\d+)?", value) else wait
            elif value:
                rules.append((key == "allow", value))
    return [*out, (names, rules, wait)] if names else out


def allowed(path: str, rules: list[tuple[bool, str]]) -> bool:
    """RFC 9309: the longest rule that fits decides, and `allow` wins a draw. `*` is anything, `$` is the end."""
    def fits(rule: str) -> bool:
        pattern = ".*".join(re.escape(part) for part in rule.removesuffix("$").split("*"))
        return re.match(pattern + ("$" if rule.endswith("$") else ""), path) is not None

    return max(((len(rule), ok) for ok, rule in rules if fits(rule)), default=(0, True))[1]


def read_robots(text: str) -> Entry:
    """What a robots.txt says to an AI agent. A site that turns away one AI company's program is for a person."""
    found = groups(text)
    away = sorted({n for names, rules, _ in found for n in names if n in AI_AGENTS and not allowed("/", rules)})
    everyone = [g for g in found if "*" in g[0]]
    rules = [r for g in everyone for r in g[1]]
    wait = max((g[2] for g in everyone), default=0)
    if away:
        return {"who": "person", "why": f"Its robots.txt turns away programs of AI companies: {', '.join(away[:6])}."}
    if not allowed("/", rules):
        return {"who": "person", "why": "Its robots.txt closes the site to programs."}
    closed = [rule for ok, rule in rules if not ok]
    return {"who": "program", "why": "Its robots.txt lets programs in" + (", but not everywhere." if closed else "."),
            **({"closed": closed[:200], "open": [rule for ok, rule in rules if ok][:200]} if closed else {}), **({"gap": wait} if wait else {})}


def closed_path(url: str, entry: Entry) -> bool:
    """True if the robots.txt that you read closes this address."""
    parts = urllib.parse.urlsplit(url)
    rules = [(False, r) for r in entry.get("closed", [])] + [(True, r) for r in entry.get("open", [])]
    return not allowed((parts.path or "/") + (f"?{parts.query}" if parts.query else ""), rules)


def fetch(url: str) -> tuple[int, str, str]:
    """(status, type, text). Says who it is, and asks once."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=20) as resp:
            return resp.status, resp.headers.get_content_type(), resp.read(500_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get_content_type() if err.headers else "", ""


def look(host: str, get: Callable[[str], tuple[int, str, str]] | None = None) -> Entry | None:
    """Read robots.txt once. None: the site gave no clear answer, so nobody knows yet."""
    try:
        status, kind, text = (get or fetch)(f"https://{host}/robots.txt")
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if status in (401, 403, 405, 406, 412, 429, 451):
        return {"who": "person", "why": f"The site refuses programs, also for its robots.txt (HTTP {status})."}
    if status >= 500:
        return None
    if status >= 400:  # no file is no rule
        return {"who": "program", "why": "It has no robots.txt, so it sets no rule there for programs."}
    if kind == "text/html" or text.lstrip()[:1] == "<":
        if re.search(r"just a moment|captcha|challenge|are you (a )?(human|robot)|access denied", text, re.I):
            return {"who": "person", "why": "The site asks programs to prove that they are human."}
        return {"who": "program", "why": "It has no robots.txt, so it sets no rule there for programs."}
    return read_robots(text)
