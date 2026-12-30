#!/usr/bin/env python3
"""Who counts as living, and a check that no living person is named in what goes out (stdlib Python 3.10+).

The rule stands in one place, the function `status`:
  - A person counts as living unless a record proves the death, or the person was born more than 110 years ago.
  - Nobody knows the birth year: living.
  - The birth year is only estimated: its latest possible value counts. "About 1915" can be 1925.
  - Only a child is known: the birth year of the child minus 12 is the latest possible birth year of the parent.
    In a tree file this holds only for a child by birth: an adoptive, foster or step-parent can be younger.
  - Nothing is known but a parent: the birth year of the parent plus 100 is the latest possible birth year of the child.
    In a tree file this holds only for a child by birth who has no date at all, and it goes on to the grandchildren.
  - A death that somebody only claims, with no record, does not count. In a tree file, a death counts when it
    has an exact date that is not in the future. "About 1990" and a death with no date are claims.
  - In a tree file, a burial or a cremation counts like a death. Nobody is born after their own baptism or death:
    with no birth year, "baptised in 1720" or "died about 1750" is enough.
  - A date in a tree file counts only when the tool can read all of it. "1410 AH" is a year of another calendar, and
    "nach 1850" has a word that the tool does not know: both count as no date. A bare year is a year of our calendar.

  python3 tools/living.py rule --born 1931 [--died 1999] [--death-record yes|no]   the answer, and why
  python3 tools/living.py add "Ingrid Solheim" "MacRae, Fiona"    put names on the private list ("Rinawati": a single name works too)
  python3 tools/living.py from-tree family.ged [--write]          propose the list from a tree file, by the rule
  python3 tools/living.py list [--show]                           how many names; the names only with --show
  python3 tools/living.py remove "Ingrid Solheim"                 take a name off; the list before it is kept
  python3 tools/living.py new                                     start again with an empty list, when the old one is gone for good
  python3 tools/living.py private data/family.json                a path that may name them: `coord.py check` passes over it
  python3 tools/living.py scan PATH... [--show] [--json]          where a name of the list stands in these files
  python3 tools/living.py canary                                  prove that the scan finds a made-up name

The list is `living-people.json` in the shared coordinator folder. Git never sees it, and no command sends it
anywhere. A report hides each name as `I... S...`, because a report gets shared. An agent uses `--show`,
`remove`, `new` and `private` only when the person asks for it. `coord.py check` runs the scan over the files that
Git tracks, and the guard (guard.py) refuses a web search that holds a name of the list.

A list that was here once and is gone (a drive that is away, iCloud) is not "no list": the check, the guard and
every change stop until it is back. The file `living-people.seen` beside it remembers that. It holds no name.

The scan finds a given name and the surname of one entry within a few words of each other, in either order.
Capital letters, accents, "van der" and "Surname, Given" make no difference. A single name (Rinawati) counts
wherever the word stands. In a script without spaces between words, such as Chinese or Thai, the signs of the
name count, also inside a longer text. It reads text files only, and it says which files it passed over. It cannot
know a nickname, a married name that is not on the list, the same name in another script or spelling, a name with an
ending of its language, a name written as one word (IngridSolheim), or a face in a photo. It looks for an initial with a surname (I. Solheim)
only when you ask (--initials), because many of the dead share it. It finds words and not people: a hit can be
a dead person of the same name, and a clean result is no proof. A person reads a page before it goes out.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

LIVING, NOT_LIVING = "living", "not living"
LIMIT = 110       # a person who was born more than this many years ago does not count as living
PARENT_AGE = 12   # a parent is at least this old when a child is born
PARENT_MOST = 100  # and at most this old
ABOUT = 10        # "about 1915" can be this many years later
NEAR = 4          # the given name is one of this many words before or after the surname
WINDOW = 160      # signs before and after a surname in which the scan looks for these words
SIGNS = 30        # the same in a script without spaces
MOST = 4_000_000  # a file with more bytes is passed over
LIST, BEFORE, SEEN, STAMP = "living-people.json", "living-people.before.json", "living-people.seen", "living-canary.json"
PARTICLES = frozenset("van von der den de del della di da dos das du la le het ten ter te zu af av y".split())
AFTER_NAME = re.compile(r",?\s+(?:jr|sr|ii|iii|iv)\.?$", re.I)  # "Erik Solheim, Jr." is Erik Solheim
NO_NAME = {"unknown", "living", "private", "nn", "unk"}  # what a tree file puts where a given name is missing
NOT_TEXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tif", ".tiff", ".bmp", ".heic", ".ico", ".jp2", ".pdf", ".zip", ".gz", ".mp3", ".mp4", ".m4a",
            ".wav", ".mov", ".woff", ".woff2", ".ttf", ".docx", ".xlsx", ".odt"}
ESTIMATED = re.compile(r"\b(?:abt|about|est|estimated|cal|calculated|circa|ca|c|around|say|prob|probably|wft)\b|\d s\b")
NOT_EXACT = re.compile(r"\b(?:bef|before|bet|between|and|or|from|to|int|aft|after)\b|\?")
# Every word that a date may hold. Another word can be the sign of another calendar (AH, Heisei), or "after" in another language.
# So a date with a word that is not here has no year. Never add a month that another calendar uses too, such as Mart, Nisan or Tammuz.
DATE_WORDS = frozenset(("""
    abt about est estimated cal calculated circa ca c around say prob probably wft bef before bet between and or from to int aft after
    ad ce bc bce gregorian julian early mid late spring summer autumn fall winter qtr quarter q st nd rd th of de
    i ii iii iv v vi vii viii ix x xi xii ber bre xber xbre
    jan feb mar apr may jun jul aug sep sept oct nov dec january february march april june july august september october november december
    januari februari maart mrt mei juni juli augustus oktober okt januar janner februar marz mrz mai dezember dez
    janvier janv fevrier fevr fev mars avril avr juin juillet juil aout septembre octobre novembre decembre
    enero ene febrero marzo abril abr mayo junio julio agosto ago septiembre setiembre octubre noviembre diciembre dic
    gennaio gen febbraio aprile maggio mag giugno giu luglio lug settembre set ottobre ott dicembre
    janeiro fevereiro marco maio junho julho setembro outubro out novembro dezembro maj augusti desember des marts
    stycznia lutego marca kwietnia maja czerwca lipca sierpnia wrzesnia pazdziernika listopada grudnia
    tammikuuta helmikuuta maaliskuuta huhtikuuta toukokuuta kesakuuta heinakuuta elokuuta syyskuuta lokakuuta marraskuuta joulukuuta
    января февраля марта апреля мая июня июля августа сентября октября ноября декабря г""").split())
SPAN = re.compile(r"(?<![\d/-])(\d{4})\s*([/\u2010-\u2015-])\s*(\d{4}|\d\d)(?!\d|-\d)")  # 1915-25 and 1915/1925, but not 1915-05-12
DATE_SIGNS = re.compile(r"[0-9a-zа-я\s.,/()?\u2010-\u2015-]*")
OUR_CALENDAR = re.compile(r"@#d(?:gregorian|julian)@")
BY_BIRTH = {"birth", "natural", "biological"}  # what a tree file says about a child by birth
OTHER_FORMS = ("ROMN", "FONE", "TRAN")  # the same name in another script

# Most scripts of Asia write a vowel as a mark on a letter. Such a mark belongs to the word.
MARK = "".join(chr(c) for c in range(0x483, 0xAC00) if unicodedata.category(chr(c))[0] == "M")
LETTER = rf"(?:[^\W\d_]|[{MARK}])"
WORD = re.compile(LETTER + "+")
SHORT = re.compile(rf"(?<!{LETTER})[^\W\d_](?!{LETTER}|\.)")  # a name of one letter, such as Ø. A letter with a dot is an initial
MARKS = re.compile("[\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u0670\u00ad\u200b-\u200f\u2060\ufeff]")  # what a writer may leave out: accents, the vowels of Hebrew and Arabic, signs that nobody sees
NO_SPACES = re.compile("[\u0e00-\u109f\u1100-\u11ff\u1780-\u17ff\u3005-\u312f\u3400-\u9fff\uac00-\ud7a3\uf900-\ufaff\U00020000-\U0003ffff]")  # Thai, Lao, Burmese, Khmer, Korean, Japanese, Chinese
ODD = str.maketrans({"ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th"})
CODED = re.compile(r"(?:%[0-9A-Fa-f]{2})+|\\u[0-9A-Fa-f]{4}")  # Ren%C3%A9 in a link, Ren\u00e9 in a JSON file
TAG = re.compile(r"<[^<>]*>")
EVENTS = {"BIRT": "born", "CHR": "baptised", "BAPM": "baptised", "DEAT": "died", "BURI": "died", "CREM": "died"}
GEDCOM = re.compile(r"\s*(\d+)\s+(?:(@[^@\s]+@)\s+)?(\w+)(?:\s(.*))?$")

Entry = dict[str, str]
Hit = dict[str, Any]


# ---------------------------------------------------------------------------
# The rule
# ---------------------------------------------------------------------------
def status(born: int | None = None, *, latest: int | None = None, child_born: int | None = None, parent_born: int | None = None,
           died: int | None = None, death_record: bool = False, today: int | None = None) -> tuple[str, str]:
    """The rule: ("living" or "not living", the reason in words). It reads nothing and asks nobody.

    `born` is a birth year from a record. `latest` is the latest possible birth year when the year is estimated.
    `child_born` and `parent_born` count only when neither is known. `death_record` says that a record proves the death."""
    today = today or datetime.now().year
    claim = ""
    if died is not None and died > today:
        claim = f" The death in {died} is in the future, so it does not count."
    elif death_record:
        return NOT_LIVING, "A record proves the death" + (f" in {died}." if died is not None else ".")
    elif died is not None:
        claim = f" The death in {died} is only claimed, so it does not count."
    year, how = born, ""
    if latest is not None and (born is None or latest > born):
        year, how = latest, " at the latest"
    if year is None:
        bounds = [(child_born - PARENT_AGE, f" at the latest (a child was born in {child_born}, and a parent is at least {PARENT_AGE} years old)")] if child_born is not None else []
        bounds += [(parent_born + PARENT_MOST, f" at the latest (a parent was born in {parent_born}, and a parent is at most {PARENT_MOST} years old)")] if parent_born is not None else []
        year, how = min(bounds, default=(None, ""))
    if year is None:
        return LIVING, "Nobody knows the birth year, so the person counts as living." + claim
    age = today - year
    if age > LIMIT:
        return NOT_LIVING, f"Born in {year}{how}: {age} years before {today}, and that is more than {LIMIT}."
    return LIVING, f"Born in {year}{how}: {age} years before {today}, and that is not more than {LIMIT}." + (claim or " No record proves a death.")


def latest_year(date: str) -> tuple[int | None, bool]:
    """(the latest possible year of a GEDCOM date, and if the date is exact). "AFT 1900" has no latest year, and
    neither has a date with a sign or a word that this tool does not know: it can be a year of another calendar."""
    text = OUR_CALENDAR.sub(" ", unicodedata.normalize("NFC", date).lower())
    text = text if text.isascii() else MARKS.sub("", unicodedata.normalize("NFD", text))
    text = re.sub(r"(?<=[a-zа-я])(?=\d)|(?<=\d)(?=[a-zа-я])", " ", text)  # "c1915"
    words = re.sub(r"(?<=\d) s\b", "", text.replace(".", ""))  # "1850s"
    if not DATE_SIGNS.fullmatch(text) or not DATE_WORDS.issuperset(re.findall("[a-zа-я]+", words)):
        return None, False
    years = [int(y) for y in re.findall(r"(?<![\d/])\d{3,4}(?!\d)", text)]
    if not years or "aft" in text:
        return None, False
    exact = not NOT_EXACT.search(text)
    for first, sign, second in SPAN.findall(text):
        begin, end = int(first), int(second if len(second) == 4 else first[:2] + second)
        end += 100 if begin % 100 == 99 and end == begin - 99 else 0  # 1699/00
        if end > begin and not (sign == "/" and end == begin + 1):  # 1731/32 is one year in two calendars
            years, exact = [*years, end], False
    if ESTIMATED.search(text):
        return max(years) + ABOUT, False
    return max(years), exact


# ---------------------------------------------------------------------------
# Names: how the scan reads them
# ---------------------------------------------------------------------------
def fold(text: str) -> str:
    """Small letters without accents, so that René, RENE and Ren%C3%A9 are one word. Every line stays in its place."""
    if "%" in text or "\\u" in text:
        def plain(found: re.Match[str]) -> str:
            sign = chr(int(found[0][2:], 16)) if found[0].startswith("\\") else urllib.parse.unquote(found[0], errors="replace")
            return sign.replace("\n", " ").replace("\r", " ")
        text = CODED.sub(plain, text)
    if text.isascii():
        return text.lower()
    return MARKS.sub("", unicodedata.normalize("NFKD", text.casefold())).translate(ODD)


def split_name(text: str) -> Entry | None:
    """"Ingrid Solheim", "Solheim, Ingrid" or "Ingrid /van der Berg/" as given name and surname. A single name (Rinawati)
    is a given name without a surname. Nothing if the scan cannot look for it: a surname alone (/Solheim/) or an initial."""
    text = AFTER_NAME.sub("", " ".join(text.split()))
    tree = re.match(r"([^/]*)/([^/]*)/(.*)", text)
    if tree and tree[2].strip():
        given, surname = tree[1] if tree[1].strip() else tree[3], tree[2]  # "/Wang/ Xiaoming": the surname comes first
    elif "," in text and not tree:
        surname, _, given = text.partition(",")
    else:
        words = (tree[1] if tree else text).split()
        at = len(words) - 1
        while at > 1 and fold(words[at - 1]) in PARTICLES:  # "Anna van der Berg": the surname begins at "van"
            at -= 1
        given, surname = (" ".join(words[:at]), " ".join(words[at:])) if at else (words[0], "")
    if not given.strip(" ,") and NO_SPACES.search(fold(surname)):  # /王小明/ is a whole name
        given, surname = surname, ""
    entry = {"given": given.strip(" ,"), "surname": surname.strip(" ,")}
    return entry if parts(entry) else None


def size(word: str) -> int:
    """The letters of a word, without its marks. A syllable of Korean is one letter."""
    return sum(unicodedata.category(c)[0] != "M" for c in unicodedata.normalize("NFC", word))


def parts(entry: Entry) -> tuple[str, set[str], set[str]] | None:
    """(the surname without "van der", the given names, their first letters), or nothing if the scan cannot look for this entry.
    A single name has the surname "". A given name of one letter is no word to look for, so the scan looks for the whole name."""
    given, surname = WORD.findall(fold(entry["given"])), WORD.findall(fold(entry["surname"]))
    whole = {w for w in given if (len(w) > 1 or NO_SPACES.search(w)) and w not in NO_NAME}
    words = {w for w in whole if w not in PARTICLES}
    if not surname:
        if entry["surname"].strip(" ,"):  # /?/ says that there is a surname and nobody knows it, so this is no single name
            return None
        return ("", words, set()) if any(size(w) > 1 for w in words) or len(words) > 1 else None
    core = [w for w in surname if w not in PARTICLES] or surname
    return (" ".join(core), words or whole, {w[0] for w in given}) if whole or SHORT.search(fold(entry["given"])) else None


def same(entry: Entry) -> str:
    """Two entries with the same words are one entry."""
    return " ".join(WORD.findall(fold(entry["given"]))) + " / " + " ".join(WORD.findall(fold(entry["surname"])))


def hidden(entry: Entry) -> str:
    """I... S... for a report that may be shared, and R... for a single name."""
    if not entry["surname"]:
        return f"{entry['given'][:1].upper()}..."
    surname = entry["surname"].split()
    last = next((w for w in surname if fold(w) not in PARTICLES), surname[0] if surname else "?")
    return f"{entry['given'][:1].upper()}... {last[:1].upper()}..."


def shown(entry: Entry) -> str:
    return f"{entry['surname']}, {entry['given']}" if entry["surname"] else entry["given"]


class Ready(NamedTuple):
    """What the scan looks for."""
    surnames: Any  # one pattern, or None
    table: dict[str, list[tuple[int, set[str], set[str]]]]  # surname -> (number of the entry, given names, their first letters)
    singles: Any  # one pattern, or None
    numbers: dict[str, list[int]]  # a single name, or a whole name with a given name of one letter -> numbers of the entries
    signs: list[tuple[int, str, Any]]  # script without spaces: (number, signs that must be there, pattern)


def in_signs(given: list[str], surname: list[str]) -> str:
    """The pattern for a script without spaces: 王小明, 小明 王, or both parts within a few signs of each other. A given name of
    one sign must stand beside the surname, because it is also a word of every other text."""
    whole = r"[\W_]{0,3}".join(map(re.escape, given))
    if not surname:
        return whole
    last, long = r"[\W_]{0,3}".join(map(re.escape, surname)), [re.escape(w) for w in given if size(w) > 1]
    first, gap = ("|".join(long), rf".{{0,{SIGNS}}}?") if long else (whole, r"[\W_]{0,12}")
    return rf"(?:{last}){gap}(?:{first})|(?:{first}){gap}(?:{last})"


def prepare(entries: list[Entry]) -> Ready:
    """One pattern for all surnames, and the entries of each surname. A surname counts only as a whole word, and so does a single name."""
    table: dict[str, list[tuple[int, set[str], set[str]]]] = {}
    numbers: dict[str, list[int]] = {}
    signs: list[tuple[int, str, Any]] = []
    for number, entry in enumerate(entries):
        found = parts(entry)
        if not found:
            continue
        surname, words, letters = found
        given = [w for w in WORD.findall(fold(entry["given"])) if w not in NO_NAME]
        if NO_SPACES.search(surname + "".join(given)):
            signs.append((number, max(surname.split() or given, key=len), re.compile(in_signs(given, surname.split()), re.S)))
        elif surname:
            last, core = WORD.findall(fold(entry["surname"])), surname.split()
            inside = last[last.index(core[0]):len(last) - last[::-1].index(core[-1])]
            for spelling in {surname, " ".join(inside)}:  # "garcia torre" and "garcia de la torre"
                table.setdefault(spelling, []).append((number, words, letters))
            for spelling in {" ".join(both) for some in (last, inside, core) for both in (given + some, some + given)} if not words else ():  # "ø eda" and "eda ø"
                numbers.setdefault(spelling, []).append(number)
        else:
            numbers.setdefault(" ".join(given), []).append(number)

    def whole(names: Iterable[str]) -> Any:
        some = "|".join(r"[\W_]{1,3}".join(map(re.escape, name.split())) for name in sorted(names, key=len, reverse=True))
        return re.compile(rf"(?<!{LETTER})(?=((?:{some})(?!{LETTER})))") if some else None

    return Ready(whole(table), table, whole(numbers), numbers, signs)


def find(text: str, entries: list[Entry], initials: bool = False, ready: Ready | None = None) -> list[tuple[int, int, str]]:
    """(line, number of the entry, "name" or "initial") for each place where a given name and the surname of one entry stand near each other,
    and for each place of a single name."""
    ready = ready or prepare(entries)
    if not (ready.table or ready.numbers or ready.signs):
        return []
    found: dict[tuple[int, int], str] = {}
    versions = [fold(text)]
    if "<" in text or "&" in text:  # a web page: the same text without its tags
        versions.append(fold(html.unescape(TAG.sub(lambda tag: " " + "\n" * tag[0].count("\n"), text))))
    for now in versions:
        for hit in ready.singles.finditer(now) if ready.singles else ():
            said = WORD.findall(hit[1])
            found.update({(now.count("\n", 0, hit.start()) + 1, number): "name" for many in range(1, len(said) + 1) for number in ready.numbers.get(" ".join(said[:many]), [])})
        for number, needed, signs in ready.signs:
            for hit in signs.finditer(now) if needed in now else ():
                found[(now.count("\n", 0, hit.start()) + 1, number)] = "name"
        line, at = 1, 0
        for hit in ready.surnames.finditer(now) if ready.surnames else ():
            begin, end = hit.start(1), hit.end(1)
            surname = WORD.findall(hit[1])  # "weber solheim" is also the place of an entry with the surname "weber"
            rows = [row for many in range(1, len(surname) + 1) for row in ready.table.get(" ".join(surname[:many]), [])]
            first, last = max(0, begin - WINDOW), min(len(now), end + WINDOW)  # a word that the window cuts does not count
            left = [w for w in WORD.finditer(now, first, begin) if w.start() > first or first == 0 or not WORD.match(now[first - 1])]
            right = [w for w in WORD.finditer(now, end, last) if w.end() < last or last == len(now) or not WORD.match(now[last])]
            line, at = line + now.count("\n", at, begin), begin
            for side in (left[::-1], right):
                seen = 0
                for word in side:
                    for number, given, letters in rows:
                        if word[0] in given:
                            found[(line, number)] = "name"
                        elif initials and seen < 2 and len(word[0]) == 1 and word[0] in letters and now[word.end():word.end() + 1] == ".":
                            found.setdefault((line, number), "initial")
                    seen += word[0] not in PARTICLES
                    if seen >= NEAR:
                        break
    return sorted((line, number, kind) for (line, number), kind in found.items())


# ---------------------------------------------------------------------------
# The private list
# ---------------------------------------------------------------------------
class ListGone(ValueError):
    """The list was here, or the caller expected it, and it is not there. Nothing was written."""

    def __init__(self) -> None:
        super().__init__(f"The list of living people ({LIST} in the coordinator folder) is not there. Its folder or drive may be away for a moment: bring it back and try "
                         f"again, or put its copy {BEFORE} in its place. Only the person decides that it is gone for good, and starts a new one: python3 tools/living.py new")


def home() -> Path:
    """The shared coordinator folder of this project, outside Git. A folder that is away is not made again: a new empty one would hide the list."""
    import coord
    named = os.environ.get("GENEALOGY_COORD_DIR")
    if named and not Path(named).expanduser().is_dir():
        raise ValueError("The coordinator folder that GENEALOGY_COORD_DIR names is not there. Nothing was changed. Its drive may be away: bring it back and try again. "
                         "If this is the first use, make the folder first.")
    return coord.coord_dir()


def was_here(folder: Path) -> bool:
    """Was there ever a list in this folder? The copy from before a removal also says so."""
    return (folder / SEEN).exists() or (folder / BEFORE).exists()


def remember(folder: Path) -> None:
    """When a list is here, leave a mark. If its file is gone later, that is not the same as "no list yet"."""
    if (folder / LIST).is_file() and not (folder / SEEN).exists():
        try:
            (folder / SEEN).write_text(f"A list of living people was made here. If {LIST} is gone, the kit stops until it is back.\n", encoding="utf-8")
        except OSError:  # a folder that nobody may write to: the list itself still counts
            pass


def load(folder: Path, expected: bool | None = None) -> dict[str, Any]:
    """The file of the list. No file is an empty list, but a list that was here and is gone raises ListGone.
    `expected=True` always wants the file, and `expected=False` never does. A file that cannot be read stops the work: a broken list protects nobody."""
    try:
        found = json.loads((folder / LIST).read_text(encoding="utf-8"))  # one step: a file cannot go away between a look and the reading
        return {"names": [{"given": str(row["given"]), "surname": str(row["surname"])} for row in found["names"]],
                "private": [str(p) for p in found.get("private", [])]}
    except (FileNotFoundError, NotADirectoryError):
        if expected or expected is None and was_here(folder):
            raise ListGone() from None
        return {"names": [], "private": []}
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise ValueError(f"The list of living people ({LIST} in the coordinator folder) cannot be read ({type(err).__name__}). "
                         f"Repair the file by hand, or put its copy {BEFORE} in its place.") from err


def names(folder: Path) -> list[Entry]:
    return load(folder)["names"]


def save(folder: Path, change: Callable[[dict[str, Any]], None], expected: bool | None = None) -> tuple[int, int]:
    """Change the list under a lock, and put the new file in place in one step. (how many names before, how many now)

    A list that was here and is away (iCloud, a drive) raises ListGone, and nothing is written. A program that knows of a
    list says `expected=True`, which also holds when its whole folder is away. `expected=False` starts a new list in the
    place of one that is gone: only after the person said so."""
    import coord
    path = folder / LIST
    if expected and not folder.is_dir():
        raise ListGone()  # the lock would make the folder again, and a new empty folder can hide that a drive is away
    with coord.file_lock(folder / "living-people.lock"):
        now = load(folder, expected)
        before = len(now["names"])
        change(now)
        if len(now["names"]) < before:  # nothing is lost: the list as it was before the last removal stays beside it
            shutil.copy2(path, folder / BEFORE)
        now["names"].sort(key=lambda e: fold(shown(e)))
        tmp = path.with_suffix(".tmp")
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as out:  # only you can read it
            out.write(json.dumps(now, indent=2, ensure_ascii=False) + "\n")
        tmp.replace(path)
        remember(folder)
    return before, len(now["names"])


def add(folder: Path, entries: list[Entry], expected: bool | None = None) -> int:
    """Put these names on the list. A name that is there already is not added again. Returns how many are new. `expected`: see save()."""
    def change(now: dict[str, Any]) -> None:
        known = {same(e) for e in now["names"]}
        for entry in entries:
            if same(entry) not in known:
                known.add(same(entry))
                now["names"].append(entry)
    before, after = save(folder, change, expected)
    return after - before


# ---------------------------------------------------------------------------
# A tree file
# ---------------------------------------------------------------------------
def read_tree(text: str) -> dict[str, dict[str, Any]]:
    """The people of a GEDCOM file: names, dates of birth and of death, children by birth. It reads only INDI, NAME and its other
    forms, BIRT, CHR, BAPM, DEAT, BURI, CREM, DATE, ADOP, FAMC, PEDI, FAMS and CHIL, and passes over a line that it does not understand."""
    people: dict[str, dict[str, Any]] = {}
    families: dict[str, list[str]] = {}
    links: dict[tuple[str, str], set[str]] = {}  # (child, family) -> what the file says about this link
    adopted: set[str] = set()
    now: Any = None
    own = link = kind = event = ""
    for row in text.splitlines():
        line = GEDCOM.match(row.lstrip("\ufeff"))
        if not line:
            continue
        level, key, tag, value = int(line[1]), line[2], line[3].upper(), (line[4] or "").strip()
        if level == 0:
            own, kind, event = key, (tag if key else ""), ""
            now = people.setdefault(key, {"names": [], "born": [], "baptised": [], "died": [], "famc": [], "fams": [], "children": set()}) if kind == "INDI" else \
                families.setdefault(key, []) if kind == "FAM" else None
        elif level == 1 and now is not None:
            event, link = (EVENTS.get(tag, "") if kind == "INDI" else ""), (value if tag in ("FAMC", "CHIL", "NAME") else "")
            if kind == "INDI" and tag == "ADOP":
                adopted.add(own)
            if kind == "FAM" and tag == "CHIL":
                now.append(value)
            elif kind == "INDI" and tag == "NAME":
                now["names"].append(value)
            elif kind == "INDI" and tag in ("FAMC", "FAMS"):
                now[tag.lower()].append(value)
            elif event == "died":
                now["died"].append("")  # a death without a date is only a claim
        elif level == 2 and event and tag == "DATE" and now is not None:
            now[event].append(value)
        elif level == 2 and link and value and tag in ("PEDI", "_FREL", "_MREL"):
            links.setdefault((own, link) if kind == "INDI" else (link, own), set()).add(value.lower())
        elif level == 2 and link and tag in OTHER_FORMS and kind == "INDI":
            now["names"].append(value)

    def by_birth(child: str, family: str) -> bool:
        said = links.get((child, family))
        return said <= BY_BIRTH if said else child not in adopted

    parents: dict[str, list[str]] = {}
    for key, person in people.items():
        for family in person["fams"]:
            parents.setdefault(family, []).append(key)
            person["children"].update(c for c in families.get(family, []) if c in people and by_birth(c, family))
    for key, person in people.items():  # a file that names the family only at the child
        for family in person["famc"]:
            for parent in parents.get(family, []) if by_birth(key, family) else []:
                people[parent]["children"].add(key)
    return people


def living_in(people: dict[str, dict[str, Any]], today: int | None = None) -> dict[str, int | None]:
    """The people of `read_tree` who count as living by the rule: number in the file -> latest possible birth year."""
    today = today or datetime.now().year
    known: dict[str, int | None] = {}
    whole: dict[str, int | None] = {}
    parents: dict[str, list[str]] = {}
    for key in sorted(people):
        for child in people[key]["children"]:
            parents.setdefault(child, []).append(key)

    def latest(key: str) -> int | None:
        """The latest possible birth year. Only for a person without a date of their own, a parent counts too."""
        if key not in whole:
            whole[key] = own(key)
            if not any(people[key]["born"] + people[key]["baptised"] + people[key]["died"]):
                bounds = [year + PARENT_MOST for parent in parents.get(key, []) if (year := latest(parent)) is not None]
                whole[key] = min([*bounds, *([] if whole[key] is None else [whole[key]])], default=None)
        return whole[key]

    def own(key: str) -> int | None:
        """The same without the parents: from the birth, or else from the baptism, the oldest child and the death. A circle in the file gives nothing."""
        if key not in known:
            known[key] = None
            years = [latest_year(d)[0] for d in people[key]["born"]]
            bounds = [year - PARENT_AGE for child in sorted(people[key]["children"]) if (year := own(child)) is not None]
            bounds += [year for d in people[key]["baptised"] + people[key]["died"] if (year := latest_year(d)[0]) is not None and year <= today]
            known[key] = max(years) if years and None not in years else min(bounds) if bounds else None  # type: ignore[type-var]
        return known[key]

    found: dict[str, int | None] = {}
    for key, person in people.items():
        deaths = [latest_year(d) for d in person["died"] if d]
        proved = any(exact and year is not None and year <= today for year, exact in deaths)
        if status(latest=latest(key), death_record=proved, today=today)[0] == LIVING:
            found[key] = latest(key)
    return found


def from_tree(text: str, today: int | None = None) -> dict[str, Any]:
    """Who counts as living in a tree file, by the rule. The names are in the answer, so the caller decides what a person sees."""
    people = read_tree(text)
    out: dict[str, Any] = {"people": len(people), "living": 0, "no_birth": 0, "claimed": 0, "nameless": 0, "single": 0, "names": []}
    seen: set[str] = set()
    for key, year in living_in(people, today).items():
        person = people[key]
        out["living"] += 1
        out["no_birth"] += year is None
        out["claimed"] += bool(person["died"])
        entries = [e for e in map(split_name, person["names"]) if e]
        out["nameless"] += not entries
        for entry in entries:
            if same(entry) not in seen:
                seen.add(same(entry))
                out["single"] += not entry["surname"]
                out["names"].append(entry)
    return out


def text_of(path: Path) -> str:
    """A tree file comes in more than one alphabet. A sign that cannot be read becomes a question mark."""
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


# ---------------------------------------------------------------------------
# The scan
# ---------------------------------------------------------------------------
def walk(paths: Iterable[Path]) -> Iterable[Path]:
    """Each file in these files and folders. The folder of Git itself is not a part of what goes out."""
    for top in paths:
        for path in sorted(top.rglob("*")) if top.is_dir() else [top]:
            if (path.is_file() or path.is_symlink()) and not {".git", "__pycache__", "node_modules"} & set(path.parts):
                yield path


def in_git(root: Path) -> list[Path]:
    """The files that Git tracks in this folder, or all its files if Git does not know it."""
    try:
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False).stdout
    except OSError:
        tracked = b""
    return [root / os.fsdecode(rel) for rel in tracked.split(b"\0") if rel] if tracked else list(walk([root]))


def scan(files: Iterable[Path], entries: list[Entry], base: Path | None = None, initials: bool = False) -> tuple[list[Hit], list[dict[str, str]], int]:
    """(hits, files that were passed over and why, how many files were read). Line 0 is the name of the file itself."""
    ready = prepare(entries)
    hits: list[Hit] = []
    skipped: list[dict[str, str]] = []
    count = 0
    for path in files:
        if not (path.is_file() or path.is_symlink()):  # Git still lists a file that is gone
            continue
        name = (path.relative_to(base) if base else path).as_posix().encode("utf-8", "backslashreplace").decode("utf-8")
        hits += [{"file": name, "line": 0, "entry": number, "kind": kind} for _, number, kind in find(name.replace("\n", " "), entries, initials, ready)]
        why, data = "", b""
        try:
            if path.is_symlink():
                why = "a link"
            elif path.suffix.lower() in NOT_TEXT:
                why = "not text"
            elif path.stat().st_size > MOST:
                why = f"more than {MOST // 1_000_000} MB"
            else:
                data = path.read_bytes()
                why = "not text" if b"\0" in data[:4096] else ""
        except OSError:
            why = "cannot be read"
        if why:
            skipped.append({"file": name, "why": why})
            continue
        count += 1
        hits += [{"file": name, "line": line, "entry": number, "kind": kind} for line, number, kind in find(data.decode("utf-8", errors="replace"), entries, initials, ready)]
    return hits, skipped, count


def place(hit: Hit) -> str:
    return f"{hit['file']}:{hit['line']}" if hit["line"] else f"{hit['file']} (the name of the file)"


def passed_over(skipped: list[dict[str, str]]) -> str:
    """One sentence about the files that the scan did not read. A big file gets its name: a person must look at it."""
    kinds: dict[str, int] = {}
    for row in skipped:
        kinds[row["why"]] = kinds.get(row["why"], 0) + 1
    big = [row["file"] for row in skipped if row["why"].startswith("more than") or row["why"] == "cannot be read"]
    return ("Passed over: " + ", ".join(f"{n} file(s) {why}" for why, n in sorted(kinds.items())) + "." + (f" Look at these yourself: {', '.join(big[:10])}" if big else "")) if skipped else ""


def check(root: Path, folder: Path) -> tuple[list[str], list[str]]:
    """For `coord.py check`: (errors, notes) about the files that Git tracks. The names stay hidden."""
    files = in_git(root)
    errors = [f"THE LIST OF LIVING PEOPLE IS IN GIT: {p.relative_to(root).as_posix()}. Take it out (git rm --cached) and keep it in the coordinator folder."
              for p in files if p.name in (LIST, BEFORE)]
    remember(folder)  # also for a list from before this mark
    now = load(folder)
    if not now["names"]:
        return errors, ['No list of living people yet, so no file was checked for their names. Make one: python3 tools/living.py add "Given Surname" (or: from-tree FILE.ged --write)']
    private = now["private"]
    kept = {p for p in files if any(rel == path or rel.startswith(path + "/") for rel in [p.relative_to(root).as_posix()] for path in private)}
    hits, skipped, count = scan([p for p in files if p not in kept], now["names"], root)
    errors += [f"LIVING PERSON ({hidden(now['names'][h['entry']])}): {place(h)}" for h in hits]
    notes = [f"{count} file(s) checked for the names of {len(now['names'])} living people. {passed_over(skipped)}".strip()]
    if kept:
        notes.append(f"{len(kept)} file(s) not checked: a person said that these paths may name living people ({', '.join(private)}).")
    if not tested(folder)[0]:
        notes.append(tested(folder)[1])
    return errors, notes


# ---------------------------------------------------------------------------
# The control: does the scan find a name that is there?
# ---------------------------------------------------------------------------
def tool() -> str:
    """A mark of this file. A test of an older version of the scan says nothing about this one."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def tested(folder: Path) -> tuple[bool, str]:
    """(did the scan pass its test here, and the sentence for a person)"""
    try:
        stamp = json.loads((folder / STAMP).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stamp = {}
    if not isinstance(stamp, dict) or stamp.get("tool") != tool():
        return False, f"Nobody has tested the scan here{' since the tool changed' if stamp else ''}. Test it: python3 tools/living.py canary"
    try:
        day = datetime.fromisoformat(str(stamp.get("when"))).astimezone().date().isoformat()  # the day on this computer
    except ValueError:
        day = "a day that nobody wrote down"
    if not stamp.get("passed"):
        return False, f"The last test of the scan failed ({day}). Run it again: python3 tools/living.py canary"
    return True, f"The scan passed its test on {day} (canary)."


def canary(folder: Path | None = None) -> list[str]:
    """Plant a made-up name in a temporary folder, and return what the scan did wrong: nothing is a pass.
    It reads neither the real list nor the project. Only the result goes into `folder`."""
    given, surname = ("".join(secrets.choice("bdfgklmnprstvz") + secrets.choice("aeiou") for _ in range(4)).title() for _ in "12")  # a name that nobody has
    person = {"given": given, "surname": surname}
    forms = {"plain.txt": (f"A letter from {given} {surname} came on Monday.\n", "the plain name"),
             "index.csv": (f'name,year\n"{surname}, {given}",\n', "Surname, Given"),
             "page.html": (f'<table><tr>\n<td class="given first">{given}</td>\n<td class="family last sort key">{surname}</td>\n</tr></table>\n', "the name inside HTML")}
    clean = (f"The {surname}s moved away.\n{given} is a made-up given name. Nobody in this file has it together with the other made-up word, "
             f"and that word is {surname}.\n")
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        box, shared = Path(tmp) / "pages", Path(tmp) / "list"
        box.mkdir()
        shared.mkdir()
        (shared / LIST).write_text(json.dumps({"names": [person]}), encoding="utf-8")
        for name, (text, _) in {**forms, "clean.txt": (clean, "")}.items():
            (box / name).write_text(text, encoding="utf-8")
        hits, _, count = scan(walk([box]), names(shared), box)
        where = {hit["file"] for hit in hits}
        problems += [f"The scan did not find {what} ({name})." for name, (_, what) in forms.items() if name not in where]
        problems += ["The scan found a name in the clean file."] * ("clean.txt" in where) + ["The scan did not read all four files."] * (count != 4)
    if folder:
        import coord
        coord.write_json(folder / STAMP, {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), "passed": not problems, "tool": tool()})
    return problems


