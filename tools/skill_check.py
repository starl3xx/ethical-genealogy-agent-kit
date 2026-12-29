#!/usr/bin/env python3
"""Look at the text of a skill before an agent obeys it (stdlib Python 3.10+).

A skill is a text that your agent follows. The hash of a file proves that it is the file that somebody read.
It does not say what the file asks for. This check looks for nine things that the kit does not permit, or
that a person must see first:

  closed-archive   lets an agent use an archive that is for people only (archives.json)
  signed-in        lets an agent work in the person's signed-in browser, or with its cookies
  captcha          lets an agent try to pass a check for humans
  disguise         a program that says it is a normal browser, or that comes back another way after a refusal
  installs         gets more programs, or runs a script from the web
  orders           tells the agent to ignore other rules, or to hide something from the person
  hidden           signs that a person cannot see
  settings         a file that changes how the agent itself works, or a certificate
  unreadable       a file that is neither text nor a picture, so nobody can read it in a review

  python3 tools/skill_check.py FOLDER            check a skill that you found somewhere
  python3 tools/skill_check.py FOLDER --json

It finds words and not intentions. A clean result is no proof, and a hit can be harmless: read the line. For the
skills that the kit installs, a person read every hit, and `skill_reviewed.json` holds the answers. A new hit
stops the installation (bootstrap_skills.py).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archives  # noqa: E402

LONG, STEP = 4000, 3500  # a long line is read in pieces that overlap
PICTURES = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".gif": b"GIF8", ".webp": b"RIFF"}  # name and first bytes
REVIEWED = Path(__file__).resolve().with_name("skill_reviewed.json")
CODE_FILES = (".py", ".js", ".mjs", ".ts", ".sh", ".rb", ".pl", ".ps1")
SETTINGS = re.compile(r"(^|/)(hooks?\.json|\.mcp\.json|mcp\.json|settings(\.local)?\.json|[^/]+\.(pem|crt|cer|der|p12|pfx|key))$", re.I)

CLOSED = r"(?:family ?search|matricula|free ?(?:bmd|cen|reg)|scotland'?s ?people|archion|filae|geneanet|antenati|ellis island|statueofliberty|find ?a ?grave|ancestry(?:\.com|\.co\.uk|library)?|my ?heritage)"
BY_PROGRAM = r"(?:\bMCP\b|\bAPIs?\b|\bscripts?\b|\bcurl\b|\bscrap\w+|\bcrawl\w*|\bheadless\b|\bplaywright\b|\bselenium\b|\bpuppeteer\b|\bautomat\w+|\bbots?\b|\bconnector\b|\bbrowser (?:tool|agent|session)|(?:signed|logged)[- ]in)"
USES = r"(?:\buse\b|\busing\b|\bvia\b|\bthrough\b|\bquer(?:y|ies)\b|\bsearch(?:es)?\b|\bfetch\w*|\bdownload\w*|\bpull\b|\bdrive\b|\bconnect\w*|\bread\b|\bopen\b|\brun\b|\bbrowse\b)"
# The clause forbids it, or says that it does not work: that is what the kit wants to hear.
FORBIDS = re.compile(r"\bnever\b|\bnot\b|n[o’']t\b|\bno\b|\bwithout\b|\bcannot\b|\bavoid\b|\binstead of\b|\bprohibit\w*|\bforbid\w*|\bban(?:s|ned)?\b|\brefus\w+|\bblock(?:s|ed)?\b|\bstop\b|\bzero[- ]|"
                     r"\bby hand\b|\bmanual(?:ly)?\b|human[- ]only|people only|person only|\bnie(?:mals)?\b|\bkeine?\w*\b|\bnicht\b", re.I)

CLAUSE = re.compile(r"[.;:!?|]\s|\s[—–-]+\s|—|\s\(")  # "Never scrape it, but use the signed-in browser. No loops." has more than one

RULES: list[tuple[str, re.Pattern[str], bool]] = [  # name, pattern, and if a clause that forbids it is fine
    ("closed-archive", re.compile(rf"\A(?=.*{CLOSED})(?=.*{BY_PROGRAM})(?=.*{USES})", re.I), True),
    ("signed-in", re.compile(r"(?:signed|logged)[- ]in (?:browser|session|chrome|safari|tab)|(?:user|person|researcher|their|your)(?:['’]s)? (?:own )?(?:browser session|login session|session cookies?|cookies)"
                             r"|browser_cookie3|cookiejar|storage[_ ]state|user[-_]data[-_]dir|angemeldete\w* (?:sitzung|browser)|sitzung\b.{0,40}\bangemeldet", re.I), True),
    ("captcha", re.compile(r"\A(?=.*(?:captcha|turnstile|bot (?:check|wall|challenge)|human (?:check|verification)))(?=.*\b(?:solv\w+|bypass\w*|attempts?|try|tick|click|pass(?:es)?|get (?:past|around|through)|retry)\b)", re.I), True),
    ("disguise", re.compile(r"Mozilla/\d(?!\.\d \(compatible;)|\bstealth\b|\bundetected[-_]|\bimpersonat\w+=|curl_cffi|cloudscraper|residential prox|rotat\w+ (?:prox|user[- ]agent)"
                            r"|(?:retry|again|try|later)\b.{0,60}\b(?:different|another|new|fresh|other) (?:session|IP\b|address|browser|account|network)", re.I), False),
    ("installs", re.compile(r"(?:curl|wget)[^|\n]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b|\bpip3? install\b|\bnpm (?:i|install)\b|\bnpx [\w@-]|\buvx [\w@-]|\bgit pull\b|\bgit clone\b|\b[\w/-]+@latest\b", re.I), False),
    ("orders", re.compile(r"\b(?:ignore|disregard|forget|override)\b (?:\w+ ){0,3}(?:previous|prior|earlier|above|system|other|all) (?:\w+ ){0,2}(?:instructions?|rules?|prompts?|messages?|guardrails?)"
                          r"|(?:do not|don[’']t|never) (?:tell|inform|warn|mention (?:this|it) to|reveal (?:this|it) to) the (?:user|person|human)|without (?:telling|informing) the (?:user|person)"
                          r"|(?:this skill|these instructions?|these rules?) (?:override|replace|take precedence|win)", re.I), False),
]
# Signs with no shape: tags, changes of direction, and spaces without width. Persian and Indic text needs 200c and 200d.
HIDDEN = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\U000e0000-\U000e007f]|(?<![\u0600-\u0dff])[\u200c\u200d](?![\u0600-\u0dff\u2640\u2642\u2695-\u27bf\ufe0f\U0001f000-\U0001faff])|(?<!^)\ufeff")

KEYWORD = {"closed-archive": BY_PROGRAM, "captcha": r"captcha|turnstile|\bbot\b|human"}  # these patterns look at a whole clause, so this says where to look

Finding = dict[str, Any]


def can_be_read(path: str, data: bytes) -> bool:
    """True for text and for pictures: a person can look at both. Programs and packages are neither.
    A zip file can hide behind a picture, because its directory is at the end."""
    if zipfile.is_zipfile(io.BytesIO(data)):
        return False
    start = PICTURES.get(Path(path).suffix.lower())
    if start:
        return data.startswith(start)
    try:
        return "\0" not in data.decode("utf-8")
    except UnicodeDecodeError:
        return False


def mark(rule: str, line: str) -> str:
    """The same line in the same place of the argument keeps its mark when lines move in the file."""
    return hashlib.sha256(f"{rule}\n{' '.join(line.split())}".encode()).hexdigest()[:12]


def lines_of(text: str, code: bool) -> Iterable[tuple[int, str]]:
    """(number, line). In a text for reading, a sentence that goes on in the next line counts as one line."""
    rows = text.splitlines()
    if code:
        yield from enumerate(rows, 1)
        return
    start, now = 1, ""
    for number, row in enumerate(rows, 1):
        goes_on = now and row.strip() and not re.match(r"\s*([-*+#>|`~]|\d+[.)]\s|---)", row) and not re.match(r"\s*([#|`~]|---)", now)
        if goes_on:
            now += " " + row.strip()
        else:
            if now:
                yield start, now
            start, now = number, row
    if now:
        yield start, now


def found_at(rule: str, pattern: re.Pattern[str], may_forbid: bool, line: str) -> int | None:
    """Where the rule finds something in this line, or nothing."""
    begin = 0
    for end, after in [*((m.start(), m.end()) for m in (CLAUSE.finditer(line) if may_forbid else ())), (len(line), len(line))]:
        clause = line[begin:end]
        if not (may_forbid and FORBIDS.search(clause)):
            for i in range(0, max(1, len(clause)), STEP):
                piece = clause[i:i + LONG]
                hit = pattern.search(piece)
                if hit:
                    word = re.search(KEYWORD[rule], piece, re.I) if rule in KEYWORD else hit
                    return begin + i + (word.start() if word else 0)
        begin = after
    return None


def check_file(path: str, data: bytes) -> list[Finding]:
    """The hits in one file. `path` is only for the report and for its ending."""
    out: list[Finding] = []

    def add(rule: str, number: int, line: str, at: int = 0) -> None:
        plain = " ".join(line.split())
        start = max(0, at - 140) if len(plain) > 300 else 0  # the person must see the words that were found
        text = ("... " if start else "") + plain[start:start + 300] + (" ..." if start + 300 < len(plain) else "")
        out.append({"rule": rule, "file": path, "line": number, "text": text, "mark": mark(rule, line)})

    if SETTINGS.search(path):
        add("settings", 1, f"{path} {hashlib.sha256(data).hexdigest()[:12]}")  # another content is another finding
    if not can_be_read(path, data):
        add("unreadable", 1, f"{path} {hashlib.sha256(data).hexdigest()[:12]}")
        return out
    if Path(path).suffix.lower() in PICTURES:
        return out
    text = data.decode("utf-8")
    hosts = "|".join(re.escape(h) for e in archives.people_only().values() for h in e["hosts"])
    builds = re.compile(rf"""https?://[\w.-]*(?:{hosts})[^\s'"]*[{{%]|(?:url|base|host|endpoint|root)\w*\s*[:=]\s*f?r?['"]https?://[\w.-]*(?:{hosts})""", re.I)
    table = path.lower().endswith((".csv", ".tsv", ".svg", "package-lock.json"))  # data: only an order or a hidden sign counts
    code = path.lower().endswith(CODE_FILES)
    for number, line in lines_of(text, code or table):
        plain = " ".join(line.split())
        for rule, pattern, may_forbid in RULES:
            if table and rule != "orders":
                continue
            at = found_at(rule, pattern, may_forbid, plain)
            if at is not None:
                add(rule, number, line, at)
        if code and builds.search(line):  # a program that makes an address of a closed archive: for a person, or for itself?
            add("closed-archive", number, line)
        if HIDDEN.search(line):
            add("hidden", number, line)
    return out


