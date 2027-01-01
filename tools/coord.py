#!/usr/bin/env python3
"""Multi-agent genealogy research coordinator (100% Python 3.10+ stdlib).

Gives concurrent AI agents (Claude, Codex, Gemini, Grok Build) across parallel Git
worktrees one shared, conflict-free runtime directory at
`<git-common-dir>/genealogy-coord/` (or `$GENEALOGY_COORD_DIR`):

  - where / status                 Inspect active claims, reservations, locks & logs
  - claim / release                Claim ancestral lines with person-ID overlap alerts
  - reserve / release-reservation  Mint collision-free source/scan ID ranges
  - who                            Who may search this archive: a program, or only a person? (archives.py)
  - turn run|refused|status|list|clear  Per-host pacing & shared circuit breaker
  - log seen|search|read|recent|grid  Deduplicated search/page log (positive control required!)
                                   `log grid` shows which pages of each register were read, and the gaps between them
                                   A search that was stopped is `--result refused --kind ...`, never `none` (refusals.py)
  - dead-end / tactic              Permanent ruled-out namesakes & shared archive tips
  - blind-request / prep / resolve Cross-provider metadata-stripped handwriting review
  - desk ...                       The human desk: searches and handwriting for a person (desk.py)
  - check                          Pre-merge conflict, image magic-byte & secret/PII scrub
  - snapshot                       Render live board into RESEARCH_BOARD.md markers

Inspired by `paper-trail` (MIT, Nacho Iacovino) and Genealogical Proof Standard workflows.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # Windows fallback
    fcntl = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import archives  # noqa: E402
import refusals  # noqa: E402

# The archives that are closed from the start. The list, the reasons and the terms are in archives.json.
DEFAULT_HARD_LOCKS: dict[str, str] = {
    site: f"HOLD (hard lock): {entry['name']} is for people only. {archives.reason(entry)} "
          f"Give a person the search: python3 tools/desk.py ask. Terms: {entry['terms']}"
    for site, entry in archives.people_only().items()
}

COOLDOWN_SECONDS = 3600
REFUSAL_KINDS = refusals.KINDS  # cmd_turn has a number with the name `refusals`

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff"}

LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("absolute_macos_path", re.compile(r"/Users/[A-Za-z0-9._-]+/")),
    ("absolute_linux_home", re.compile(r"/home/[A-Za-z0-9._-]+/")),
    ("absolute_windows_path", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\")),
    ("file_uri", re.compile(r"file:///")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("openai_or_api_secret", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def git_out(*args: str, cwd: Path | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["git", *args],
            cwd=str(cwd or Path.cwd()),
            capture_output=True,
            text=True,
            check=False,
        )
        return p.returncode, p.stdout.strip()
    except OSError:
        return 1, ""


def current_branch(cwd: Path | None = None) -> str:
    rc, out = git_out("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd)
    return out if rc == 0 and out else "(no-git)"


def coord_dir() -> Path:
    override = os.environ.get("GENEALOGY_COORD_DIR")
    if override:
        d = Path(override).expanduser().resolve()
    else:
        rc, out = git_out("rev-parse", "--git-common-dir")
        if rc == 0 and out:
            p = Path(out)
            if not p.is_absolute():
                p = (Path.cwd() / p).resolve()
            d = p / "genealogy-coord"
        else:
            d = (Path.cwd() / ".genealogy-coord").resolve()
    d.mkdir(parents=True, exist_ok=True)
    turns_dir = d / "research-log" / "turns"
    turns_dir.mkdir(parents=True, exist_ok=True)
    _seed_default_locks(turns_dir)
    return d


def _seed_default_locks(turns_dir: Path) -> None:
    for site, why in DEFAULT_HARD_LOCKS.items():
        fp = turns_dir / f"{site}.json"
        # A record from before the site was on the list also gets the lock, unless a person opened the lock.
        known = read_json(fp, None)
        if not isinstance(known, dict) or not (known.get("hard_lock") or known.get("opened_by_person")):
            payload = {
                "site": site,
                "refusals": 99,
                "why": why,
                "hard_lock": True,
                "last": 0,
                "until": 0,
            }
            fp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


@contextlib.contextmanager
def file_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+", encoding="utf-8") as fh:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(path.with_suffix(".lock")):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def sanitize_site(site: str) -> str:
    s = archives.host_of(site)
    if not s:
        raise ValueError(f"Invalid site name: {site!r}")
    return archives.lock_name(s)  # every host of a closed archive shares one lock


def read_site_turns() -> list[dict[str, Any]]:
    d = coord_dir() / "research-log" / "turns"
    now = time.time()
    out: list[dict[str, Any]] = []
    for f in sorted(d.glob("*.json")):
        s = read_json(f, None)
        if not isinstance(s, dict) or sanitize_site(f.stem) != f.stem:  # an old record of a host that now shares a lock
            continue
        refusals = int(s.get("refusals", 0) or 0)
        until = float(s.get("until", 0) or 0)
        if refusals > 1:
            status = f'LOCKED ({refusals}x: {s.get("why", "")})'
        elif until > now:
            status = f'CLOSED until {time.strftime("%H:%M", time.localtime(until))} ({s.get("why", "")})'
        else:
            last = time.strftime("%Y-%m-%d %H:%M", time.localtime(s["last"])) if s.get("last") else "never"
            status = f"open (last: {last})"
        out.append({"site": f.stem, "status": status, **s})
    return out


# ---------------------------------------------------------------------------
# Claims & Reservations
# ---------------------------------------------------------------------------
def cmd_claim(args: argparse.Namespace) -> int:
    d = coord_dir()
    p = d / "claims.json"
    people = [x.strip().lstrip("#") for x in (args.people or "").split(",") if x.strip()]
    with file_lock(d / "claims.lock"):
        claims: list[dict[str, Any]] = read_json(p, [])
        active = [c for c in claims if c.get("status") == "active"]
        for c in active:
            overlap = sorted(set(people) & set(c.get("people", [])))
            if overlap:
                ids = ", ".join(f"#{x}" for x in overlap)
                print(
                    f"WARNING: Person overlap ({ids}) with active claim [{c['id']}] by {c['who']} ({c['scope']})",
                    file=sys.stderr,
                )
        cid = f"C{len(claims) + 1:03d}"
        entry = {
            "id": cid,
            "scope": args.scope,
            "people": people,
            "who": args.who or os.environ.get("USER", "agent"),
            "branch": current_branch(),
            "status": "active",
            "note": args.note or "",
            "created_at": now_iso(),
        }
        claims.append(entry)
        write_json(p, claims)
    print(f"Claimed [{cid}] {entry['scope']} for {entry['who']} on {entry['branch']}")
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    d = coord_dir()
    p = d / "claims.json"
    with file_lock(d / "claims.lock"):
        claims: list[dict[str, Any]] = read_json(p, [])
        for c in claims:
            if c.get("id") == args.claim_id:
                c["status"] = args.status
                c["closed_at"] = now_iso()
                if args.note:
                    c["close_note"] = args.note
                write_json(p, claims)
                print(f"Marked [{args.claim_id}] {c['scope']} -> {args.status}")
                return 0
    print(f"Claim {args.claim_id} not found.", file=sys.stderr)
    return 1


def _scan_existing_prefix_max(prefix: str, scan_root: Path) -> int:
    pat = re.compile(rf"\b{re.escape(prefix)}(\d+)\b")
    hi = 0
    for sub in ("data", "records", "media"):
        base = scan_root / sub
        if not base.exists():
            continue
        for fp in base.rglob("*"):
            if not fp.is_file():
                continue
            for m in pat.finditer(fp.name):
                hi = max(hi, int(m.group(1)))
            if fp.suffix.lower() in (".json", ".csv", ".md") and fp.stat().st_size < 2_000_000:
                try:
                    txt = fp.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for m in pat.finditer(txt):
                    hi = max(hi, int(m.group(1)))
    return hi


def cmd_reserve(args: argparse.Namespace) -> int:
    prefix = args.prefix.strip().upper()
    if not re.match(r"^[A-Z]{1,6}$", prefix):
        print(f"Invalid prefix {prefix!r}: use 1-6 ASCII letters.", file=sys.stderr)
        return 2
    if args.count < 1:
        print("Count must be >= 1.", file=sys.stderr)
        return 2

    d = coord_dir()
    p = d / "reservations.json"
    with file_lock(d / "reservations.lock"):
        res_list: list[dict[str, Any]] = read_json(p, [])
        hi = _scan_existing_prefix_max(prefix, Path.cwd())
        for r in res_list:
            if r.get("prefix") == prefix and r.get("status") != "released":
                hi = max(hi, int(r.get("end", 0)))
        start = hi + 1
        end = start + args.count - 1
        rid = f"R{len(res_list) + 1:03d}"
        entry = {
            "id": rid,
            "prefix": prefix,
            "start": start,
            "end": end,
            "who": args.who or os.environ.get("USER", "agent"),
            "branch": current_branch(),
            "note": args.note or "",
            "status": "active",
            "created_at": now_iso(),
        }
        res_list.append(entry)
        write_json(p, res_list)
    rng = f"{prefix}{start}" if start == end else f"{prefix}{start}..{prefix}{end}"
    print(f"Reserved [{rid}] {rng} for {entry['who']} ({entry['note']})")
    return 0


def cmd_release_reservation(args: argparse.Namespace) -> int:
    d = coord_dir()
    p = d / "reservations.json"
    with file_lock(d / "reservations.lock"):
        res_list: list[dict[str, Any]] = read_json(p, [])
        for r in res_list:
            if r.get("id") == args.reservation_id:
                r["status"] = "released"
                r["released_at"] = now_iso()
                write_json(p, res_list)
                print(f"Released [{args.reservation_id}] {r['prefix']}{r['start']}..{r['prefix']}{r['end']}")
                return 0
    print(f"Reservation {args.reservation_id} not found.", file=sys.stderr)
    return 1


# ---------------------------------------------------------------------------
# Per-Site Turn-Taking & Shared Circuit Breaker
# ---------------------------------------------------------------------------
def cmd_turn(args: argparse.Namespace) -> int:
    turns_dir = coord_dir() / "research-log" / "turns"
    if args.turn_cmd == "list":
        rows = read_site_turns()
        if not rows:
            print("(no site turn records yet)")
            return 0
        for r in rows:
            print(f"- {r['site']}: {r['status']}")
        return 0

    site = sanitize_site(args.site)
    fp = turns_dir / f"{site}.json"
    lck = turns_dir / f"{site}.lock"

    entry = archives.who(archives.host_of(args.site), archives.own(coord_dir()))

    if args.turn_cmd == "status":
        s = read_json(fp, None) or {}
        if entry["who"] in ("person", "letter") and not s.get("hard_lock") and not s.get("opened_by_person"):
            print(f"LOCKED ({entry['name']} is for a person: {archives.reason(entry)})")
            return 2
        if entry["who"] == "unknown" and not s.get("last") and not s.get("opened_by_person"):
            print(f"NOT CHECKED ({archives.next_step(entry, archives.host_of(args.site))})")
            return 2
        refusals = int(s.get("refusals", 0) or 0)
        until = float(s.get("until", 0) or 0)
        if refusals > 1:
            print(f"LOCKED ({refusals}x: {s.get('why', '')})")
            return 2
        if until > time.time():
            print(f"CLOSED ({int(until - time.time())}s remaining: {s.get('why', '')})")
            return 2
        print("open")
        return 0

    if args.turn_cmd == "clear":
        with file_lock(lck):
            s = read_json(fp, {"site": site})
            closed = s.get("hard_lock") or entry["who"] in ("person", "letter") and not s.get("opened_by_person")
            if closed and not args.force:
                print(
                    f"Refused to clear hard-locked site '{site}' without --force. "
                    f"Reason: {s.get('why') or archives.reason(entry)}",
                    file=sys.stderr,
                )
                return 2
            s["refusals"] = 0
            s["until"] = 0
            s["why"] = ""
            if closed:
                s["opened_by_person"] = now_iso()
            s["hard_lock"] = False
            write_json(fp, s)
        print(f"Cleared lock/cooldown for {site}")
        return 0

    if args.turn_cmd == "refused":
        with file_lock(lck):
            s = read_json(fp, {"site": site, "refusals": 0, "last": 0, "until": 0})
            s["refusals"] = int(s.get("refusals", 0) or 0) + 1
            said = " ".join((args.why or "").split())
            s["kind"] = args.kind or ""  # every tool that shows `why` also shows the kind
            s["why"] = (f"{args.kind}: {said or REFUSAL_KINDS[args.kind]}" if args.kind else said) or "blocked/rate-limited"
            s["until"] = time.time() + int(args.cooldown)
            s["last"] = time.time()
            write_json(fp, s)
        state = "LOCKED" if s["refusals"] > 1 else "CLOSED"
        print(f"{site}: {state} ({s['refusals']}x: {s['why']})")
        return 0

    if args.turn_cmd == "run":
        cmd = list(args.command)
        if cmd and (cmd[0] == "--gap" and len(cmd) > 1 or cmd[0].startswith("--gap=")):  # argparse leaves it here when it stands after the site
            given = cmd.pop(0).partition("=")[2] or cmd.pop(0)
            if not re.fullmatch(r"\d+(\.\d+)?", given):
                print(f"--gap needs a number of seconds, not {given!r}", file=sys.stderr)
                return 2
            args.gap = float(given)
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            print("Provide a command after `--` to run.", file=sys.stderr)
            return 2
        with file_lock(lck):
            s = read_json(fp, {"site": site, "refusals": 0, "last": 0, "until": 0})
            now = time.time()
            if int(s.get("refusals", 0) or 0) > 1:
                print(f"BLOCKED: {site} is LOCKED ({s.get('why', '')})", file=sys.stderr)
                return 2
            if float(s.get("until", 0) or 0) > now:
                rem = int(float(s["until"]) - now)
                print(f"BLOCKED: {site} is CLOSED for {rem}s ({s.get('why', '')})", file=sys.stderr)
                return 2
            stop, note = archives.stopped(archives.host_of(args.site), cmd, coord_dir())
            if note:
                print(f"NOTE: {note}", file=sys.stderr)
            if stop:
                print(f"BLOCKED: {stop}", file=sys.stderr)
                return 2
            wait_s = (float(s.get("last", 0) or 0) + max(float(args.gap), float(entry.get("gap", 0)))) - now
            if wait_s > 0:
                time.sleep(wait_s)
            proc = subprocess.run(cmd)
            s["last"] = time.time()
            write_json(fp, s)
        return proc.returncode

    return 2


# ---------------------------------------------------------------------------
# Research Log (seen / search / read / recent) — Positive Controls Enforced!
# ---------------------------------------------------------------------------
def result_words(row: dict[str, Any]) -> str:
    """The result of a logged search. A refused search must never look like `none` in a list."""
    if row.get("result") == "unfinished":
        return "UNFINISHED (so this is no \"not found\")"
    if row.get("result") != "refused":
        return str(row.get("result", ""))
    kind = row.get("kind") or "no kind given"
    return f"REFUSED ({kind}: {refusals.KINDS.get(kind, 'the search was stopped')}; no answer, so this is no \"not found\")"


def not_covered(row: dict[str, Any]) -> str:
    """What a logged search could not cover, such as a lost volume. Nothing when nobody said it, or when somebody said that there is no gap."""
    missing = str(row.get("missing", ""))
    return "" if missing.casefold().strip(" .") in ("none", "nothing", "no", "no gap") else missing


def gap_words(row: dict[str, Any]) -> str:
    """The same for a list. "Not found" must never look wider than the search was."""
    label = "LEFT TO SEARCH" if row.get("result") == "unfinished" else "NOT COVERED"
    return f" [{label}: {not_covered(row)}]" if not_covered(row) else ""


def last_search(archive: str, surname: str) -> dict[str, Any]:
    """The newest logged search for this surname in this archive, or nothing. The archive must have the same
    name in both places, and the search must name the surname: this check does not guess."""
    def plain(text: Any) -> str:
        return " ".join(str(text or "").split()).casefold()

    rows = [r for r in read_jsonl(coord_dir() / "research-log" / "searches.jsonl")
            if plain(r.get("archive")) == plain(archive) and plain(surname) in plain(f"{r.get('query')} {r.get('place')} {r.get('note')}")]
    return rows[-1] if rows else {}


def cmd_log(args: argparse.Namespace) -> int:
    log_dir = coord_dir() / "research-log"
    searches_path = log_dir / "searches.jsonl"
    pages_path = log_dir / "pages.jsonl"

    if args.log_cmd == "search":
        try:
            page = refusals.first_part(args.body_file) if args.body_file else b""
        except OSError as err:
            print(f"Cannot read --body-file: {err}", file=sys.stderr)
            return 2
        looks = refusals.name(args.status, page)  # what the answer itself looks like, if the agent kept it
        kind = (args.kind or looks) if args.result == "refused" else ""
        if args.result == "refused" and not kind:
            print(f"REFUSED: say what stopped the search: --kind {' | '.join(refusals.KINDS)}.", file=sys.stderr)
            return 2
        if args.result != "refused" and args.kind:
            print("REFUSED: --kind goes with --result refused. A search that was stopped has no other result.", file=sys.stderr)
            return 2
        if args.result in ("none", "not searchable") and looks:
            print(
                f"REFUSED: this answer looks like {refusals.KINDS[looks]}. That is no answer, so it is not `{args.result}`: "
                f"it says nothing about the family. Log it with --result refused --kind {looks}. {refusals.next_step(looks)} "
                "If the page is a real page of results, leave out --status and --body-file, and say in --note what the page shows.",
                file=sys.stderr,
            )
            return 2
        if args.result == "none" and not (args.control or "").strip():
            print(
                "REFUSED: --result none requires --control '<known match found in same archive>' "
                "to distinguish true absence from broken search filters.",
                file=sys.stderr,
            )
            return 2
        if args.result == "unfinished" and not not_covered({"missing": args.missing}):
            print("REFUSED: say what is left to search: --missing \"pages 40-52\". Then the next agent can go on there.", file=sys.stderr)
            return 2
        entry = {
            "ts": now_iso(),
            "archive": args.archive,
            "place": args.place,
            "query": args.query,
            "result": args.result,
            **({"kind": kind} if kind else {}),
            **({"status": args.status} if args.status is not None else {}),
            "control": args.control or "",
            **({"missing": " ".join(args.missing.split())} if args.missing.strip() else {}),
            "note": args.note or "",
            "branch": current_branch(),
        }
        append_jsonl(searches_path, entry)
        if kind:
            print(f"logged as refused ({kind}). This search got no answer: it is no \"not found\", and no basis for a dead end.\n{refusals.next_step(kind)}")
        elif args.result == "unfinished":
            print(f"logged as unfinished. Left to search: {not_covered(entry)}. This search says nothing about who is not there.")
        elif args.result == "none" and not_covered(entry):
            print(f"logged. This \"not found\" does not cover: {not_covered(entry)}. Nobody is ruled out there.")
        elif args.result == "none" and not args.missing.strip():
            print("logged. Nobody said if a year, a page or a volume was missing. If one was, log the search again with --missing \"1824\". If you looked and there was no gap: --missing none.")
        else:
            print("logged")
        return 0

    if args.log_cmd == "read":
        entry = {
            "ts": now_iso(),
            "register": args.register,
            "page": args.page,
            "summary": args.summary,
            "branch": current_branch(),
        }
        append_jsonl(pages_path, entry)
        print("logged")
        return 0

    if args.log_cmd == "seen":
        needles = [t.lower() for t in args.terms if t.strip()]
        s_hits = [
            r for r in read_jsonl(searches_path)
            if all(n in json.dumps(r).lower() for n in needles)
        ]
        p_hits = [
            r for r in read_jsonl(pages_path)
            if all(n in json.dumps(r).lower() for n in needles)
        ]
        print(f"Matching searches ({len(s_hits)}):")
        for r in s_hits[-15:]:
            print(f"  [{r['ts'][:10]}] {r['archive']} | {r['place']} | {r['query']} -> {result_words(r)}{gap_words(r)} {r.get('note','')}")
        print(f"Matching pages read ({len(p_hits)}):")
        for r in p_hits[-15:]:
            print(f"  [{r['ts'][:10]}] {r['register']} p.{r['page']}: {r['summary']}")
        by_person = human_desk("matching", needles) or []
        if by_person:
            print(f"On the human desk ({len(by_person)}):")
            print("\n".join(f"  {line}" for line in by_person[-15:]))
        return 0

    if args.log_cmd == "recent":
        n = args.limit
        for r in read_jsonl(searches_path)[-n:]:
            print(f"SEARCH [{r['ts'][:16]}] {r['archive']} | {r['place']} | {r['query']} -> {result_words(r)}{gap_words(r)}")
        for r in read_jsonl(pages_path)[-n:]:
            print(f"READ   [{r['ts'][:16]}] {r['register']} p.{r['page']}: {r['summary']}")
        return 0

    if args.log_cmd == "grid":
        needles = [t.lower() for t in args.terms if t.strip()]
        grid = read_grid(read_jsonl(pages_path), read_jsonl(searches_path), needles)
        if args.json:
            print(json.dumps(grid, indent=2, ensure_ascii=False))
            return 0
        print(f"Registers with pages that somebody read ({len(grid['registers'])}):")
        for row in grid["registers"]:
            gaps = f"  NOT READ between them: {row['gaps']}" if row["gaps"] else ""
            print(f"  {row['register']}: {row['count']} page(s): {row['pages']}{gaps}")
        print(f"Searches by archive and place ({len(grid['searches'])}):")
        for row in grid["searches"]:
            counts = ", ".join(f"{n} {kind}" for kind, n in row["results"].items())
            print(f"  {row['archive']} | {row['place']}: {counts} (last {row['last']})" + (f"  NOT COVERED: {'; '.join(row['missing'])}" if row["missing"] else ""))
        print("A page that nobody logged counts as not read. A gap is a question: a register can skip numbers, and the log knows only what agents wrote down.")
        return 0

    return 2


def page_ranges(numbers: list[int]) -> str:
    """12, 13, 14, 18 as `12-14, 18`."""
    out: list[list[int]] = []
    for n in sorted(set(numbers)):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def read_grid(pages: list[dict[str, Any]], searches: list[dict[str, Any]], needles: list[str]) -> dict[str, Any]:
    """What was read and searched so far, by register and by archive and place: the base for "what is left to read"."""
    def wanted(row: dict[str, Any]) -> bool:
        return all(n in json.dumps(row, ensure_ascii=False).lower() for n in needles)

    by_register: dict[str, list[str]] = {}
    for row in filter(wanted, pages):
        by_register.setdefault(" ".join(str(row.get("register", "")).split()), []).append(str(row.get("page", "")).strip())
    registers = []
    for register, read in sorted(by_register.items(), key=lambda item: item[0].casefold()):
        numbers = {int(p) for p in read if re.fullmatch(r"[0-9]{1,9}", p)}  # a page number, not a sign that only looks like one
        other = sorted({p for p in read if p and not re.fullmatch(r"[0-9]{1,9}", p)})
        missing = max(numbers) - min(numbers) + 1 - len(numbers) if numbers else 0  # count first: page 1 and image 4000123 are no list to build
        gaps = page_ranges(sorted(set(range(min(numbers), max(numbers) + 1)) - numbers)) if 0 < missing <= 500 else f"{missing:,} pages" if missing else ""
        registers.append({"register": register, "count": len(numbers) + len(other), "pages": ", ".join(filter(None, [page_ranges(sorted(numbers)), *other])), "gaps": gaps})
    by_place: dict[tuple[str, str], dict[str, Any]] = {}
    rows = list(filter(wanted, searches))
    same = lambda row: [" ".join(str(row.get(k, "")).split()).casefold() for k in ("archive", "place", "query")]  # noqa: E731
    for n, row in enumerate(rows):
        key = (" ".join(str(row.get("archive", "")).split()), " ".join(str(row.get("place", "")).split()))
        found = by_place.setdefault(key, {"archive": key[0], "place": key[1], "results": {}, "last": "", "missing": []})
        found["results"][str(row.get("result", ""))] = found["results"].get(str(row.get("result", "")), 0) + 1
        found["last"] = max(found["last"], str(row.get("ts", ""))[:10])
        gap = not_covered(row)
        if row.get("result") == "unfinished":  # what was left, until somebody finished the same search
            gap = "" if any(same(r) == same(row) and r.get("result") in ("found", "none", "not searchable") for r in rows[n + 1:]) else f"{gap} (unfinished)"
        if gap and gap not in found["missing"]:
            found["missing"].append(gap)
    return {"registers": registers, "searches": sorted(by_place.values(), key=lambda r: (r["archive"].casefold(), r["place"].casefold()))}


# ---------------------------------------------------------------------------
# Dead Ends & Shared Tactics
# ---------------------------------------------------------------------------
def cmd_dead_end(args: argparse.Namespace) -> int:
    if not (args.control or "").strip():
        print("REFUSED: dead-end requires a verified positive --control.", file=sys.stderr)
        return 2
    stopped = last_search(args.archive, args.surname)
    if stopped.get("result") == "refused":
        print(
            f"REFUSED: the last search for {args.surname} in {args.archive} was refused ({stopped.get('kind') or 'no kind given'}, {str(stopped.get('ts'))[:10]}). "
            "A search that got no answer rules nobody out. Search again when the archive answers, or give the search to a person "
            "(python3 tools/desk.py ask). Log that search, and then record the dead end.",
            file=sys.stderr,
        )
        return 2
    if stopped.get("result") == "unfinished":
        print(
            f"REFUSED: the last search for {args.surname} in {args.archive} is unfinished ({str(stopped.get('ts'))[:10]}). "
            f"Left to search: {not_covered(stopped)}. Finish it and log the result, and then record the dead end.",
            file=sys.stderr,
        )
        return 2
    d = coord_dir()
    p = d / "dead-ends.json"
    with file_lock(d / "dead-ends.lock"):
        rows: list[dict[str, Any]] = read_json(p, [])
        did = f"D{len(rows) + 1:03d}"
        rows.append(
            {
                "id": did,
                "surname": args.surname,
                "candidate": args.candidate,
                "archive": args.archive,
                "control": args.control,
                "summary": args.summary,
                "branch": current_branch(),
                "ts": now_iso(),
            }
        )
        write_json(p, rows)
    print(f"Recorded dead end [{did}] ({args.surname}: {args.candidate})")
    if not_covered(stopped):
        print(f"NOTE: the last search for {args.surname} in {args.archive} did not cover: {not_covered(stopped)}. This dead end says nothing about that part.")
    return 0


def cmd_tactic(args: argparse.Namespace) -> int:
    d = coord_dir()
    p = d / "tactics.json"
    with file_lock(d / "tactics.lock"):
        rows: list[dict[str, Any]] = read_json(p, [])
        tid = f"T{len(rows) + 1:03d}"
        rows.append(
            {
                "id": tid,
                "topic": args.topic,
                "tip": args.tip,
                "branch": current_branch(),
                "ts": now_iso(),
            }
        )
        write_json(p, rows)
    print(f"Recorded tactic [{tid}] {args.topic}")
    return 0


# ---------------------------------------------------------------------------
# Cross-Provider Blind Handwriting Verification (Strips PNG/JPEG Metadata!)
# ---------------------------------------------------------------------------
def strip_image_metadata(src: Path, dest: Path) -> None:
    raw = src.read_bytes()
    # PNG: keep only critical chunks + safe color/transparency chunks (strip tEXt/iTXt/zTXt/eXIf)
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        keep = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"sRGB", b"cHRM", b"bKGD", b"pHYs"}
        out = bytearray(raw[:8])
        pos = 8
        while pos + 8 <= len(raw):
            length = struct.unpack(">I", raw[pos : pos + 4])[0]
            ctype = raw[pos + 4 : pos + 8]
            chunk_end = pos + 12 + length
            if chunk_end > len(raw):
                break
            if ctype in keep:
                out.extend(raw[pos:chunk_end])
            pos = chunk_end
            if ctype == b"IEND":
                break
        dest.write_bytes(bytes(out))
        return

    # JPEG: strip APP1..APP15 (EXIF/XMP/IPTC) and COM comment segments while keeping image data intact
    if raw.startswith(b"\xff\xd8"):
        out = bytearray(b"\xff\xd8")
        pos = 2
        n = len(raw)
        while pos < n:
            if raw[pos] != 0xFF:
                out.extend(raw[pos:])
                break
            while pos < n and raw[pos] == 0xFF:
                pos += 1
            if pos >= n:
                break
            marker = raw[pos]
            pos += 1
            if marker == 0xDA:  # Start of Scan -> copy remainder verbatim
                out.extend(b"\xff\xda")
                out.extend(raw[pos:])
                break
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7) or marker == 0x01:
                out.extend(bytes([0xFF, marker]))
                continue
            if pos + 2 > n:
                break
            seg_len = struct.unpack(">H", raw[pos : pos + 2])[0]
            seg_end = pos + seg_len
            # Drop APP1-APP15 (0xE1..0xEF) and COM (0xFE); keep APP0 (JFIF) and all framing/tables
            if not (0xE1 <= marker <= 0xEF or marker == 0xFE):
                out.extend(bytes([0xFF, marker]))
                out.extend(raw[pos:seg_end])
            pos = seg_end
        dest.write_bytes(bytes(out))
        return

    dest.write_bytes(raw)


def cmd_blind_request(args: argparse.Namespace) -> int:
    img = Path(args.image)
    if not img.is_file():
        print(f"Image not found: {img}", file=sys.stderr)
        return 1
    d = coord_dir()
    p = d / "blind.json"
    with file_lock(d / "blind.lock"):
        rows: list[dict[str, Any]] = read_json(p, [])
        bid = f"B{len(rows) + 1:03d}"
        rows.append(
            {
                "id": bid,
                "source_id": args.source_id,
                "image": str(img),
                "question": args.question,
                "who": args.who or os.environ.get("USER", "agent"),
                "status": "pending",
                "created_at": now_iso(),
            }
        )
        write_json(p, rows)
    print(f"Queued blind review [{bid}] for {args.source_id}: {args.question}")
    return 0


def cmd_blind_prep(args: argparse.Namespace) -> int:
    d = coord_dir()
    rows: list[dict[str, Any]] = read_json(d / "blind.json", [])
    target = next((r for r in rows if r.get("id") == args.blind_id), None)
    if not target:
        print(f"Blind review {args.blind_id} not found.", file=sys.stderr)
        return 1
    src = Path(target["image"])
    if not src.is_file():
        print(f"Source image missing: {src}", file=sys.stderr)
        return 1
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower() or ".png"
    neutral = out_dir / f"01{ext}"
    strip_image_metadata(src, neutral)
    key_data = {
        "blind_id": args.blind_id,
        "neutral_file": neutral.name,
        "original_source_id": target["source_id"],
        "original_image": target["image"],
        "question": target["question"],
    }
    if args.key:
        kp = Path(args.key).expanduser().resolve()
        write_json(kp, key_data)
    print(
        f"Prepared neutral metadata-stripped scan at {neutral}. "
        "Ask a reviewer from a DIFFERENT AI provider to transcribe it with zero hints. "
        "If the two readings agree, the risk is lower, and the word is still not settled."
    )
    return 0


def cmd_blind_resolve(args: argparse.Namespace) -> int:
    d = coord_dir()
    p = d / "blind.json"
    with file_lock(d / "blind.lock"):
        rows: list[dict[str, Any]] = read_json(p, [])
        for r in rows:
            if r.get("id") == args.blind_id:
                r["status"] = "resolved"
                r["reviewer"] = args.reviewer
                r["verdict"] = args.verdict
                r["notes"] = args.notes or ""
                r["resolved_at"] = now_iso()
                write_json(p, rows)
                print(f"Recorded [{args.blind_id}] -> {args.verdict} (second reader: {args.reviewer})")
                # Two readers can share one error, so no verdict of a second AI reader settles a word.
                print({
                    "agreed": "Two readers that agree lower the risk. They do not settle the word: grade the link \"probable\" at most. "
                              "A person settles it (python3 tools/coord.py uncertain add ...), or a second record that says the same.",
                    "disagreed": "The readers disagree, so the word is open. Give it to a person: python3 tools/coord.py uncertain add ... --readings \"A|B\"",
                }.get(args.verdict, "Nothing is settled. Give the word to a person (python3 tools/coord.py uncertain add ...), or look for a second record."))
                return 0
    print(f"Blind review {args.blind_id} not found.", file=sys.stderr)
    return 1


# ---------------------------------------------------------------------------
# Pre-Merge Integrity & Privacy Leak Gate (`coord.py check`)
# ---------------------------------------------------------------------------
def is_valid_image_bytes(header: bytes) -> bool:
    return (
        header.startswith(b"\xff\xd8\xff")
        or header.startswith(b"\x89PNG\r\n\x1a\n")
        or header.startswith((b"GIF87a", b"GIF89a"))
        or (header.startswith(b"RIFF") and header[8:12] == b"WEBP")
        or header.startswith((b"II*\x00", b"MM\x00*"))
    )


def _exif_has_location(tiff: bytes) -> bool:
    """True when an EXIF block holds a latitude that is not empty. Many cameras write an empty one."""
    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    if order is None or len(tiff) < 8:
        return False

    def fields(offset: int) -> dict[int, bytes]:
        count = struct.unpack_from(order + "H", tiff, offset)[0]
        rows = (offset + 2 + 12 * i for i in range(count))
        return {struct.unpack_from(order + "H", tiff, at)[0]: tiff[at + 8 : at + 12] for at in rows if at + 12 <= len(tiff)}

    def number(raw: bytes) -> int:
        return struct.unpack(order + "I", raw)[0]

    try:
        gps = fields(number(tiff[4:8])).get(0x8825)
        latitude = fields(number(gps)).get(2) if gps else None
        if latitude is None:
            return False
        at = number(latitude)
        return any(struct.unpack_from(order + "6I", tiff, at)[::2])  # degrees, minutes, seconds
    except struct.error:
        return False


def image_has_location(raw: bytes) -> bool:
    """True when a JPEG, PNG, WebP or TIFF says where it was taken (EXIF or XMP)."""
    blocks: list[bytes] = []
    if raw.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 4 <= len(raw) and raw[pos] == 0xFF and raw[pos + 1] not in (0xDA, 0xD9):
            if raw[pos + 1] == 0xFF:  # a fill byte before the marker
                pos += 1
                continue
            length = struct.unpack_from(">H", raw, pos + 2)[0]
            if raw[pos + 1] == 0xE1:
                blocks.append(raw[pos + 4 : pos + 2 + length])
            pos += 2 + length
    elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
        pos = 8
        while pos + 8 <= len(raw):
            length, kind = struct.unpack_from(">I4s", raw, pos)
            if kind in (b"eXIf", b"iTXt"):
                blocks.append(raw[pos + 8 : pos + 8 + length])
            pos += 12 + length
    elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        pos = 12
        while pos + 8 <= len(raw):
            kind, length = struct.unpack_from("<4sI", raw, pos)
            if kind in (b"EXIF", b"XMP "):
                blocks.append(raw[pos + 8 : pos + 8 + length])
            pos += 8 + length + length % 2
    elif raw[:4] in (b"II*\x00", b"MM\x00*"):
        blocks.append(raw)
    return any(_exif_has_location(b.removeprefix(b"Exif\x00\x00")) or re.search(rb"GPSLatitude\s*(?:=\s*[\"']|>)\s*\d", b) for b in blocks)


def scan_files_for_issues(repo_root: Path, located: list[str] | None = None) -> list[str]:
    """Errors in the files of the repository. Images with a GPS location are added to `located`."""
    errors: list[str] = []
    # 1. Tracked text files via git ls-files (or walk if outside git)
    # -z: without it, Git puts names such as José.jpg in quotes with escape codes, and the file is not found.
    try:
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=repo_root, capture_output=True, check=False).stdout
    except OSError:
        tracked = b""
    if tracked:
        files = [repo_root / os.fsdecode(rel) for rel in tracked.split(b"\0") if rel]
    else:
        files = [p for p in repo_root.rglob("*") if p.is_file() and ".git" not in p.parts]

    for fp in files:
        if not fp.is_file() or fp.is_symlink():
            continue
        rel = str(fp.relative_to(repo_root)).encode("utf-8", "backslashreplace").decode("utf-8")
        ext = fp.suffix.lower().removesuffix("_original")  # exiftool keeps the untouched photo as FILE.jpg_original

        # Magic-byte validation for image assets
        if ext in IMAGE_EXTENSIONS:
            try:
                raw = fp.read_bytes()
            except OSError:
                continue
            head = raw[:16]
            if not is_valid_image_bytes(head):
                errors.append(f"INVALID IMAGE MAGIC BYTES: {rel} (starts with {head[:12]!r})")
            elif located is not None and image_has_location(raw):
                located.append(rel)
            continue

        # Text scan for conflict markers and accidental secret/path leaks
        if fp.stat().st_size > 2_000_000:
            continue
        try:
            raw = fp.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8", errors="replace")

        for idx, line in enumerate(text.splitlines(), 1):
            if line.startswith(("<<<<<<< ", ">>>>>>> ")) or line == "=======":
                if not rel.endswith(("coord.py", "test_coord.py", "test_public_hygiene.py", "PRIVACY_AND_ZERO_LEAKS.md")):
                    errors.append(f"GIT CONFLICT MARKER: {rel}:{idx}")
            # Skip documentation/test files that intentionally illustrate leak patterns
            if rel.endswith(("coord.py", "test_coord.py", "test_public_hygiene.py", "PRIVACY_AND_ZERO_LEAKS.md")):
                continue
            for label, pat in LEAK_PATTERNS:
                if pat.search(line):
                    errors.append(f"LEAK ({label}): {rel}:{idx}")
    return errors


def living_people(repo_root: Path) -> list[str]:
    """Names of living people in the files that Git tracks (living.py), with each name hidden. With no list it says one line.
    A list that cannot be read is an error, not silence."""
    if not (Path(__file__).resolve().parent / "living.py").is_file():
        return []
    try:
        import living
        errors, notes = living.check(repo_root, coord_dir())
    except (ValueError, OSError) as err:
        return [f"LIVING PEOPLE: {err}"]
    for note in notes:
        print(f"NOTE: {note}")
    return errors


def cmd_check(args: argparse.Namespace) -> int:
    repo_root = Path(args.root).expanduser().resolve() if args.root else Path.cwd().resolve()
    branch = current_branch(repo_root)
    errors: list[str] = []

    if args.strict_branch and branch in ("main", "master"):
        errors.append(f"Running on protected branch '{branch}'; switch to a dedicated worktree/branch.")

    located: list[str] = []
    errors.extend(scan_files_for_issues(repo_root, located))
    errors.extend(living_people(repo_root))

    if located:
        print(f"WARNING: {len(located)} image(s) say where they were taken. A photo can give away the home of a living person:")
        for rel in located[:20]:
            print(f"  {rel}")
        if len(located) > 20:
            print(f"  … and {len(located) - 20} more")
        print("  To remove only the location, for example: exiftool -overwrite_original -gps:all= '-xmp:gps*=' FILE")
    print(f"Check summary on branch '{branch}': {len(errors)} error(s)")
    for e in errors:
        print(f"  ERROR: {e}")
    return 1 if errors else 0


# ---------------------------------------------------------------------------
# Status, Where & Snapshot
# ---------------------------------------------------------------------------
def cmd_where(_: argparse.Namespace) -> int:
    print(coord_dir())
    return 0


def human_desk(what: str, *args: Any) -> Any:
    """Ask desk.py, if it is beside this file. A problem with the desk must not stop the rest of the coordinator."""
    if not (Path(__file__).resolve().parent / "desk.py").is_file():
        return None
    try:
        import desk
        return getattr(desk, what)(*args)
    except (Exception, SystemExit) as err:
        print(f"WARNING   : the human desk cannot be read: {err}", file=sys.stderr)
        return None


def cmd_status(_: argparse.Namespace) -> int:
    d = coord_dir()
    branch = current_branch()
    claims = [c for c in read_json(d / "claims.json", []) if c.get("status") == "active"]
    res = [r for r in read_json(d / "reservations.json", []) if r.get("status") != "released"]
    blinds = [b for b in read_json(d / "blind.json", []) if b.get("status") == "pending"]
    uncertain = [u for u in read_json(d / "uncertain-handwriting.json", []) if isinstance(u, dict) and u.get("status", "open") == "open"]
    deads = read_json(d / "dead-ends.json", [])
    tactics = read_json(d / "tactics.json", [])
    turns = read_site_turns()
    searches = read_jsonl(d / "research-log" / "searches.jsonl")
    pages = read_jsonl(d / "research-log" / "pages.jsonl")

    print(f"Coord dir : {d}")
    print(f"Branch    : {branch}")
    if branch in ("main", "master"):
        print("WARNING   : You are on main. Use a dedicated worktree/branch for research edits.")
    print(f"\nActive claims ({len(claims)}):")
    for c in claims:
        ppl = ",".join(f"#{x}" for x in c.get("people", []))
        print(f"  - [{c['id']}] {c['scope']} ({c['who']} @ {c['branch']}) {ppl}")
    print(f"\nActive ID reservations ({len(res)}):")
    for r in res:
        print(f"  - [{r['id']}] {r['prefix']}{r['start']}..{r['prefix']}{r['end']} ({r['who']}) — {r['note']}")
    print(f"\nPending blind reviews ({len(blinds)}):")
    for b in blinds:
        print(f"  - [{b['id']}] {b['source_id']} ({b['image']}): {b['question']}")
    print(f"\nPending human handwriting checks ({len(uncertain)}):")
    for u in uncertain:
        cands = " | ".join(u.get("readings") or [])
        print(f"  - [{u['id']}] {u['source_id']} ({u['path']}): {u['line']} [candidates: {cands}]")
    on_desk = human_desk("summary")
    if on_desk:
        print(f"\nHuman desk: {on_desk['person']} for the person | {on_desk['agents']} new from the person")
        if on_desk["agents"]:
            print("  Read them now: python3 tools/desk.py inbox")
    print(f"\nVerified dead ends: {len(deads)} | Shared tactics: {len(tactics)}")
    print(f"Research log      : {len(searches)} searches, {len(pages)} pages read")
    print(f"\nSite turns / circuit breakers ({len(turns)}):")
    for t in turns:
        print(f"  - {t['site']}: {t['status']}")
    return 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    d = coord_dir()
    claims = [c for c in read_json(d / "claims.json", []) if c.get("status") == "active"]
    res = [r for r in read_json(d / "reservations.json", []) if r.get("status") != "released"]
    blinds = [b for b in read_json(d / "blind.json", []) if b.get("status") == "pending"]
    uncertain = [u for u in read_json(d / "uncertain-handwriting.json", []) if isinstance(u, dict) and u.get("status", "open") == "open"]
    deads = read_json(d / "dead-ends.json", [])
    tactics = read_json(d / "tactics.json", [])
    turns = read_site_turns()
    searches = read_jsonl(d / "research-log" / "searches.jsonl")
    pages = read_jsonl(d / "research-log" / "pages.jsonl")

    lines = [
        f"_Last snapshot: {now_iso()} · {len(searches)} logged searches · {len(pages)} logged pages_",
        "",
        "### Active Claims",
        "",
    ]
    if claims:
        lines += ["| ID | Scope | Owner / Branch | People |", "| --- | --- | --- | --- |"]
        for c in claims:
            ppl = ", ".join(f"#{x}" for x in c.get("people", [])) or "—"
            lines.append(f"| `{c['id']}` | {c['scope']} | `{c['who']}` (`{c['branch']}`) | {ppl} |")
    else:
        lines.append("- _(None active)_")

    lines += ["", "### Reserved Source/Scan IDs", ""]
    if res:
        for r in res:
            lines.append(f"- `{r['id']}`: `{r['prefix']}{r['start']}–{r['prefix']}{r['end']}` ({r['who']}) — {r['note']}")
    else:
        lines.append("- _(None active)_")

    lines += ["", "### Pending Cross-Provider Blind Reviews", ""]
    if blinds:
        for b in blinds:
            lines.append(f"- `{b['id']}` (`{b['source_id']}`): {b['question']}")
    else:
        lines.append("- _(None pending)_")

    lines += ["", "### Pending Human Handwriting Verifications", ""]
    if uncertain:
        for u in uncertain:
            cands = " | ".join(u.get("readings") or [])
            lines.append(f"- `{u['id']}` (`{u['source_id']}`): `{u['line']}` _(candidates: {cands})_")
    else:
        lines.append("- _(None pending)_")

    on_desk = human_desk("summary")
    if on_desk:
        lines += ["", "### Human Desk", "", f"- {on_desk['person']} for the person · {on_desk['agents']} new from the person (`python3 tools/desk.py inbox`)"]

    lines += ["", "### Site Turn & Circuit-Breaker Status", ""]
    for t in turns:
        lines.append(f"- `{t['site']}`: {t['status']}")

    lines += ["", "### Recently Logged Verified Dead Ends (with Control)", ""]
    for de in deads[-10:]:
        lines.append(f"- `{de['id']}` ({de['surname']} — {de['candidate']}): {de['summary']} _(control: {de['control']})_")
    if not deads:
        lines.append("- _(None logged)_")

    lines += ["", "### Shared Tactics Queue", ""]
    for tc in tactics[-15:]:
        lines.append(f"- `{tc['id']}` **{tc['topic']}**: {tc['tip']}")
    if not tactics:
        lines.append("- _(None logged)_")

    block = "<!-- COORD:START -->\n" + "\n".join(lines) + "\n<!-- COORD:END -->"
    out_path = Path(args.out)
    if out_path.exists():
        existing = out_path.read_text(encoding="utf-8")
        if "<!-- COORD:START -->" in existing and "<!-- COORD:END -->" in existing:
            updated = re.sub(r"<!-- COORD:START -->.*?<!-- COORD:END -->", block, existing, flags=re.S)
            out_path.write_text(updated, encoding="utf-8")
        else:
            out_path.write_text(existing.rstrip() + "\n\n" + block + "\n", encoding="utf-8")
    else:
        out_path.write_text("# Shared Genealogy Research Board\n\n" + block + "\n", encoding="utf-8")
    print(f"Updated snapshot in {out_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="coord.py", description="Multi-agent genealogy research coordinator.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("where", help="Print shared coordination directory path")
    sub.add_parser("status", help="Show active claims, reservations, blind reviews, and site locks")

    a = sub.add_parser("claim", help="Claim a research line or ancestor scope")
    a.add_argument("scope")
    a.add_argument("--people", default="")
    a.add_argument("--who", default="")
    a.add_argument("--note", default="")

    a = sub.add_parser("release", help="Release an active claim")
    a.add_argument("claim_id")
    a.add_argument("--status", default="done", choices=["done", "paused", "dropped"])
    a.add_argument("--note", default="")

    a = sub.add_parser("reserve", help="Atomically reserve collision-free source/scan IDs")
    a.add_argument("prefix")
    a.add_argument("count", type=int)
    a.add_argument("--who", default="")
    a.add_argument("--note", default="")

    a = sub.add_parser("release-reservation", help="Release a source/scan ID reservation")
    a.add_argument("reservation_id")

    sub.add_parser("who", help="Who may search this archive: a program, or only a person? (archives.py)")

    # turn
    t = sub.add_parser("turn", help="Per-host turn-taking and shared circuit breaker")
    tsub = t.add_subparsers(dest="turn_cmd", required=True)
    tsub.add_parser("list")
    ts = tsub.add_parser("status")
    ts.add_argument("site")
    tc = tsub.add_parser("clear")
    tc.add_argument("site")
    tc.add_argument("--force", action="store_true", help="Required to clear a hard-locked site")
    tr = tsub.add_parser("refused")
    tr.add_argument("site")
    tr.add_argument("--kind", choices=list(refusals.KINDS), help="what stopped you: " + "; ".join(f"{k} = {v}" for k, v in refusals.KINDS.items()))
    tr.add_argument("--why", default="", help="what you saw, in your own words")
    tr.add_argument("--cooldown", type=int, default=COOLDOWN_SECONDS)
    trun = tsub.add_parser("run")
    trun.add_argument("site")
    trun.add_argument("--gap", type=float, default=5.0)
    trun.add_argument("command", nargs=argparse.REMAINDER)

    # log
    lg = sub.add_parser("log", help="Shared search and read-page log")
    lsub = lg.add_subparsers(dest="log_cmd", required=True)
    ls = lsub.add_parser("search")
    ls.add_argument("archive")
    ls.add_argument("place")
    ls.add_argument("query")
    ls.add_argument("--result", required=True, choices=["found", "none", "not searchable", "refused", "unfinished"],
                    help="refused: the search was stopped and got no answer. That is never `none`. unfinished: you stopped before the end; say with --missing what is left")
    ls.add_argument("--kind", choices=list(refusals.KINDS), help="with --result refused, what stopped the search: " + "; ".join(f"{k} = {v}" for k, v in refusals.KINDS.items()))
    ls.add_argument("--status", type=int, help="the HTTP status of the answer, if you know it; a refusal cannot be logged as `none`")
    ls.add_argument("--body-file", default="", help="the page that came back, if you saved it; its first part is checked for the marks of a refusal")
    ls.add_argument("--control", default="", help="with --result none: a known name that the same search does find")
    ls.add_argument("--missing", default="", help="what this search could not cover, because it is lost, closed or not online: \"1824\" or \"pages 40-52\". Or: none, when you looked and there is no gap")
    ls.add_argument("--note", default="")
    lr = lsub.add_parser("read")
    lr.add_argument("register")
    lr.add_argument("page")
    lr.add_argument("summary")
    ln = lsub.add_parser("seen")
    ln.add_argument("terms", nargs="+")
    lrec = lsub.add_parser("recent")
    lrec.add_argument("--limit", type=int, default=15)
    lgrid = lsub.add_parser("grid", help="which pages of each register were read, the gaps between them, and the searches by archive and place")
    lgrid.add_argument("terms", nargs="*", help="only what holds these words, such as a parish or a year")
    lgrid.add_argument("--json", action="store_true")

    # dead-end & tactic
    de = sub.add_parser("dead-end", help="Log a permanently ruled-out namesake (requires --control; a refused search is no basis for it)")
    de.add_argument("surname")
    de.add_argument("candidate")
    de.add_argument("--archive", required=True)
    de.add_argument("--control", required=True)
    de.add_argument("--summary", required=True)

    tc2 = sub.add_parser("tactic", help="Share a newly discovered archive tactic")
    tc2.add_argument("topic")
    tc2.add_argument("tip")

    # blind reviews
    br = sub.add_parser("blind-request", help="Queue a hard-to-read scan for cross-provider blind review")
    br.add_argument("source_id")
    br.add_argument("image")
    br.add_argument("--question", required=True)
    br.add_argument("--who", default="")

    bp = sub.add_parser("blind-prep", help="Strip image metadata & copy into a neutral review folder")
    bp.add_argument("blind_id")
    bp.add_argument("out_dir")
    bp.add_argument("--key", default="")

    bv = sub.add_parser("blind-resolve", help="Record an independent reviewer's blind verdict")
    bv.add_argument("blind_id")
    bv.add_argument("--reviewer", required=True)
    bv.add_argument("--verdict", required=True, choices=["agreed", "disagreed", "inconclusive"])
    bv.add_argument("--notes", default="")

    # check & snapshot
    ck = sub.add_parser("check", help="Run pre-merge integrity, image magic-byte, and privacy leak checks")
    ck.add_argument("--strict-branch", action="store_true")
    ck.add_argument("--root", default="")

    sn = sub.add_parser("snapshot", help="Write live board markdown into RESEARCH_BOARD.md markers")
    sn.add_argument("--out", default="RESEARCH_BOARD.md")

    sub.add_parser("desk", help="The human desk: searches and handwriting for a person (ask, inbox, open, demo, sites, ...)")
    sub.add_parser("disk", help="Free space, worktrees, and old downloads: what to keep and what may go (it deletes nothing)")
    sub.add_parser("living", help="Who counts as living, the private list of their names, and a scan of what goes out (rule, add, from-tree, scan, canary)")
    sub.add_parser("text", help="Check a pasted text or an email for a line that was written for an AI agent (text_check.py)")
    sub.add_parser("reading", help="Test a reader on your settled words, and two reading rules (set, sheet, score, qualify, runs, order, changes)")
    sub.add_parser("claim-list", help="Each claim with the words of its source, and a check that the words are in the transcript (claims.py; `claim` is another thing)")
    sub.add_parser("same-person", help="Is this the same person? A score by rules, with a middle answer for a person (same_person.py)")
    sub.add_parser("run", help="A run without a person: limits, a reason for every stop, a switch for the person, and a hand-over (run.py)")
    sub.add_parser("uncertain", help="Word-level uncertain-handwriting human verification queue (add, page, list, sheet, resolve, cite)")

    return p


# Commands that are a tool of their own: `coord.py NAME ...` runs that script with the rest of the line.
FORWARD = {"uncertain": "handwriting_queue.py", "desk": "desk.py", "disk": "disk_hygiene.py", "living": "living.py", "text": "text_check.py", "reading": "reading.py",
           "claim-list": "claims.py", "same-person": "same_person.py", "run": "run.py"}


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] in FORWARD:
        script = ROOT / "tools" / FORWARD[raw[0]]
        if not script.exists():
            print(f"Missing script: {script}", file=sys.stderr)
            return 1
        return subprocess.run([sys.executable, str(script), *raw[1:]], check=False).returncode
    if raw and raw[0] == "who":
        return archives.command(raw[1:], coord_dir())
    parser = build_parser()
    args = parser.parse_args(raw)
    handlers = {
        "where": cmd_where,
        "status": cmd_status,
        "claim": cmd_claim,
        "release": cmd_release,
        "reserve": cmd_reserve,
        "release-reservation": cmd_release_reservation,
        "turn": cmd_turn,
        "log": cmd_log,
        "dead-end": cmd_dead_end,
        "tactic": cmd_tactic,
        "blind-request": cmd_blind_request,
        "blind-prep": cmd_blind_prep,
        "blind-resolve": cmd_blind_resolve,
        "check": cmd_check,
        "snapshot": cmd_snapshot,
    }
    return handlers[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
