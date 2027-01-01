#!/usr/bin/env python3
"""Read, check and compare a family tree file (GEDCOM), without network and without living people.

The work is done by open-genealogy-kit (https://github.com/ParaProServices/open-genealogy-kit, MIT, by ParaProServices).
The kit takes one fixed version of it, compares every file with its Git hash, and runs it with three limits:
no network, none of the tokens in your shell, and living people stay hidden.

  python3 tools/tree_file.py install                      get the program once, into .agents/programs/
  python3 tools/tree_file.py check family.ged             impossible dates, broken links, people without a source
  python3 tools/tree_file.py find family.ged "Lincoln"    people by name, by sound, by place or by year
  python3 tools/tree_file.py line family.ged @I1@         ancestors (--direction descendants, or both)
  python3 tools/tree_file.py gaps family.ged @I1@         where the line stops, the closest generation first
  python3 tools/tree_file.py compare mine.ged theirs.ged  the same people, new people, and years that differ (not notes, sources or quotations)
  python3 tools/tree_file.py page family.ged --output tree.html   one web page to look at or to share
  python3 tools/tree_file.py copy family.ged --output cousin.ged  a tree file to share, without living people
  python3 tools/tree_file.py scan FOLDER                  addresses, numbers and keys in files that you want to share

It never changes your tree file. A person counts as living for 110 years, unless the file says that they died.
There is no option that shows living people. To see them, open the file in your own genealogy program.
One limit: the number of a record is shown as it is. In a file that you wrote by hand, do not use a name as a number (@Anna_Berg@).
The copy is stricter, because it leaves your computer. A death counts there only with an exact date, also by the rule of living.py.
Each living person is an empty place with the name "Living" or "Private", so that the lines stay connected. All records get new numbers.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootstrap_skills as bootstrap  # noqa: E402
import living  # noqa: E402

NAME = "open-genealogy"
NEEDS = bootstrap.UPSTREAM_SOURCES[NAME]["python"]
VERSION = ".".join(map(str, NEEDS))
COMMANDS = {"check": "validate", "find": "search", "line": "trace", "gaps": "ahnentafel", "compare": "diff", "page": "export-atlas", "copy": "export-gedcom", "scan": "pii-scan"}
TREES = {"compare": 2, "scan": 0}  # how many tree files a command reads; the others read one
ASKS = {"find": 'what to look for: find family.ged "Lincoln"', "line": "the number of the person: line family.ged @I1@", "gaps": "the number of the person: gaps family.ged @I1@"}
# What each command takes. A fixed list, because the program also understands a part of the name of an option, and it has
# an option that shows living people.
OPTIONS = {
    "check": {"--json", "--most", "--reference-year"}, "find": {"--limit", "--reference-year"},
    "line": {"--direction", "--max-generations", "--reference-year"}, "gaps": {"--max-generations", "--reference-year", "--format"},
    "compare": {"--reference-year"}, "page": {"--output", "-o", "--root", "--title", "--max-generations", "--reference-year"},
    "copy": {"--output", "-o", "--root", "--direction", "--max-generations", "--gedcom-version"}, "scan": {"--denylist"},
}
COMPARES = ("Names, sex, the years of birth and death, and the surnames of the parents. It does not look at full dates, places, notes, sources or quotations. "
            "So no difference here does not mean that nothing is lost. After another program saved your tree, look at those in that program, and keep the file that you had before.")
KEEP = ("HOME", "USERPROFILE", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "LANG", "LC_ALL")

# Runs before the program, in the same process. It takes the network away.
RUNNER = """
import socket, sys
def closed(*args, **more):
    raise OSError("The kit runs this program without network.")
for name in ("connect", "connect_ex", "sendto", "bind"):
    setattr(socket.socket, name, closed)
