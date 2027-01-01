#!/usr/bin/env python3
"""A list of claims, each with the words of its source (stdlib Python 3.10+).

A claim is one sentence that the research holds to be true: "Ole Solheim is the father of Lars Solheim."
This list keeps each claim with the exact words of the page that carry it, and it checks that those words are
really in the transcript that the claim names. A sentence that an agent wrote from memory then does not pass
as a sentence from a record. (`coord.py claim` is another thing: it says who works on which line.)

  python3 tools/claims.py add "Kari Larsdatter is the mother of Lars Solheim." --kind parent --generation 2 --source DOC1 \\
      --quote "Lars, son of Ole Solheim and Kari Larsdatter" --text transcripts/DOC1.txt --origin "Baptism register 1870, entry 14"
  python3 tools/claims.py add --to K001 --source DOC2 --quote "..." --text ... --origin "..."   one more source
  python3 tools/claims.py add ... --place media/Scans/DOC1.pdf page=14 label="fol. 7v" box=0.12,0.40,0.55,0.06   where it stands in the scan
  python3 tools/claims.py check [K001] [--full] [--json]    are the words in the text? (1: a quote is not there)
  python3 tools/claims.py set K001 proved                   or: refuted --why "...", or: open --why "..."
  python3 tools/claims.py review K001 --reviewer NAME --kind ai --verdict agreed
  python3 tools/claims.py summary [--json]                  per generation, and the open claims nearest to the start person

`check` gives one of four answers for each source:
  quote found        the words are in the text
  quote not found    they are not: copy them from the page again, or refute the claim
  no text to check   the claim names no transcript, or the file is not in this folder
  unsure word        the quote has a mark ([?Kampen], [Miller|Muller], [illegible]): a person reads the word first

How it compares: spaces, line breaks and capital letters do not count. Every other sign counts: a comma, an
accent, a hyphen. The quote is one run of words. It cannot jump over words with "...". The rules:
  - No quote, no claim. A quote that is not in the text that you name is refused.
  - A claim is `open`, `proved` or `refuted`. `proved` needs a quote that was found.
  - An origin is the record that a source goes back to. An index, a copy, a transcript and a second reading of
    one register entry have one origin, and they count once. A parent link needs two different origins, or
    your reason why one is enough (--one-origin-because "..."). Did one person give the same detail to two records,
    such as a death certificate and an obituary? Then that person is the origin of both.
  - A refuted claim stays in the list with its reason. It stops the next agent from proving the same wrong thing.
  - A review says who looked. It never changes the state, whoever the reviewer is.

Where it stands in the scan: --place names an image or a PDF in the project, its page (from 1, when the file has more
than one) and a box: x, y, width and height from 0 to 1, from the top left corner of the upright page. The list keeps the
SHA-256 of the file. When the file changes, `check` says so, and the box means nothing until somebody finds the place again.
An entry that runs over two pages gets --place twice. It is still one source and one origin. (The format: scan_place.py.)

It finds words and not meaning: it cannot know if the words say what the claim says, or if the transcript is right.
It compares the names of origins as you wrote them, so two names for one record count as two: read the list that
`set` prints. The list is `claim-list.jsonl` in the shared coordinator folder, one claim in one line. No command deletes one.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coord  # noqa: E402
import scan_place  # noqa: E402
from handwriting_queue import UNCERTAIN_TOKEN_RE as UNSURE_MARK  # noqa: E402

LIST = "claim-list.jsonl"
KINDS = ("parent", "birth", "marriage", "death", "residence", "other")
STATES = ("open", "proved", "refuted")
FOUND, NOT_FOUND, NO_TEXT, UNSURE = "quote found", "quote not found", "no text to check", "unsure word"
NAMES_A_PARENT = re.compile(r"\b(?:father|mother|parents?|son|daughter|child) of\b", re.I)

Claim = dict[str, Any]


class Refused(Exception):
    """What the tool does not do. The message says what to do next."""


def plain(text: str) -> str:
    """The text as the check compares it: one form for each sign, small letters, one space between words."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def find(quote: str, text: str, marks: list[bool] | None = None) -> int | None:
    """The line of the text where the quote begins, or nothing. A quote does not begin or end inside a word.
    `marks` gets True when the words stand in an unsure mark of the text itself: "Kampen" is in "[?Kampen]", and nobody has read it."""
    want = plain(quote)
    words = [(word, number) for number, line in enumerate(text.splitlines(), 1) for word in plain(line).split()]
    flat = " ".join(word for word, _ in words)
    edges = ("(?<!\\w)" if want[:1].isalnum() else "", "(?!\\w)" if want[-1:].isalnum() else "")
    hits = list(re.finditer(edges[0] + re.escape(want) + edges[1], flat)) if want else []
    unsure = [m.span() for m in UNSURE_MARK.finditer(flat)]
    touches = [any(hit.start() < end and begin < hit.end() for begin, end in unsure) for hit in hits]
    if marks is not None and hits:
        marks.append(all(touches))  # the same words in a place that somebody could read count as read
    hit = next((h for h, t in zip(hits, touches) if not t), hits[0] if hits else None)
    return words[flat.count(" ", 0, hit.start())][1] if hit else None


