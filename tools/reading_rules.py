#!/usr/bin/env python3
"""Two reading rules as checks: the order of a register, and what a correction step changed (stdlib Python 3.10+).

  python3 tools/reading.py order FILE             is each date between its neighbours, and do the numbers run on?
  python3 tools/reading.py changes BEFORE AFTER   did a correction step change a name, a date or a number?

A date must lie between its neighbours. A register runs in the order of time, so the entries before and
after hold each date in place: "30 Nov." between an entry of September and one of October is a question, and
no lookup is needed to see it. `order` reads one line `entry number, date` for each entry, from a file or
from stdin. The date is 1829-03-12, or 1829-03-? when the day is unsure, or ? when there is none. It also
reports a gap or a repeat in the running number. A flag is a question, not an error: some entries were
written late, and some clerks counted wrong.

A correction step may not change a name, a date or a number by itself. `changes` compares two versions of a
text word by word, such as the raw OCR and a corrected version. It lists each change to a protected word: a
word with a digit, a word with a capital letter that does not begin a sentence, and a word inside the marks
[?x], [a|b] and [illegible]. A person decides those. The other changes are counted only.

Limits. Both checks flag and never correct, and they change no file. A list without a flag is no proof.
`changes` does not know what a name is: it misses a name that begins a sentence, and it flags a common word
that has a capital letter.
"""
from __future__ import annotations

import argparse
import calendar
import difflib
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handwriting_queue as hq  # noqa: E402


class Refused(Exception):
    """Wrong use. The text says what to do next."""


# ---------------------------------------------------------------------------
# Rule: a date must lie between its neighbours
# ---------------------------------------------------------------------------
DATE = re.compile(r"(\d{4})(?:-(\d\d|\?+))?(?:-(\d\d|\?+))?")


def span(text: str) -> tuple[date, date] | None:
    """The first and the last day that this date can be: `1829-03-?` is all of March. None: no date. ValueError: no such day."""
    found = DATE.fullmatch(text.strip())
    if not found:
        if text.strip("? "):
            raise ValueError("not a date")
        return None
    year, month, day = int(found[1]), found[2], found[3]
    if not (month or "?").isdigit():
        return date(year, 1, 1), date(year, 12, 31)
    last = calendar.monthrange(year, int(month))[1] if 1 <= int(month) <= 12 else 0
    first, last = (int(day), int(day)) if (day or "?").isdigit() else (1, last)
    return date(year, int(month), first), date(year, int(month), last)


def read_entries(text: str) -> list[dict[str, Any]]:
    """One entry for each line `entry number, date`. The number may be empty. A first line of words is a heading."""
    rows, bad = [], []
    for at, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#") or (not rows and not bad and not re.search(r"\d", line)):
            continue
        number, _, when = (part.strip() for part in re.sub(r"[;\t]", ",", line, count=1).partition(","))
        row: dict[str, Any] = {"line": at, "number": int(number) if number.isdigit() else None, "date": when}
        try:
            row["span"] = span(when)
        except ValueError:
            row["span"], row["no_such_day"] = None, bool(DATE.fullmatch(when))
        if (number and row["number"] is None) or row.get("no_such_day") is False:
            bad.append(f"line {at}: {line.strip()!r}")
        rows.append(row)
    if bad:
        raise Refused("Each line must be `entry number, date`, with the date as 1829-03-12, or 1829-03-? when the day is unsure. "
                      "Not so: " + "; ".join(bad[:8]) + (" ..." if len(bad) > 8 else ""))
    return rows