# ---------------------------------------------------------------------------
# The commands
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("rule", help="does this person count as living, and why")
    a.add_argument("--born", type=int, help="the birth year from a record")
    a.add_argument("--latest", type=int, help="the latest possible birth year, when the year is only estimated")
    a.add_argument("--child-born", type=int, help="the birth year of a child, when the birth year is not known")
    a.add_argument("--parent-born", type=int, help="the birth year of a parent by birth, when the birth year is not known")
    a.add_argument("--died", type=int, help="the year of the death")
    a.add_argument("--death-record", choices=["yes", "no"], default="no", help="yes: a record proves the death")
    a.add_argument("--today", type=int, help="the year that counts as today")
    a = sub.add_parser("add", help='put names on the list: "Given Surname", or "Surname, Given" for a surname of more than one word')
    a.add_argument("names", nargs="+")
    a = sub.add_parser("remove", help="take names off the list; only when the person asks for it")
    a.add_argument("names", nargs="+")
    a = sub.add_parser("list", help="how many names are on the list")
    a = sub.add_parser("new", help="start again with an empty list, when the old one is gone for good; only when the person asks for it")
    a = sub.add_parser("private", help="say that a path of the project may name living people, so `coord.py check` passes over it")
    a.add_argument("paths", nargs="+")
    a.add_argument("--undo", action="store_true", help="check these paths again")
    a = sub.add_parser("from-tree", help="propose the list from a GEDCOM file, by the rule")
    a.add_argument("file", type=Path)
    a.add_argument("--write", action="store_true", help="put the names on the list")
    a.add_argument("--today", type=int)
    a = sub.add_parser("scan", help="where a name of the list stands in these files and folders")
    a.add_argument("paths", nargs="+", type=Path)
    a.add_argument("--initials", action="store_true", help="also an initial with the surname (I. Solheim); many hits will be dead people")
    sub.add_parser("canary", help="prove that the scan finds a made-up name in three forms, and nothing in a clean file")
    for name, command in sub.choices.items():
        command.add_argument("--json", action="store_true")
        if name in ("list", "from-tree", "scan"):
            command.add_argument("--show", action="store_true", help="print the names; only when the person asks for it")
    args = p.parse_args(argv)
    try:
        return run(args)
    except (ValueError, OSError) as err:
        print(f"ERROR: {'Nothing was changed. ' if isinstance(err, ListGone) else ''}{err}", file=sys.stderr)
        return 2