def project() -> Path:
    """The top folder of the research. The claims name their transcripts from here."""
    rc, out = coord.git_out("rev-parse", "--show-toplevel")
    return (Path(out) if rc == 0 and out else Path.cwd()).resolve()


def look(source: dict[str, str], root: Path) -> tuple[str, str]:
    """(answer, where) for one source of a claim."""
    name = source.get("text", "")
    path = root / name
    if not name or Path(name).is_absolute() or ".." in Path(name).parts or not path.is_file():
        return NO_TEXT, f"{name} is not in this folder (another worktree can have it)" if name else "the claim names no transcript"
    marks: list[bool] = []
    line = find(source["quote"], path.read_text(encoding="utf-8", errors="replace"), marks)
    if line is None:
        return NOT_FOUND, name
    return (UNSURE if UNSURE_MARK.search(source["quote"]) or any(marks) else FOUND), f"{name}:{line}"


def load() -> tuple[list[Claim], list[int]]:
    """The claims, and the numbers of the lines that cannot be read."""
    path, rows, broken = coord.coord_dir() / LIST, [], []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines() if path.is_file() else [], 1):
        try:
            row = json.loads(line.strip() or "null")
        except ValueError:
            row = ""
        if isinstance(row, dict) and row.get("id") and isinstance(row.get("sources"), list):
            rows.append(row)
        elif row is not None:
            broken.append(number)
    return rows, broken


@contextlib.contextmanager
def writing() -> Iterator[list[Claim]]:
    """The list under its lock. The change goes into a new file, which then takes the place of the old one."""
    path = coord.coord_dir() / LIST
    with coord.file_lock(path.with_suffix(".lock")):
        rows, broken = load()
        if broken:
            raise Refused(f"Line {broken[0]} of {LIST} cannot be read. Nothing was written, so that nothing gets lost. Repair that line by hand first: python3 tools/coord.py where")
        yield rows
        new = path.with_suffix(".jsonl.tmp")
        new.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        new.replace(path)


def one(rows: list[Claim], claim_id: str) -> Claim:
    found = next((c for c in rows if c["id"].lower() == claim_id.lower()), None)
    if not found:
        raise Refused(f"There is no claim {claim_id}. See the list: python3 tools/claims.py summary")
    return found


def origins(claim: Claim, root: Path) -> dict[str, list[str]]:
    """{origin: its sources} for the sources whose quote was found. One origin counts once."""
    out: dict[str, list[str]] = {}
    for source in claim["sources"]:
        if look(source, root)[0] == FOUND:
            name = next((o for o in out if plain(o) == plain(source["origin"])), source["origin"])
            out.setdefault(name, []).append(source["source"])
    return out


def as_one(counted: dict[str, list[str]]) -> list[str]:
    """One line for each origin, which says when several sources count as one."""
    return [f"{origin} ({', '.join(ids)}{': they count as one' if len(ids) > 1 else ''})" for origin, ids in counted.items()]


def not_yet(claim: Claim, root: Path) -> str:
    """Why this claim may not be `proved`, or nothing."""
    again = f"python3 tools/claims.py add --to {claim['id']} --source ..."
    missing = [s["source"] for s in claim["sources"] if look(s, root)[0] == NOT_FOUND]
    counted = origins(claim, root)
    if missing:
        return f"The quote of {', '.join(missing)} is not in its text. Copy it from the page again ({again}), or refute the claim."
    if not counted:
        return ("No quote of this claim was found in a text. A quote with an unsure word or without a transcript does not count. "
                f"Let a person read the word, or save the transcript and add the source again: {again}")
    if claim["kind"] == "parent" and len(counted) < 2 and not claim.get("one_origin_because"):
        return (f"A parent link needs sources from two different origins. This one has one: {as_one(counted)[0]}. "
                f"Add a source that goes back to another record ({again}), or say why one is enough: --one-origin-because \"...\"")
    return ""