def check_order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The questions about a list of entries: a date that is not between its neighbours, and a number that does not run on."""
    flags: list[dict[str, Any]] = []

    def name(row: dict[str, Any]) -> str:
        return (f"entry {row['number']}" if row["number"] is not None else f"line {row['line']}") + f" ({row['date']})"

    def flag(row: dict[str, Any], kind: str, text: str) -> None:
        flags.append({"line": row["line"], "entry": row["number"], "date": row["date"], "kind": kind, "text": text})

    def later(a: dict[str, Any], b: dict[str, Any]) -> bool:  # also when a day or a month is unsure
        return a["span"][0] > b["span"][1]

    for row in rows:
        if row.get("no_such_day"):
            flag(row, "calendar", f"{name(row)}: the calendar has no such day")
    dated = [r for r in rows if r["span"]]
    odd = set()
    for before, row, after in zip(dated, dated[1:], dated[2:]):  # the neighbours agree, and this one does not fit
        if not later(before, after) and (later(before, row) or later(row, after)):
            odd.add(row["line"])
            flag(row, "date", f"{name(row)} is not between the entry before ({before['date']}) and the entry after ({after['date']})")
    rest = [r for r in dated if r["line"] not in odd]
    for row, after in zip(rest, rest[1:]):  # two in the wrong order, and nothing says which one
        if later(row, after):
            flag(after, "date", f"{name(after)} is earlier than {name(row)}, which stands before it. One of the two is a question")
    numbered = [r for r in rows if r["number"] is not None]
    for row, after in zip(numbered, numbered[1:]):
        a, b = row["number"], after["number"]
        new_year = b == 1 and row["span"] and after["span"] and after["span"][0].year > row["span"][1].year
        if b == a:
            flag(after, "number", f"the entry number {b} comes twice")
        elif b > a + 1:
            flag(after, "number", f"after entry {a} comes {b}: {a + 1}{f' to {b - 1} are' if b > a + 2 else ' is'} missing, or a number was misread")
        elif b < a and not new_year:
            flag(after, "number", f"after entry {a} comes {b}: the number goes back")
    return sorted(flags, key=lambda f: f["line"])


def cmd_order(args: argparse.Namespace) -> int:
    try:
        text = sys.stdin.read() if args.file in (None, "-") else Path(args.file).expanduser().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise Refused(f"The file could not be read: {err}. Give a text file with one line `entry number, date` for each entry.") from None
    rows = read_entries(text)
    flags = check_order(rows)
    if args.json:
        print(json.dumps({"entries": len(rows), "flags": flags}, indent=2, ensure_ascii=False))
    elif flags:
        print(f"{len(flags)} question(s) in {len(rows)} entr{'y' if len(rows) == 1 else 'ies'}:")
        for f in flags:
            print(f"  line {f['line']:<4} {f['text']}")
        print("A flag is a question, not an error: some entries were written late, and some clerks counted wrong. Look at the page again. This tool corrects nothing.")
    else:
        print(f"{len(rows)} entr{'y' if len(rows) == 1 else 'ies'}: each date is between its neighbours, and the numbers run on. That is no proof that each date is right.")
    return 1 if flags else 0


# ---------------------------------------------------------------------------
# Rule: a correction step may not change a name, a date or a number by itself
# ---------------------------------------------------------------------------
MARK = hq.UNCERTAIN_TOKEN_RE.pattern
WORD = re.compile(rf"{MARK}|[^\s\[]+|\[\S*", re.I)
EDGE = ".,;:!?()\"'“”‘’«»"


def words_of(text: str) -> list[tuple[str, int, bool]]:
    """(word, line, protected?). Protected: a word with a digit, one of the kit's marks, and a word with a capital letter that does not begin a sentence."""
    out: list[tuple[str, int, bool]] = []
    for at, line in enumerate(text.splitlines(), 1):
        for word in WORD.findall(line):
            core, before = word.strip(EDGE), out[-1][0] if out else ""
            # Only a longer word ends a sentence here. After "Sept." or "13." comes a name or a month, and that stays protected.
            begins = not out or (before.rstrip("\"'”’)»")[-1:] in ".!?" and before.strip(EDGE).isalpha() and len(before.strip(EDGE)) > 4)
            out.append((word, at, bool(re.fullmatch(MARK, word, re.I) or re.search(r"\d", core) or (core[:1].isupper() and not begins))))
    return out


def compare(before: str, after: str) -> dict[str, Any]:
    """Every change that touches a protected word, and the count of the other changes."""
    a, b = words_of(before), words_of(after)
    protected, other = [], 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [w[0] for w in a], [w[0] for w in b], autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        old, new = a[i1:i2], b[j1:j2]
        for was, now in (zip(([w] for w in old), ([w] for w in new)) if len(old) == len(new) else [(old, new)]):
            if [c for w in was if (c := w[0].strip(EDGE))] == [c for w in now if (c := w[0].strip(EDGE))]:
                other += 1  # only a comma or a full stop
            elif any(w[2] for w in [*was, *now]):
                protected.append({"line": (was or now)[0][1], "before": " ".join(w[0] for w in was), "after": " ".join(w[0] for w in now)})
            else:
                other += 1
    return {"protected": protected, "other": other}


def cmd_changes(args: argparse.Namespace) -> int:
    try:
        before, after = (Path(p).expanduser().read_text(encoding="utf-8") for p in (args.before, args.after))
    except (OSError, UnicodeDecodeError) as err:
        raise Refused(f"A file could not be read: {err}. Give two text files: the text before the correction, and the text after it.") from None
    found = compare(before, after)
    if args.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
        return 1 if found["protected"] else 0
    if found["protected"]:
        print(f"{len(found['protected'])} change(s) to a name, a date, a number or a marked word. A person decides each one:")
        for c in found["protected"]:
            print(f"  line {c['line']:<4} " + (f"{c['before']!r} became {c['after']!r}" if c["before"] and c["after"] else f"{c['before']!r} was removed" if c["before"] else f"{c['after']!r} was added"))
        print("A correction step may not change these words by itself. Keep the word from BEFORE until a person has seen the scan.")
    print(f"{found['other']} other change(s), counted only." + ("" if found["protected"] else " No protected word changed. A name that begins a sentence is not protected: read those too."))
    return 1 if found["protected"] else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    a = sub.add_parser("order", help="is each date of a register between its neighbours, and do the numbers run on?")
    a.add_argument("file", nargs="?", help="lines `entry number, date`; without a file, the lines come from stdin")
    a.add_argument("--json", action="store_true")
    a = sub.add_parser("changes", help="did a correction step change a name, a date or a number?")
    a.add_argument("before", help="the text before the correction, such as the raw OCR")
    a.add_argument("after", help="the corrected text")
    a.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        return {"order": cmd_order, "changes": cmd_changes}[args.action](args)
    except Refused as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