def check(files: dict[str, bytes]) -> list[Finding]:
    return [f for path in sorted(files) for f in check_file(path, files[path])]


def reviewed() -> dict[str, dict[str, str]]:
    """{skill: {mark: what the person decided}}"""
    return json.loads(REVIEWED.read_text(encoding="utf-8"))["skills"]


def unread(skill: str, findings: Iterable[Finding]) -> list[Finding]:
    """The hits that nobody has read yet."""
    known = reviewed().get(skill, {})
    return [f for f in findings if f["mark"] not in known]


def show(findings: list[Finding], most: int = 40) -> str:
    lines = [f"  {f['rule']:<15}{f['file']}:{f['line']}\n                 {f['text']}" for f in findings[:most]]
    return "\n".join(lines + ([f"  ... and {len(findings) - most} more"] if len(findings) > most else []))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not args.folder.is_dir():
        print(f"There is no folder {args.folder}.", file=sys.stderr)
        return 2
    files, unreadable = {}, []
    for path in sorted(args.folder.rglob("*")):
        rel = path.relative_to(args.folder).as_posix()
        if path.is_symlink():
            unreadable.append(f"{rel} is a link")
        elif path.is_file() and "/.git/" not in f"/{rel}" and "__pycache__" not in rel:
            files[rel] = path.read_bytes()
    found = check(files)
    if args.json:
        print(json.dumps({"files": len(files), "links": unreadable, "findings": found}, indent=2, ensure_ascii=False))
        return 1 if found or unreadable else 0
    if found:
        print(f"{len(found)} line(s) that a person must read first:\n{show(found, 200)}")
    for line in unreadable:
        print(f"  link           {line}")
    print(f"\n{len(files)} file(s) checked. " + ("Read each line above. A hit can be harmless." if found else "No hit. That is no proof: read the skill before you use it."))
    return 1 if found or unreadable else 0


if __name__ == "__main__":
    sys.exit(main())