def places_of(source: dict[str, Any]) -> list[Any]:
    """The places in the scan, in order. Something else under this name counts as one place that cannot be read."""
    places = source.get("places") or []
    return places if isinstance(places, list) else [None]


def checked(claim: Claim, root: Path) -> dict[str, Any]:
    """One claim with the answer for each source, and what is wrong with it."""
    sources = [{**s, "answer": answer, "where": where} for s in claim["sources"] for answer, where in [look(s, root)]]
    for s in sources:
        if s.get("places"):
            s["places_now"] = [scan_place.now(p, root) for p in places_of(s)]
    away = any(s["answer"] == NO_TEXT and s["text"] for s in sources)  # a transcript that is on another branch is no problem here
    problem = not_yet(claim, root) if claim["state"] == "proved" and not away else ""
    return {**claim, "sources": sources, "problem": f"It is proved, and it does not meet the rule any more. {problem}" if problem else ""}


def in_words(row: dict[str, Any], full: bool = False) -> list[str]:
    generation = "" if row.get("generation") is None else f", generation {row['generation']}"
    lines = [f"[{row['id']}] {row['state']}, {row['kind']}{generation}: {row['statement']}"]
    lines += [f"  {label}: {row[key]}" for label, key in (("Why", "why"), ("One origin is enough, because", "one_origin_because")) if row.get(key)]
    for s in row["sources"]:
        lines.append(f"  {s.get('answer', ''):<17}{s['source']}  {s.get('where', '')}")
        if full:
            lines += [f"      Quote : {s['quote']}", f"      Origin: {s['origin']}"]
        for place, answer in zip(places_of(s), s.get("places_now", [])):
            if full or answer in (scan_place.CHANGED, scan_place.BROKEN):
                lines.append(f"      Place : {scan_place.in_words(place, answer)}")
    for r in row.get("reviews", []) if full else [r for r in row.get("reviews", []) if r["verdict"] == "disagreed"]:
        lines.append(f"  Review: {r['reviewer']} ({r['kind']}) {r['verdict']}{': ' + r['notes'] if r.get('notes') else ''}")
    if full:
        lines += [f"  {h['at'][:16]} {h['what']}{': ' + h['why'] if h.get('why') else ''}" for h in row.get("history", [])]
    if row.get("problem"):
        lines.append(f"  PROBLEM: {row['problem']}")
    return lines