socket.create_connection = socket.getaddrinfo = socket.gethostbyname = closed
sys.path.insert(0, sys.argv.pop(1))
sys.argv[0] = "tree_file.py"
from open_genealogy.cli import main
sys.exit(main())
"""

# What a person reads for the codes of the program. A code that is not here is shown as it is.
WORDS = {
    "birth_after_death": "Born after they died", "implausible_lifespan": "Older than 120 years", "death_before_marriage": "Died before the marriage",
    "implausible_marriage_age": "Under 12 at the marriage", "parent_too_young": "A parent was under 12", "parent_too_old": "A parent was too old",
    "child_born_after_father_death": "Born long after the father died", "child_born_after_mother_death": "Born after the mother died",
    "ancestry_cycle": "Somebody is their own ancestor", "broken_child_xref": "A family names a child that is not in the file",
    "broken_spouse_xref": "A family names a husband or wife who is not in the file", "broken_source_xref": "A source is not in the file",
    "broken_fams_xref": "Somebody names a family that is not in the file", "broken_famc_xref": "Somebody names a family that is not in the file",
    "no_records": "This may not be a tree file", "parse_warning": "A part of the file could not be read",
    "duplicate_candidate": "Maybe the same person twice", "missing_vital_dates": "No birth and no death", "unsourced_individual": "No source",
}


class TreeError(ValueError):
    """A sentence that the person or the agent can act on."""


def top(here: Path | None = None) -> Path:
    """The folder of the family research."""
    done = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=here, capture_output=True, text=True, check=False)
    return Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else Path(here or Path.cwd())


def home(root: Path) -> Path:
    return root / ".agents" / "programs" / NAME


def state(root: Path) -> str:
    """ready, old (another version than the kit has now), none, or python (this Python is too old for it)."""
    if sys.version_info < NEEDS:
        return "python"
    if not (home(root) / "open_genealogy" / "cli.py").is_file():
        return "none"
    try:
        record = json.loads((root / ".agents" / "skills" / ".upstream-manifest.json").read_text(encoding="utf-8"))["skills"][NAME]
        return "ready" if not record["pinned"] or record["commit"] == bootstrap.UPSTREAM_SOURCES[NAME]["commit"] else "old"
    except (OSError, ValueError, KeyError, TypeError):
        return "old"


def install(root: Path) -> str:
    if state(root) == "python":
        raise TreeError(f"The program for tree files needs Python {VERSION} or newer. This is Python {sys.version_info[0]}.{sys.version_info[1]}.")
    done = subprocess.run([sys.executable, str(Path(bootstrap.__file__)), "sync", "--source", NAME, "--target", str(root)],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", check=False)
    if done.returncode or state(root) != "ready":
        raise TreeError((done.stderr.strip() or done.stdout.strip() or "The installer stopped.")[-800:])
    return "The program for tree files is in place."


def run(program: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    """The program, in a Python that reads no settings of yours, with no tokens and no network."""
    env = {k: os.environ[k] for k in KEEP if k in os.environ}
    return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", RUNNER, str(program), *args], env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)


def names_of(parsed: str) -> dict[str, str]:
    """Number in the file -> name and years. The program has already replaced the name of a living person."""
    def who(p: dict[str, Any]) -> str:
        born, died = p.get("birth_year"), p.get("death_year")
        return p["name"] + (f" ({born or '?'}–{died or '?'})" if born or died else "")

    return {key: who(p) for key, p in json.loads(parsed)["individuals"].items()}


def count_of(number: int, one: str, many: str) -> str:
    return f"{number:,} {one if number == 1 else many}"


def summary(found: dict[str, Any], names: dict[str, str], name: str, most: int) -> str:
    """The answer of `check`, with the worst first and no more than `most` lines for each kind of problem."""
    count = found["summary"]
    lines = [f"{name}: {count_of(count['individuals'], 'person', 'people')}, {count_of(count['families'], 'family', 'families')}, "
             f"{count_of(count['sources'], 'source', 'sources')}. {count_of(count['errors'], 'error', 'errors')}, {count_of(count['warnings'], 'warning', 'warnings')}."]
    kinds: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for issue in found["issues"]:
        kinds.setdefault((issue["severity"], issue["code"]), []).append(issue)
    for (level, code), issues in sorted(kinds.items(), key=lambda k: (k[0][0] != "error", len(k[1]))):
        lines.append(f"\n{level.upper()}: {WORDS.get(code, code.replace('_', ' '))} ({len(issues)})")
        for i in issues[:most]:
            person = names.get(i.get("xref") or "", "")
            said = "" if code == "unsourced_individual" else i["message"]
            said = said if len(said) <= 300 else said[:300].rsplit(" ", 1)[0] + " … (--json shows all of it)"  # one message can name thousands of people
            lines.append("  " + " ".join(x for x in (i.get("xref") or "-", person + (":" if person and said else ""), said) if x))
        if len(issues) > most:
            lines.append(f"  ... and {len(issues) - most} more (--most {len(issues)})")
    if not found["issues"]:
        lines.append("No problem found. That is no proof that the tree is right: read the sources.")
    return "\n".join(lines)


def plain(rest: list[str]) -> list[str]:
    """The files and words of a command, without its options and their values."""
    found, value = [], False
    for given in rest:
        if value:
            value = False
        elif given.startswith("-"):
            value = given != "--json" and "=" not in given
        else:
            found.append(given)
    return found


def all_issues(program: Path, args: list[str], said: str) -> dict[str, Any]:
    """The whole answer of `validate`. Since version 0.2.0 the program gives its issues in pages and lists 25 at first."""
    found = json.loads(said)
    page = found.pop("pagination", None)
    while page and page["next_offset"] is not None:
        more = run(program, [*args, "--limit", "1000", "--offset", str(page["next_offset"])])
        if more.returncode:
            raise TreeError("The program stopped before the end of its list. Run the check again.")
        rest = json.loads(more.stdout)
        found["issues"] += rest["issues"]
        page = rest["pagination"]
    return found


# The first line of a person, in any file that keeps ASCII signs as one byte.
PERSON = re.compile(rb"(?:(?<=[\r\n])|\A)[^\S\r\n]*0[^\S\r\n]+(@[^@\r\n]+@)[^\S\r\n]*INDI\b[^\r\n]*(\r\n|\n\r|\r|\n)", re.I)
FILE_LINE = re.compile(r"^(\d+) FILE (.*(?:\n\d+ CONC .*)*)$", re.M)  # the place of a photo, also when it goes on in the next line
PRIVATE_MARK = re.compile(rb"((?:(?<=[\r\n])|\A)[^\S\r\n]*\d+[^\S\r\n]+)_PRIV(?!\S)", re.I)  # how Legacy and Ancestris mark an event or a line as private
NAME_ROW = re.compile(rb"((?:\xef\xbb\xbf)?[^\S\r\n]*)(\d+)[^\S\r\n]+(?:(@[^@\r\n]+@)[^\S\r\n]*)?(\w+)((?:[^\S\r\n].*)?)\Z", re.S)
NAME_PARTS = {"NPFX", "GIVN", "NICK", "SPFX", "SURN", "NSFX", *living.OTHER_FORMS}
ABOUT = re.compile(r"[(\[,;:=]|\b[a-z]{2,}\b")  # a sign or a small word
LONG_LINE = re.compile(r"^.*(?:\n\d+ CONC .*)+$", re.M)  # one text that is cut into more lines, also in the middle of a name
FOLDER = re.compile(r"(?<![\w.])(?:/Users/|/home/|[A-Za-z]:\\|file:/)\S", re.I)  # a folder of somebody's computer, often with their name


def one_byte(data: bytes) -> bytes:
    """A tree file in which each ASCII sign is one byte."""
    return data.decode("utf-16").encode("utf-8") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else data


def known_marks(data: bytes) -> bytes:
    """The tree file with the private marks of three genealogy programs in the form that the program knows. Else it shows what you marked.
    Legacy and Ancestris write `_PRIV`, here `_PRIVATE`. Family Historian writes `__PRIVATE` and `__LIVING` below a line `_FLGS`, here one level higher."""
    made = PRIVATE_MARK.sub(rb"\1_PRIVATE", one_byte(data))
    if b"_FLGS" in made.upper():
        rows, flags = re.split(rb"(\r\n|\n\r|\r|\n)", made), -1  # flags: the level of the line `_FLGS` that we are in
        for at in range(0, len(rows), 2):
            if row := NAME_ROW.match(rows[at]):
                level, tag = int(row[2]), row[4].upper()
                flags = level if tag == b"_FLGS" else flags if level > flags else -1
                if tag in (b"__PRIVATE", b"__LIVING") and level == flags + 1 and flags > 0:
                    rows[at] = rows[at][:row.start(2)] + str(flags).encode() + rows[at][row.end(2):]
        made = b"".join(rows)
    return data if made == one_byte(data) else made


def name_parts(value: str) -> tuple[str, ...]:
    """What stands before the surname, the surname with its slashes, and what stands after it."""
    return re.fullmatch(r"([^/]*)((?:/[^/]*/?)?)(.*)", value, re.S).groups()  # type: ignore[union-attr]


def own_words(text: str) -> str:
    """The words before a sign or a small word such as "of". What comes after it can speak about somebody else: "Baby of Alice Quill"."""
    found = ABOUT.search(text)
    return text[:found.start()].rstrip() if found and text != text.lower() else text


def foreign_names(data: bytes, people: dict[str, dict[str, Any]], hidden: set[str]) -> tuple[bytes, list[str]]:
    """The tree file without a living person in the name field of somebody who died, and the numbers of the people whose field changed.
    "Mary /Jones/ mother of Alice Quill" becomes "Mary /Jones/". The program hides Alice Quill in every other place, and shows this field as it is."""
    names, _ = to_look_for(people, hidden, private=False)
    every, full = living.prepare(names), living.prepare([e for e in names if e["surname"]])
    if not names:
        return data, []

    def has(text: str, ready: living.Ready = every) -> bool:
        return bool(text.strip() and living.find(text, [], ready=ready))

    def clean(value: str) -> str:
        given, surname, tail = name_parts(value)
        if has(tail) or tail.strip() and has(value) and not has(given + surname):
            tail = ""
        if has(given + surname, full) and not has(own_words(given) + " " + surname, full):
            given = own_words(given) + " "
        if has(surname, full) and own_words(surname) != surname:
            surname = own_words(surname) + "/"
        return given + surname + tail

    rows, found, who, inside, goes_on = re.split(rb"(\r\n|\n\r|\r|\n)", one_byte(data)), [], "", False, 0
    fields: list[tuple[str, int, list[int], list[bytes]]] = []  # (person, where the value starts, its rows, its words): a long name goes on in the next row
    for at in range(0, len(rows), 2):
        if not (row := NAME_ROW.match(rows[at])):
            continue
        level, key, tag = int(row[2]), (row[3] or b"").decode("utf-8", "replace"), row[4].decode().upper()
        if level == 0:
            who = key if tag == "INDI" and key in people and key not in hidden else ""
        if level <= 1:
            inside = level == 1 and tag == "NAME" and who != ""
        if inside and (level == 1 or level == 2 and tag in NAME_PARTS):
            fields.append((who, row.start(5), [at], [row[5]]))
            goes_on = level + 1
        elif inside and tag in ("CONC", "CONT") and level == goes_on:
            fields[-1][2].append(at)
            fields[-1][3].append(row[5][1:] if tag == "CONC" else b" " + row[5])
        elif level < 3:
            goes_on = 0
    values = []
    for _, _, _, words in fields:
        try:
            values.append((b"".join(words).decode("utf-8"), "utf-8"))
        except UnicodeDecodeError:
            values.append((b"".join(words).decode("cp1252", "replace"), "cp1252"))
    near = {line for line, _, _ in living.find("\n".join(" ".join(value.split()) for value, _ in values), [], ready=every)}  # all at once: fast, and a little too wide
    for number, ((who, start, places, _), (value, letters)) in enumerate(zip(fields, values), 1):
        if number in near and (now := clean(value)) != value:
            rows[places[0]] = rows[places[0]][:start] + (" " + now.strip()).rstrip().encode(letters, "replace")
            for at in places[1:]:
                rows[at:at + 2] = [b"", b""][:len(rows) - at]
            found.append(who)
    return (b"".join(rows) if found else data), list(dict.fromkeys(found))


def cut_note(found: list[str]) -> str:
    return (f"{count_of(len(found), 'person who died has', 'people who died have')} a living person in the name field (such as “mother of ...”). That part is left out here. "
            f"Better: put it in a note, in your genealogy program. The {'record is' if len(found) == 1 else 'records are'} {', '.join(found[:20])}{' ...' if len(found) > 20 else ''}.")


def marked(data: bytes, keys: set[str]) -> bytes:
    """The tree file, where each of these people is marked as confidential. The program then hides the person, and the name in every note."""
    data = one_byte(data)

    def mark(found: re.Match[bytes]) -> bytes:
        return found[0] + (b"1 RESN confidential" + found[2] if found[1].decode("utf-8", "replace") in keys else b"")

    return PERSON.sub(mark, data)


def only_the_name(found: re.Match[str]) -> str:
    """A photo is not in the copy. Its line keeps the name of the file, and not the folder on your computer."""
    place = re.sub(r"\n\d+ CONC ", "", found[2])
    return found[0] if re.match(r"https?://", place, re.I) else f"{found[1]} FILE " + re.split(r"[/\\]", place)[-1]


def read(program: Path, args: list[str]) -> dict[str, Any]:
    """The answer of the program, or its own words about what is wrong."""
    done = run(program, args)
    if done.returncode:
        raise TreeError(complaint(done))
    return json.loads(done.stdout)


def complaint(done: subprocess.CompletedProcess[str]) -> str:
    said = done.stderr.strip() or done.stdout.strip()
    try:
        said = json.loads(said)["error"]
    except (ValueError, KeyError, TypeError):
        pass
    return said or "The program stopped without a word."


def to_look_for(people: dict[str, dict[str, Any]], hidden: set[str], private: bool = True) -> tuple[list[living.Entry], int]:
    """The names of the hidden people and of the private list, and how many of them a dead person of the tree has too."""
    dead: dict[str, set[str]] = {}
    for key, person in people.items():
        for entry in filter(None, (living.split_name(" ".join([own_words(given), surname, own_words(tail)])) for given, surname, tail in map(name_parts, person["names"] if key not in hidden else []))):
            surname, given, _ = living.parts(entry)  # type: ignore[misc]
            dead.setdefault(surname, set()).update(given)
    names = {living.same(e): e for key in hidden for e in map(living.split_name, people[key]["names"]) if e}
    if private:
        names.update((living.same(e), e) for e in living.names(living.home()) if living.parts(e))
    clear = [e for e in names.values() if not living.parts(e)[1] & dead.get(living.parts(e)[0], set())]  # type: ignore[index]
    return clear, len(names) - len(clear)


def copy(program: Path, tree: Path, output: Path, args: list[str], part: bool) -> str:
    """Write a copy without living people. Two rules decide who is hidden, and the copy is read again before it goes to its place."""
    data = tree.read_bytes()
    people = living.read_tree(living.text_of(tree))
    if not people:
        raise TreeError(f"{tree.name} holds no people that this tool can read, so it cannot say who is living. No copy was made.")
    by_rule = set(living.living_in(people))
    data, cut = foreign_names(known_marks(data), people, by_rule)
    with tempfile.TemporaryDirectory() as box:  # only you can open this folder, and it goes away at the end
        source, made = Path(box) / "tree.ged", Path(box) / "copy.ged"
        source.write_bytes(marked(data, by_rule))
        seen = read(program, ["parse", str(source)])["individuals"]
        if seen.keys() != people.keys():
            raise TreeError(f"{count_of(len(seen.keys() ^ people.keys()), 'person has', 'people have')} a record number that this tool cannot read, so it cannot say who is living. No copy was made. "
                            "Export the tree again from your genealogy program: it writes new numbers.")
        hidden = {key for key, p in seen.items() if p["redacted"]}
        said = read(program, [COMMANDS["copy"], str(source), *args, "--output", str(made)])
        text = made.read_bytes().decode("utf-8")
    text = FILE_LINE.sub(only_the_name, text)
    empty = sum({"Living", "Private"} >= set(p["names"]) for p in living.read_tree(text).values())
    if said["redact_living"] is not True or by_rule - hidden or empty < said["redacted_individuals"] or not part and said["redacted_individuals"] != len(hidden):
        raise TreeError("The copy did not pass the check for living people, so nothing was written. Tell the makers of the kit, and do not send them the file.")
    names, shared = to_look_for(people, hidden)
    whole = LONG_LINE.sub(lambda cut: re.sub(r"\n\d+ CONC ", "", cut[0]) + "\n" * cut[0].count("\n"), text)  # each line keeps its number
    lines = {line for line, _, _ in living.find(whole, names)} | {n for n, line in enumerate(whole.split("\n"), 1) if FOLDER.search(line)}
    with open(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="") as out:
        out.write(text)
    count, undated = said["counts"], sum(not any(people[k]["born"] + people[k]["baptised"] + people[k]["died"]) for k in hidden)
    answer = [f"{output.name}: {count_of(count['individuals'], 'person', 'people')}, {count_of(count['families'], 'family', 'families')}, {count_of(count['sources'], 'source', 'sources')}. Your own file is as it was.",
              f"{count_of(said['redacted_individuals'], 'person is', 'people are')} hidden, because they may be living or your file marks them as private. The copy has no name, date, place or note of them. It shows only their place in the family, and man or woman. A note that names one of them became “[Living]”."]
    if cut:
        answer.append(cut_note(cut))
    if undated and not part:
        answer.append(f"For {undated:,} of them your file has no date of birth or death. If they died long ago, add a date in your genealogy program, and make the copy again.")
    if lines:
        answer.append(f"READ THESE LINES FIRST. They may name a living person or a folder of your computer: {', '.join(map(str, sorted(lines)[:20]))}{' ...' if len(lines) > 20 else ''}.")
    if shared:
        answer.append(f"{count_of(shared, 'name of a living person is', 'names of living people are')} also the name of somebody who died, so the check could not look for {'it' if shared == 1 else 'them'} in the notes.")
    answer.append("Before you send it: open the copy in your genealogy program and read the notes. A note about the dead can tell about a living person in words that no program knows. Photos are not in the copy.")
    return "\n".join(answer)


def safe_trees(trees: list[str]) -> dict[str, bytes]:
    """The tree files that the program would show too much of, each in a form that is safe: without a living person in the name field
    of somebody who died, and with every private mark in the form that the program knows."""
    swapped = {}
    for given in dict.fromkeys(trees):
        if Path(given).is_file():  # else the program says what is wrong
            people = living.read_tree(living.text_of(Path(given)))
            raw = Path(given).read_bytes()
            data, found = foreign_names(known_marks(raw), people, set(living.living_in(people)))
            if found:
                print("NOTE: " + cut_note(found), file=sys.stderr)
            if data != raw:
                swapped[given] = data
    return swapped


def work(command: str, rest: list[str], root: Path) -> int:
    for given in rest:
        if given.startswith("-") and given.partition("=")[0] not in OPTIONS[command]:
            raise TreeError(f"{command} does not know {given}. It takes: {', '.join(sorted(OPTIONS[command]))}. Living people always stay hidden.")
    where = state(root)
    if where == "python":
        raise TreeError(f"The program for tree files needs Python {VERSION} or newer. This is Python {sys.version_info[0]}.{sys.version_info[1]}.")
    if where == "none":
        raise TreeError("The program for tree files is not here yet. Get it once: python3 tools/tree_file.py install (or the button on the setup page).")
    if where == "old" and command == "copy":
        raise TreeError("The copy needs the version of the program that the kit has now. Get it with: python3 tools/tree_file.py install")
    words = plain(rest)
    trees = [a for a in words if a.lower().endswith((".ged", ".gedcom"))]
    if len(trees) < TREES.get(command, 1):
        raise TreeError(f"Give {'two tree files' if command == 'compare' else 'the tree file'} (.ged). Any genealogy program or site can export one, as GEDCOM.")
    if command != "copy" and (swapped := safe_trees(trees[:TREES.get(command, 1)])):
        with tempfile.TemporaryDirectory() as box:  # only you can open this folder, and it goes away at the end
            for number, (given, data) in enumerate(swapped.items()):
                place = Path(box) / str(number) / Path(given).name
                place.parent.mkdir()
                place.write_bytes(data)
                rest = [str(place) if a == given else a for a in rest]
            return work(command, rest, root)
    if where == "old":
        print("NOTE: the kit has another version of the program now. Get it with: python3 tools/tree_file.py install", file=sys.stderr)
    if command in ASKS and len(words) < 2:  # with one word only, the program would look for a tree file in this folder by itself
        raise TreeError(f"Also give {ASKS[command]}")
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument("--json", action="store_true")
    p.add_argument("--most", type=int, default=10)
    p.add_argument("--output", "-o")
    ours, args = p.parse_known_args(rest) if command in ("check", "page", "copy") else (argparse.Namespace(json=True, output=None), rest)
    if command in ("page", "copy"):
        ends = (".html", ".htm") if command == "page" else (".ged",)
        if not ours.output or not ours.output.lower().endswith(ends):
            raise TreeError(f"Say where the {command} goes: --output {'tree.html' if command == 'page' else 'cousin.ged'}")
        if os.path.lexists(ours.output):
            raise TreeError(f"{ours.output} is there already. Choose another name, so that nothing gets lost.")
    if command == "copy":
        args.remove(trees[0])
        if not any(a.startswith("--gedcom-version") for a in args):
            args += ["--gedcom-version", "5.5.1"]  # the version that the most programs and sites can read
        print(copy(home(root), Path(trees[0]), Path(ours.output), args, any(a.startswith("--root") for a in args)))
        return 0
    if command == "page":
        args += ["--output", ours.output]
    if command == "gaps" and not any(a.startswith("--format") for a in args):
        args += ["--format", "markdown"]
    done = run(home(root), [COMMANDS[command], *args])
    if done.returncode:
        raise TreeError(complaint(done))
    if command == "check" and ours.json:
        print(json.dumps(all_issues(home(root), [COMMANDS[command], *args], done.stdout), indent=2, ensure_ascii=False))
    elif command == "check":
        parsed = run(home(root), ["parse", trees[0]])
        print(summary(all_issues(home(root), [COMMANDS[command], *args], done.stdout), names_of(parsed.stdout) if parsed.returncode == 0 else {}, Path(trees[0]).name, max(1, ours.most)))
        print("\nPeople who may be living are hidden.")
    elif command == "compare":
        print(json.dumps({"what_this_compares": COMPARES, **json.loads(done.stdout)}, indent=2, ensure_ascii=False))
    else:
        print(done.stdout, end="")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help") or args[0] not in (*COMMANDS, "install", "status"):
        print(__doc__ if not args or args[0] in ("-h", "--help") else f"Unknown command {args[0]!r}. Known: install, status, {', '.join(COMMANDS)}",
              file=sys.stdout if args and args[0] in ("-h", "--help") else sys.stderr)
        return 0 if args and args[0] in ("-h", "--help") else 2
    root = top()
    try:
        if args[0] == "install":
            print(install(root))
        elif args[0] == "status":
            print({"ready": "The program for tree files is ready.", "old": "The program is there, in another version than the kit has now.",
                   "none": "The program is not here yet.", "python": f"The program needs Python {VERSION} or newer."}[state(root)])
        elif {"-h", "--help"} & set(args[1:]):
            if state(root) not in ("ready", "old"):
                raise TreeError("The program for tree files is not here yet: python3 tools/tree_file.py install")
            print(run(home(root), [COMMANDS[args[0]], "--help"]).stdout, end="")
        else:
            return work(args[0], args[1:], root)
        return 0
    except (ValueError, OSError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