def alone(count: int) -> str:
    """What a single name on the list means."""
    return (f" {count:,} of them is a single name" if count == 1 else f" {count:,} of them are single names") + (
        ", without a surname. The scan and the guard stop wherever that word stands, also for other people. If the person has a surname, take the single name off and put the whole name on the list.") if count else ""


def say(args: argparse.Namespace, data: dict[str, Any], text: str) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else text)


def run(args: argparse.Namespace) -> int:
    if args.cmd == "rule":
        result, why = status(args.born, latest=args.latest, child_born=args.child_born, parent_born=args.parent_born, died=args.died, death_record=args.death_record == "yes", today=args.today)
        if "only claimed" in why:
            why += " When a record proves it, say: --death-record yes"
        say(args, {"result": result, "why": why}, f"{result}\n{why}")
        return 0
    folder = home()
    remember(folder)
    if args.cmd in ("add", "remove"):
        entries = [split_name(text) for text in args.names]
        if None in entries:
            print('Give a whole given name and the surname, as "Ingrid Solheim" or "Solheim, Ingrid", or a single name, as "Rinawati". An initial is not enough: '
                  "it would stop every I. Solheim, dead or living. Nothing was changed.", file=sys.stderr)
            return 2
        if args.cmd == "add":
            new = add(folder, entries)  # type: ignore[arg-type]
            total = len(names(folder))
            say(args, {"added": new, "names": total}, f"Added {new} name(s). The list of living people holds {total} now. It is in the coordinator folder, where Git never looks." + alone(sum(not e["surname"] for e in entries if e)))
            return 0
        gone = {same(e) for e in entries if e}
        before, after = save(folder, lambda now: now.update(names=[e for e in now["names"] if same(e) not in gone]), expected=True)
        missing = len(gone) - (before - after)
        say(args, {"removed": before - after, "not_on_the_list": missing, "names": after},
            f"Removed {before - after} name(s). The list holds {after} now." + (f" The list as it was before is in {BEFORE}, in the same folder." if before > after else "")
            + (f" {missing} name(s) were not on the list. See the names: python3 tools/living.py list --show" if missing else ""))
        return 1 if missing else 0
    if args.cmd == "private":
        paths = [Path(text).as_posix() for text in args.paths]
        if any(Path(text).is_absolute() or ".." in Path(text).parts or text in ("", ".") for text in paths):
            print("Give paths inside the project, such as data/family.json or notes/. The whole project cannot be private here. Nothing was changed.", file=sys.stderr)
            return 2
        save(folder, lambda now: now.update(private=sorted((set(now["private"]) - set(paths)) if args.undo else {*now["private"], *paths})), expected=args.undo or None)
        kept = load(folder)["private"]
        say(args, {"private": kept}, "`coord.py check` passes over " + (f"these paths: {', '.join(kept)}. Keep them behind a password. `scan` still reads them." if kept else "no path now."))
        return 0
    if args.cmd == "new":
        if (folder / LIST).exists():
            print(f"There is a list with {len(names(folder))} name(s). `new` is only for a list that is gone. Nothing was changed.", file=sys.stderr)
            return 2
        save(folder, lambda now: None, expected=False)
        say(args, {"names": 0}, 'An empty list is in place. Put the names on it: python3 tools/living.py add "Given Surname" (or: from-tree FILE.ged --write)'
            + (f"\nThe copy {BEFORE} still holds names of the old list." if (folder / BEFORE).is_file() else ""))
        return 0
    if args.cmd == "list":
        now = load(folder)
        data: dict[str, Any] = {"names": len(now["names"]), "private": now["private"], "tested": tested(folder)[0]}
        lines = [f"The list of living people holds {len(now['names'])} name(s). It is in the coordinator folder, where Git never looks."]
        if args.show:
            data["shown"] = now["names"]
            lines += [f"  {shown(e)}" for e in now["names"]]
        elif now["names"]:
            lines.append("See the names: --show (an agent does that only when the person asks for it).")
        else:
            lines.append('Put a name on it: python3 tools/living.py add "Given Surname" (or: from-tree FILE.ged --write)')
        lines += [f"`coord.py check` passes over: {', '.join(now['private'])}"] * bool(now["private"]) + [tested(folder)[1]]
        say(args, data, "\n".join(lines))
        return 0
    if args.cmd == "from-tree":
        if not args.file.is_file():
            print(f"There is no file {args.file}. Any genealogy program or site can export a tree file, as GEDCOM (.ged).", file=sys.stderr)
            return 2
        found = from_tree(text_of(args.file), args.today)
        if not found["people"]:
            print(f"{args.file.name} holds no people that this tool can read. Is it a GEDCOM file (.ged)?", file=sys.stderr)
            return 2
        entries = found.pop("names")
        lines = [f"{args.file.name}: {found['people']:,} people. Living by the rule: {found['living']:,}."
                 + (f" For {found['no_birth']:,} of them nobody knows the birth year." if found["no_birth"] else "")
                 + (f" {found['claimed']:,} of them have a death that no exact date proves." if found["claimed"] else ""),
                 f"{len(entries):,} name(s) for the list." + (f" {found['nameless']:,} living people have no whole name in the file, so the scan cannot look for them." if found["nameless"] else "")
                 + alone(found["single"])]
        data = {**found, "names": len(entries)}
        if args.show:
            data["shown"] = entries
            lines += [f"  {shown(e)}" for e in entries]
        if args.write:
            data["added"] = add(folder, entries)
            lines.append(f"Added {data['added']} name(s). The list of living people holds {len(names(folder))} now.")
        elif entries:
            lines.append(f"Nothing was written. Put them on the list: python3 tools/living.py from-tree {args.file} --write")
        say(args, data, "\n".join(lines))
        return 0
    if args.cmd == "scan":
        entries = names(folder)
        missing = [str(path) for path in args.paths if not path.exists()]
        if missing or not entries:
            print(f"There is no {missing[0]}." if missing else 'There is no list of living people yet, so the scan has nothing to look for. Make one: python3 tools/living.py add "Given Surname" '
                  "(or: from-tree FILE.ged --write)", file=sys.stderr)
            return 2
        hits, skipped, count = scan(walk(args.paths), entries, initials=args.initials)
        name = shown if args.show else hidden
        rows = [{"file": h["file"], "line": h["line"], "name": name(entries[h["entry"]]), "kind": h["kind"]} for h in hits]
        lines = [f"  {place(row):<40} {row['name']}{'  (only an initial)' if row['kind'] == 'initial' else ''}" for row in rows]
        lines.append(f"{len(rows)} place(s) in {len({row['file'] for row in rows})} file(s) name a living person. Read each one: a hit can be a dead person of the same name."
                     if rows else "No name of the list was found. That is no proof: the scan cannot know a nickname or a face in a photo.")
        lines += [f"{count} file(s) read, for {len(entries)} name(s).", *filter(None, [passed_over(skipped)]), tested(folder)[1]]
        say(args, {"files": count, "names": len(entries), "hits": rows, "skipped": skipped, "tested": tested(folder)[0]}, "\n".join(lines))
        return 1 if rows else 0
    problems = canary(folder)
    say(args, {"passed": not problems, "problems": problems},
        "\n".join(problems + ["The scan FAILED its test, so a clean result means nothing now. Get the kit again (this file may be damaged) and run the test once more."]) if problems else
        "The scan found a made-up name in all three forms (plain, \"Surname, Given\", inside HTML), and nothing in a clean file.\n"
        "The test used a temporary folder. It did not read or change your list or your project.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