def cmd_add(args: argparse.Namespace) -> int:
    root = project()
    quote, origin = " ".join(args.quote.split()), " ".join(args.origin.split())
    if not re.search(r"\w", quote):  # no letter and no number
        raise Refused("No quote, no claim. Give the exact words of the source that carry it: --quote \"...\"")
    if not (args.source.strip() and origin):
        raise Refused("Name the source and the record that it goes back to: --source DOC1 --origin \"...\". An index, a copy and a transcript of one entry have the same origin.")
    text = ""
    if args.text:
        try:
            text = Path(args.text).resolve().relative_to(root).as_posix()
        except ValueError:
            raise Refused(f"{args.text} is not in this project. Save the transcript in the project, and name it from there.") from None
    no_place = args.place == [["none"]]
    try:
        places = [] if no_place else [scan_place.read(words, root) for words in args.place]
    except scan_place.BadPlace as err:
        raise Refused(f"{err} Nothing was added.") from None
    places = [p for n, p in enumerate(places) if p not in places[:n]]
    source = {"source": args.source.strip(), "quote": quote, "text": text, "origin": origin, **({"places": places} if places else {}), "added": coord.now_iso()}
    answer, where = look(source, root)
    if text and answer == NO_TEXT:
        raise Refused(f"There is no file {text}. Save the transcript first, or leave --text out.")
    if answer == NOT_FOUND:
        raise Refused(f"These words are not in {text}. Copy them from the page again, sign for sign, and do not write them from memory. Nothing was added.")
    statement = " ".join((args.statement or "").split())
    with writing() as rows:
        if args.to:
            if statement or args.kind or args.generation is not None:
                raise Refused("With --to you add a source to a claim that exists. Leave out the sentence, --kind and --generation.")
            claim = one(rows, args.to)
            if old := next((s for s in claim["sources"] if (s["source"], s["text"]) == (source["source"], text)), None):
                claim["sources"].remove(old)  # a quote that was copied again: the first one stays in the history
                if old.get("places") and not args.place:  # nobody said anything about the places, so they do not get lost
                    source["places"] = old["places"]
                    print(f"NOTE: {len(places_of(old))} place(s) in the scan stay as they were. Give --place again to change them, or --place none.", file=sys.stderr)
                same = all(old.get(k) == source.get(k) for k in ("quote", "origin"))
                claim.setdefault("history", []).append({"at": coord.now_iso(), "what": f"{'places' if same else 'quote'} of {old['source']} replaced", "was": old})
            claim["sources"].append(source)
        else:
            if not (statement and args.kind) or (args.generation or 0) < 0:
                raise Refused("A new claim is one sentence and its kind: claims.py add \"Ole Solheim is the father of Lars Solheim.\" --kind parent. "
                              "--generation counts from the start person, so it is 0 or more.")
            if same := next((c for c in rows if plain(c["statement"]) == plain(statement)), None):
                why = f" It is refuted: {same.get('why', '')}" if same["state"] == "refuted" else ""
                raise Refused(f"{same['id']} says this already.{why} Add your source to it: python3 tools/claims.py add --to {same['id']} --source ...")
            claim = {"id": f"K{max([int(c['id'][1:]) for c in rows if c['id'][1:].isdigit()], default=0) + 1:03d}", "statement": statement,
                     "kind": args.kind, "generation": args.generation, "state": "open", "why": "", "one_origin_because": "",
                     "sources": [source], "reviews": [], "history": [], "who": args.who or "agent", "created_at": coord.now_iso()}
            rows.append(claim)
            if args.kind != "parent" and NAMES_A_PARENT.search(statement):
                print("NOTE: this sentence names a parent. A parent link is a claim of its own, with --kind parent.", file=sys.stderr)
        print("\n".join(in_words(checked(claim, root))))
        if claim["kind"] == "parent":
            counted = as_one(origins(claim, root))
            print(f"  Origins that count ({len(counted)}): {'; '.join(counted) or 'none yet'}. A parent link needs two, or --one-origin-because.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root, (rows, broken) = project(), load()
    found = [checked(c, root) for c in ([one(rows, args.id)] if args.id else rows)]
    bad = [r for r in found if r["problem"] or any(s["answer"] == NOT_FOUND for s in r["sources"])]
    if args.json:
        print(json.dumps({"claims": found, "broken_lines": broken}, indent=2, ensure_ascii=False))
        return 1 if bad or broken else 0
    for row in found:
        print("\n".join(in_words(row, args.full)))
    for number in broken:
        print(f"Line {number} of {LIST} cannot be read. Repair it by hand.")
    answers = [s["answer"] for r in found for s in r["sources"]]
    print(f"\n{len(found)} claim(s): " + ", ".join(f"{answers.count(a)} {a}" for a in (FOUND, NOT_FOUND, NO_TEXT, UNSURE)) + ".")
    print("Copy each quote that is not found from the page again, or refute the claim. Do not change a transcript to make a quote fit." if bad else
          "No quote is missing. That does not say that the words mean what the claim says: a person judges that.")
    return 1 if bad or broken else 0


def cmd_set(args: argparse.Namespace) -> int:
    root = project()
    why = " ".join(args.why.split())
    with writing() as rows:
        claim = one(rows, args.id)
        if args.state == "proved":
            if claim["state"] == "refuted":
                raise Refused(f"{claim['id']} was refuted: {claim.get('why', '')} If a new record changes that, say so first: "
                              f"python3 tools/claims.py set {claim['id']} open --why \"...\"")
            because = " ".join(args.one_origin_because.split())
            if because and claim["kind"] == "parent" and len(origins(claim, root)) < 2:  # with two origins, nobody needs the reason
                claim["one_origin_because"] = because
            if stop := not_yet(claim, root):
                raise Refused(f"{claim['id']} stays {claim['state']}. {stop}")
        elif not why and (args.state == "refuted" or claim["state"] != "open"):
            raise Refused(f"Say why: python3 tools/claims.py set {claim['id']} {args.state} --why \"...\". The reason stays in the list for the next agent.")
        claim.setdefault("history", []).append({"at": coord.now_iso(), "what": f"{claim['state']} -> {args.state}", "why": why, "who": args.who or "agent"})
        claim["why"] = why if why or args.state != claim["state"] else claim.get("why", "")  # the same state again does not wipe its reason
        claim["state"] = args.state
        print("\n".join(in_words(checked(claim, root))))
        if args.state == "proved":
            print("\n".join(f"  Origin {i}: {line}" for i, line in enumerate(as_one(origins(claim, root)), 1)))
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    with writing() as rows:
        claim = one(rows, args.id)
        claim.setdefault("reviews", []).append({"reviewer": args.reviewer, "kind": args.kind, "verdict": args.verdict, "notes": " ".join(args.notes.split()), "at": coord.now_iso()})
        print(f"Noted: {args.reviewer} ({args.kind}) {args.verdict}. A review never changes the state: {claim['id']} stays {claim['state']}.")
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    # Nearest to the start person first. A claim without a generation comes last.
    rows = sorted(load()[0], key=lambda c: (10 ** 9 if c.get("generation") is None else c["generation"], c["id"]))
    table = [{"generation": g, **{s: sum(1 for c in rows if c.get("generation") == g and c["state"] == s) for s in STATES}}
             for g in dict.fromkeys(c.get("generation") for c in rows)]
    waiting, refuted = ([c for c in rows if c["state"] == state] for state in ("open", "refuted"))
    if args.json:
        print(json.dumps({"generations": table, "open": waiting, "refuted": refuted}, indent=2, ensure_ascii=False))
        return 0
    print(f"{'Generation':<12}{'proved':>8}{'refuted':>9}{'open':>6}" if rows else
          "No claim yet. Add one: python3 tools/claims.py add \"...\" --kind parent --source DOC1 --quote \"...\" --text FILE --origin \"...\"")
    for line in table:
        print(f"{'none' if line['generation'] is None else line['generation']:<12}{line['proved']:>8}{line['refuted']:>9}{line['open']:>6}")
    for title, some in (("Open, nearest to the start person first", waiting), ("Refuted: do not prove these again", refuted)):
        if some:
            print(f"\n{title}:")
            for c in some:
                generation = "no generation" if c.get("generation") is None else f"generation {c['generation']}"
                print(f"  [{c['id']}] {generation}, {c['kind']}: {c['statement']}" + (f" ({c['why']})" if c["state"] == "refuted" else ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="a new claim, or with --to one more source for a claim")
    a.add_argument("statement", nargs="?", default="", help="the claim in one sentence")
    a.add_argument("--to", default="", help="the claim that gets one more source")
    a.add_argument("--kind", choices=KINDS)
    a.add_argument("--generation", type=int, help="the generation of the person, counted from the start person; for a parent link, that of the child")
    a.add_argument("--source", required=True, help="the id of the source")
    a.add_argument("--quote", required=True, help="the exact words of the source that carry the claim")
    a.add_argument("--text", default="", help="a transcript in the project, in which the words can be checked")
    a.add_argument("--origin", required=True, help="the record that this source goes back to")
    a.add_argument("--place", action="append", nargs="+", default=[], metavar=("FILE", "page=N label=TEXT box=x,y,w,h"),
                   help="where it stands in the scan: a file, then page=14, label=\"fol. 7v\" and box=0.12,0.40,0.55,0.06 as needed. "
                        "Once for each place, in the order of reading. `none` takes the places of this source away")
    a.add_argument("--who", default="")
    a = sub.add_parser("check", help="are the words of each quote in its text?")
    a.add_argument("id", nargs="?", default="")
    a.add_argument("--full", action="store_true", help="also the quotes, the origins, the reviews and the history")
    a.add_argument("--json", action="store_true")
    a = sub.add_parser("set", help="open, proved or refuted")
    a.add_argument("id")
    a.add_argument("state", choices=STATES)
    a.add_argument("--why", default="")
    a.add_argument("--one-origin-because", default="", help="why one origin is enough for this parent link")
    a.add_argument("--who", default="")
    a = sub.add_parser("review", help="who looked at the claim; the state stays")
    a.add_argument("id")
    a.add_argument("--reviewer", required=True)
    a.add_argument("--kind", required=True, choices=("ai", "person"))
    a.add_argument("--verdict", required=True, choices=("agreed", "disagreed", "inconclusive"))  # the words of `coord.py blind-resolve`
    a.add_argument("--notes", default="")
    sub.add_parser("summary", help="per generation, and the open claims nearest to the start person").add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        return {"add": cmd_add, "check": cmd_check, "set": cmd_set, "review": cmd_review, "summary": cmd_summary}[args.cmd](args)
    except Refused as err:
        print(f"REFUSED: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
