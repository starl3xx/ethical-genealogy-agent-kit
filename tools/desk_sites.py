#!/usr/bin/env python3
"""How to ask each archive that only a person may search (stdlib Python 3.10+).

Every archive reads a search in its own way. This table turns one set of facts (names, years,
place, spellings) into what each archive understands: a link that already holds the search, a
search line to paste, or the values for a form. It also says what the archive cannot use, so
that no fact gets lost in silence.

Nothing here opens a website. `python3 tools/desk.py sites` prints the table.

Rules for a change:
  - Take a rule for signs (`?`, `*`, NEAR/3) from a page you read, and give that page as the source.
  - `link` says how sure the link form is: "published" (someone showed a working example),
    "in use" (we use it, but found no public guide), or "none" (the archive has no such link).
  - Never put a real person, a newspaper number or a town archive here. A task holds those.
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Callable
from urllib.parse import quote, urlencode, urlsplit

try:
    from coord import PEOPLE_ONLY
except ImportError:  # this file and desk.py used without coord.py
    PEOPLE_ONLY = {}

CHECKED = "2026-12-28"

# Every fact a search can hold, with the words that a person sees.
FIELDS: dict[str, str] = {
    "given": "first name",
    "surname": "surname",
    "also": "other spellings of the surname",
    "sex": "man or woman",
    "event": "kind of event",
    "from": "first date",
    "to": "last date",
    "place": "place",
    "spouse_given": "first name of the husband or wife",
    "spouse_surname": "surname of the husband or wife",
    "father_given": "first name of the father",
    "father_surname": "surname of the father",
    "mother_given": "first name of the mother",
    "mother_surname": "surname of the mother",
    "words": "other words",
    "paper": "newspaper",
    "paper_id": "number of the newspaper on the site",
    "host": "address of the town's archive",
    "collection": "number of the collection",
    "film": "film number",
    "image": "image number",
    "cemetery_id": "number of the cemetery on the site",
    "location_id": "number of the place on the site",
    "book": "book or register",
    "url": "link",
    "line": "search line",
}
EVENTS = ("birth", "marriage", "death")
SEXES = ("woman", "man")

US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
    "connecticut": "CT", "delaware": "DE", "district of columbia": "DC", "florida": "FL", "georgia": "GA",
    "hawaii": "HI", "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
    "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
    "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY",
}

# NewspaperArchive state numbers, read from each state's location page on 2026-12-28.
NEWSPAPERARCHIVE_STATES = {
    "alabama": "2", "alaska": "3", "arizona": "6", "arkansas": "7", "california": "14", "colorado": "20",
    "connecticut": "21", "delaware": "22", "district of columbia": "23", "florida": "28", "georgia": "29",
    "hawaii": "34", "idaho": "36", "illinois": "37", "indiana": "38", "iowa": "39", "kansas": "41",
    "kentucky": "42", "louisiana": "45", "maine": "46", "maryland": "49", "massachusetts": "50", "michigan": "52",
    "minnesota": "56", "mississippi": "57", "missouri": "58", "montana": "59", "nebraska": "62", "nevada": "63",
    "new hampshire": "64", "new jersey": "65", "new mexico": "66", "new york": "67", "north carolina": "68",
    "north dakota": "69", "ohio": "73", "oklahoma": "74", "oregon": "75", "pennsylvania": "77", "rhode island": "82",
    "south carolina": "87", "south dakota": "88", "tennessee": "93", "texas": "94", "utah": "96", "vermont": "98",
    "virginia": "100", "washington": "101", "west virginia": "102", "wisconsin": "103", "wyoming": "104",
}

COUNTRIES = {
    "england", "wales", "scotland", "ireland", "northern ireland", "channel islands", "isle of man", "united states", "canada",
    "germany", "austria", "switzerland", "poland", "serbia", "slovenia", "luxembourg", "france", "belgium", "netherlands",
    "italy", "norway", "sweden", "denmark", "finland", "spain", "portugal", "hungary", "ukraine", "russia", "lithuania",
    "australia", "new zealand", "mexico",
}
SAME_COUNTRY = {"usa": "united states", "u.s.a.": "united states", "us": "united states", "united states of america": "united states",
                "the netherlands": "netherlands", "holland": "netherlands", "deutschland": "germany", "italia": "italy",
                "österreich": "austria", "norge": "norway", "sverige": "sweden", "danmark": "denmark"}
BRITISH = ("england", "wales", "scotland")

# An agent can do these itself, so they do not belong on a person's list without a reason.
AGENTS_CAN = {
    "openarchieven.nl": "the open-archives-and-books skill",
    "openarch.nl": "the open-archives-and-books skill",
    "delpher.nl": "the dutch-flemish-benelux-genealogy skill",
    "archive.org": "tools/loc_bridge.py ia-loc, or the open-archives-and-books skill",
    "catalog.archives.gov": "tools/archive_apis.py nara",
    "1950census.archives.gov": "the us-vital-census-bridge skill",
    "thegazette.co.uk": "the open-archives-and-books skill",
    "tile.loc.gov": "tools/loc_bridge.py iiif",
    "govinfo.gov": "tools/archive_apis.py govinfo",
}


# ---------------------------------------------------------------------------
# The facts of one search
# ---------------------------------------------------------------------------
DATE_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?$")


def _date(text: str, last: bool) -> date:
    m = DATE_RE.match(text)
    if not m:
        raise ValueError(f"A date must look like 1865, 1865-04 or 1865-04-15, not {text!r}")
    year, month, day = int(m[1]), int(m[2] or (12 if last else 1)), m[3]
    try:
        return date(year, month, int(day) if day else (calendar.monthrange(year, month)[1] if last else 1))
    except (ValueError, calendar.IllegalMonthError) as err:
        raise ValueError(f"There is no such date: {text}") from err


def web_link(text: str) -> str:
    """The link, if it is a plain https address. A link on the desk gets clicked, so nothing else may pass."""
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname or parts.username or re.search(r"[\s<>\"\\]", text):
        raise ValueError(f"A link must be a plain https:// address, not {text!r}")
    return text


def clean(raw: dict[str, Any]) -> dict[str, Any]:
    """The filled-in facts only, checked. Raises ValueError with a sentence for the person or agent."""
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in FIELDS:
            raise ValueError(f"Unknown fact: {key}. Known: {', '.join(FIELDS)}")
        if key == "also":
            parts = value if isinstance(value, list) else re.split(r"[,|]", str(value or ""))
            words = [w for w in dict.fromkeys(" ".join(str(p).split()) for p in parts) if w]
            if words:
                out[key] = words
            continue
        text = " ".join(str(value if value is not None else "").split())
        if text:
            out[key] = text
    if len(str(out)) > 6000:
        raise ValueError("This search is too long")
    if "event" in out and out["event"] not in EVENTS:
        raise ValueError(f"event must be one of {', '.join(EVENTS)}")
    if "sex" in out and out["sex"] not in SEXES:
        raise ValueError(f"sex must be one of {', '.join(SEXES)}")
    if "to" in out and "from" not in out:
        raise ValueError("A last date needs a first date")
    if "from" in out:
        out.setdefault("to", out["from"])
        if _date(out["from"], False) > _date(out["to"], True):
            raise ValueError("The first date is after the last date")
    if "also" in out:
        out["also"] = [w for w in out["also"] if w.lower() != out.get("surname", "").lower()]
        if not out["also"]:
            del out["also"]
    if "url" in out:
        web_link(out["url"])
    for key in ("film", "image", "collection", "paper_id", "cemetery_id"):
        if key in out and not re.fullmatch(r"\d{1,12}", out[key]):
            raise ValueError(f"The {FIELDS[key]} must be a number, not {out[key]!r}")
    if out.get("image") and int(out["image"]) < 1:
        raise ValueError("Count images from 1, as the page shows them")
    if "location_id" in out and not re.fullmatch(r"(city|county|state|country)_\d+", out["location_id"]):
        raise ValueError("location_id must look like county_123 (take it from the address of a search on the site)")
    return out


def days(s: dict[str, Any]) -> tuple[date, date] | None:
    return (_date(s["from"], False), _date(s["to"], True)) if "from" in s else None


def years(s: dict[str, Any]) -> tuple[int, int] | None:
    span = days(s)
    return (span[0].year, span[1].year) if span else None


def whole_years(s: dict[str, Any]) -> bool:
    return len(s.get("from", "")) == 4 and len(s.get("to", "")) == 4


def span_text(s: dict[str, Any]) -> str:
    if "from" not in s:
        return ""
    return s["from"] if s["from"] == s["to"] else f"{s['from']} to {s['to']}"


def in_words(s: dict[str, Any]) -> str:
    """The dates as a person writes them: 1 Feb 1931 to 28 Feb 1931."""
    def one(text: str) -> str:
        year, *rest = text.split("-")
        return " ".join([*(str(int(r)) for r in rest[1:]), *(calendar.month_abbr[int(r)] for r in rest[:1]), year])

    if "from" not in s:
        return ""
    return one(s["from"]) if s["from"] == s["to"] else f"{one(s['from'])} to {one(s['to'])}"


def us_state(s: dict[str, Any]) -> str:
    """The state named in the place, in small letters, or nothing. "California, Falkirk, Scotland" is not in the state."""
    last = s.get("place", "").split(",")[-1].strip().lower()
    if last not in US_STATES and SAME_COUNTRY.get(last, last) in COUNTRIES - {"united states"}:
        return ""
    for part in reversed(s.get("place", "").split(",")):
        name = part.strip().lower()
        if name in US_STATES:
            return name
        for full, code in US_STATES.items():
            if part.strip() == code:
                return full
    return ""


def country_of(s: dict[str, Any]) -> str:
    """The country at the end of the place, in small letters, or nothing if it is not clear."""
    if us_state(s):
        return "united states"  # so "Georgia" means the state
    last = s.get("place", "").split(",")[-1].strip().lower()
    last = SAME_COUNTRY.get(last, last)
    return last if last in COUNTRIES else ""


def town_of(s: dict[str, Any]) -> str:
    return s.get("place", "").split(",")[0].strip()


def county_of(s: dict[str, Any]) -> str:
    """Of "Town, County, State" the county. Of "Name, State" the name, which can also be a town."""
    parts = _below_state(s)
    return re.sub(r"\s+county$", "", parts[-1], flags=re.I) if parts else ""


def _below_state(s: dict[str, Any]) -> list[str]:
    """The parts of the place under the state: town and county."""
    parts = [p.strip() for p in s.get("place", "").split(",") if p.strip()]
    if len(parts) > 1 and (parts[-1].lower() in COUNTRIES or parts[-1].lower() in SAME_COUNTRY):
        parts.pop()
    if parts and us_state({"place": parts[-1]}):
        parts.pop()  # only the last one: Washington is also a county of Illinois
    return parts


def link(base: str, **params: Any) -> str:
    """The address with the filled-in parameters only: an empty one can spoil a search."""
    pairs = [(k.replace("__", "."), v) for k, v in params.items() if v not in ("", None)]
    return base + ("?" + urlencode(pairs, quote_via=quote) if pairs else "")


def full_name(s: dict[str, Any]) -> str:
    return " ".join(x for x in (s.get("given"), s.get("surname")) if x)


def quoted(text: str) -> str:
    return f'"{text}"' if " " in text else text


def either(words: list[str]) -> str:
    words = [quoted(w) for w in words if w]
    return f"({' OR '.join(words)})" if len(words) > 1 else "".join(words)


def with_name(s: dict[str, Any], **change: str) -> dict[str, Any]:
    """The same search with other facts. An empty value takes a fact out."""
    out = {k: v for k, v in {**s, **change}.items() if v}
    if "from" not in out:
        out.pop("to", None)
    return out


# ---------------------------------------------------------------------------
# One builder for each archive. Each returns url, line or fields, and the facts that it used.
# ---------------------------------------------------------------------------
Built = dict[str, Any]


def _familysearch(s: dict[str, Any]) -> Built:
    kind = {"birth": "birthLike", "marriage": "marriageLike", "death": "deathLike"}.get(s.get("event", ""), "any")
    span = years(s) or ("", "")
    names = {
        "q__givenName": s.get("given"), "q__surname": s.get("surname"),
        "q__spouseGivenName": s.get("spouse_given"), "q__spouseSurname": s.get("spouse_surname"),
        "q__fatherGivenName": s.get("father_given"), "q__fatherSurname": s.get("father_surname"),
        "q__motherGivenName": s.get("mother_given"), "q__motherSurname": s.get("mother_surname"),
        f"q__{kind}Date__from": span[0], f"q__{kind}Date__to": span[1], f"q__{kind}Place": s.get("place"),
        "f__collectionId": s.get("collection"),
    }
    used = {"given", "surname", "spouse_given", "spouse_surname", "father_given", "father_surname",
            "mother_given", "mother_surname", "event", "from", "to", "place", "collection"}
    more = [("Only the parents, to find brothers and sisters", with_name(s, given="", also=""))] \
        if s.get("father_given") and s.get("mother_given") and s.get("given") else []
    more += _married(s)
    return {"url": link("https://www.familysearch.org/en/search/record/results", **names), "used": used, "more": more,
            "partly": _years_only(s, "The link holds only the year. Look for the day in the list.")}


def _years_only(s: dict[str, Any], advice: str) -> dict[str, tuple[str, str]]:
    """For an archive that takes years, when the search has a month or a day: what it holds, and what to do."""
    span = years(s)
    if not span or whole_years(s):
        return {}
    return {"from": (str(span[0]) if span[0] == span[1] else f"{span[0]} to {span[1]}", advice)}


def _married(s: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """A woman is in many records only under the surname of her husband."""
    if s.get("sex") != "woman" or not s.get("spouse_surname") or s["spouse_surname"] == s.get("surname"):
        return []
    return [("Under her married name", with_name(s, surname=s["spouse_surname"], also=""))]


def _full_text(s: dict[str, Any]) -> Built:
    must = [w for part in (s.get("given"), s.get("surname"), s.get("spouse_given"), s.get("words"))
            for w in re.findall(r'[+-]?"[^"]+"|\S+', part or "")]  # "last will" stays one phrase
    line = " ".join(w if w[0] in "+-" else "+" + w for w in must)
    more: list[Any] = []
    if s.get("given") and s.get("surname"):
        for label, name in (("The two names side by side", f"{s['given']} {s['surname']}"),
                            ("Surname first, as an index writes it", f"{s['surname']} {s['given']}")):
            more.append({"label": label, "line": f'+"{name}"', "url": _full_text_url(s, f'+"{name}"')})
    more += _married(s)
    return {"url": _full_text_url(s, line), "line": line, "more": more,
            "used": {"given", "surname", "spouse_given", "words"} | ({"place"} if _region(s) else set()),
            "partly": {"place": (_region(s), f"The link holds only {_region(s)}. Choose the county or town with the Place filter.")}
            if _region(s) and "," in s["place"] else {}}


def _region(s: dict[str, Any]) -> str:
    """The page keeps places by country, state or province. A town in the link gives an empty list."""
    if us_state(s):
        return us_state(s).title()
    return s["place"].split(",")[-1].strip() if country_of(s) else ""


def _full_text_url(s: dict[str, Any], line: str) -> str:
    region = _region(s)
    return link("https://www.familysearch.org/en/search/full-text/results", q__text=line, q__recordPlace=region)


def _film(s: dict[str, Any]) -> Built:
    if "film" not in s:
        return {"missing": "Give the film number (--film). Take the image group number (DGS) if you have it."}
    image = int(s["image"]) - 1 if "image" in s else ""  # the link counts from 0, the page from 1
    return {"url": link(f"https://www.familysearch.org/search/film/{s['film']}", i=image), "used": {"film", "image"},
            "tell": {k: "Look for it on the page." for k in ("given", "surname", "from", "to", "place")}}


def _findagrave(s: dict[str, Any]) -> Built:
    span, event = years(s), s.get("event", "death")
    base = "https://www.findagrave.com/memorial/search"
    if "cemetery_id" in s:
        base = f"https://www.findagrave.com/cemetery/{s['cemetery_id']}/memorial-search"

    def one(**year: Any) -> str:
        return link(base, firstname=s.get("given"), lastname=s.get("surname"), **year, locationId=s.get("location_id"))

    used = {"given", "surname", "cemetery_id", "location_id"}
    if not span or event not in ("birth", "death"):
        return {"url": one(), "used": used, "more": _married(s)}
    # The site takes one year, and then exactly 1, 3, 5, 10 or 25 years before and after it.
    middle = (span[0] + span[1]) // 2
    around = next((n for n in (0, 1, 3, 5, 10, 25) if n >= span[1] - middle), None)
    if around is None:
        return {"url": one(), "used": used, "more": _married(s)}
    year = {f"{event}year": middle, f"{event}yearfilter": around or None}
    more: list[Any] = [] if around else [{"label": "Up to 5 years earlier or later: stones and typists get years wrong", "url": one(**{**year, f"{event}yearfilter": 5})}]
    held = f"{middle - around} to {middle + around}" if around else str(middle)
    exact = whole_years(s) and span == (middle - around, middle + around)
    return {"partly": {} if exact else {"from": (held, f"The link holds {held}. Look for the date in the list.")}, "url": one(**year),
            "used": used | {"event", "from", "to"}, "more": [*more, ("Without the year", with_name(s, **{"from": ""})), *_married(s)]}


def _name_line(s: dict[str, Any]) -> str:
    """A name for a newspaper that knows quotes, AND and OR."""
    extra = f" AND ({s['words']})" if s.get("words") else ""
    if s.get("also") and _is_initial(s.get("given", "")):
        return either([f"{s['given']} {name}" for name in _spellings(s)]) + extra
    if s.get("also") and s.get("given"):
        return f"{quoted(s['given'])} AND {either([s.get('surname', ''), *s['also']])}{extra}"
    if s.get("also"):
        return either([s.get("surname", ""), *s["also"]]) + extra
    return (quoted(full_name(s)) + extra) if full_name(s) else s.get("words", "")


def _in_print(s: dict[str, Any], words: bool = True) -> list[tuple[str, dict[str, Any]]]:
    """How else an old newspaper may print this person."""
    more = []
    if words and re.match(r"\w[\w-]{2}", s.get("given", "")) and s.get("surname"):
        more.append(("With an initial, as old papers often print it", with_name(s, given=s["given"][0] + ".")))
    if s.get("sex") == "woman" and s.get("spouse_given") and (s.get("spouse_surname") or s.get("surname")):
        more.append(("As “Mrs.”, with the first name of her husband",
                     with_name(s, given=f"Mrs. {s['spouse_given']}", surname=s.get("spouse_surname") or s["surname"],
                               also="", sex="", spouse_given="", spouse_surname="")))
    return more + _married(with_name(s, spouse_given=""))


def _spellings(s: dict[str, Any]) -> list[str]:
    return [w for w in (s.get("surname", ""), *s.get("also", [])) if w]


def _is_initial(given: str) -> bool:
    return re.fullmatch(r"\w\.?", given) is not None


def _newspapers(s: dict[str, Any]) -> Built:
    span = days(s)
    line = _name_line(s)
    url = link("https://www.newspapers.com/search/results/", keyword=line,
               **{"date-start": span[0].isoformat() if span else "", "date-end": span[1].isoformat() if span else "",
                  "publication-ids": s.get("paper_id")})
    return {"url": url, "line": line, "used": {"given", "surname", "also", "from", "to", "words", "paper_id"},
            "more": _in_print(s)}


def _proquest(s: dict[str, Any]) -> Built:
    spellings, given = [w.lower() for w in _spellings(s)], s.get("given", "").replace(".", "").lower()
    names = either(spellings)
    if names and _is_initial(given):  # one letter is no word to search for, so ask for the phrase
        names = "(" + " OR ".join(f'"{given} {w}" OR "{w} {given}"' for w in spellings) + ")"
    elif names and given:
        names = f"({names} NEAR/3 {quoted(given)})"
    else:
        names = names or quoted(given)
    span = days(s)
    when = ""
    if span and whole_years(s):
        when = f"YR({span[0].year})" if span[0].year == span[1].year else f"YR({span[0].year}-{span[1].year})"
    elif span:
        a, b = (d.strftime("%Y%m%d") for d in span)
        when = f"PD({a})" if a == b else f"PD({a}-{b})"
    paper = f"PUBID({s['paper_id']})" if "paper_id" in s else (f"PUB({s['paper']})" if "paper" in s else "")
    words = f"({s['words']})" if s.get("words") else ""
    more: list[Any] = _in_print(s)
    if span and not whole_years(s) and s.get("event") == "death" and names:
        # Small print is often misread. The heading of the daily list is large print.
        until = span[1] + timedelta(days=3)
        late = f"PD({span[0]:%Y%m%d}-{until:%Y%m%d})"
        more.append({"label": "The daily list of deaths, for when the small print was misread",
                     "line": " AND ".join(x for x in (paper, '("deaths" OR "funerals" OR "obituaries")', late) if x)})
    return {"url": "https://www.proquest.com/", "line": " AND ".join(x for x in (paper, names, words, when) if x),
            "used": {"given", "surname", "also", "from", "to", "words", "paper", "paper_id"}, "more": more}


def _advantage(s: dict[str, Any]) -> Built:
    host = s.get("host", "").lower().removeprefix("https://").strip("/")
    if not host:
        return {"missing": "Give the address of the town's archive (--host NAME.historyarchives.online). "
                           "communityhistoryarchives.com lists them by state."}
    if not re.fullmatch(r"[a-z0-9-]+\.(historyarchives\.online|advantage-preservation\.com)", host):
        return {"missing": "The address must end in .historyarchives.online or .advantage-preservation.com"}
    span = days(s)
    when = f"{span[0]:%m%d%Y}-{span[1]:%m%d%Y}" if span else ""

    def one(word: str) -> str:
        return link(f"https://{host}/search", k=max(word.split(), key=len, default=""), i="f", d=when)

    names = [s.get("surname", ""), *s.get("also", []), s.get("given", "")]
    names = [n for n in names if n] or [s.get("words", "")]
    # The link holds one word. The other names have a link of their own.
    first = next((k for k in ("surname", "also", "given") if s.get(k)), "words")
    held = {**dict.fromkeys(("given", "surname", "also"), ""), first: max(names[0].split(), key=len, default="")}
    more = [{"label": f"Only “{max(n.split(), key=len)}”", "url": one(n)} for n in names[1:]]
    return {"url": one(names[0]), "used": {"given", "surname", "also", "from", "to", "host", *(
        ["words"] if names == [s.get("words")] else [])}, "held": held, "more": more}


def _ancestry(s: dict[str, Any]) -> Built:
    def part(text: str) -> str:
        return text.replace(" ", "+")

    name = "_".join(part(s.get(k, "")) for k in ("given", "surname")) if full_name(s) else ""
    spouse = "_".join(part(s.get(k, "")) for k in ("spouse_given", "spouse_surname")) \
        if s.get("spouse_given") or s.get("spouse_surname") else ""
    span = years(s)
    year = {s["event"]: span[0]} if span and s.get("event") in ("birth", "death") and span[0] == span[1] else {}
    base = f"https://www.ancestry.com/search/collections/{s['collection']}/" if "collection" in s \
        else "https://www.ancestry.com/search/"
    pairs = "&".join(f"{k}={quote(str(v), safe='+_')}" for k, v in {"name": name, **year, "spouse": spouse}.items() if v)
    return {"url": base + ("?" + pairs if pairs else ""), "used": {
        "given", "surname", "spouse_given", "spouse_surname", "collection"} | ({"event", "from", "to"} if year else set()),
            "more": _married(s), "partly": _years_only(s, "The link holds only the year.") if year else {}}


def plain_letters(text: str) -> str:
    """Müller → muller, Sørensen → sorensen: the letters that an American newspaper had."""
    text = text.lower().translate(str.maketrans({"ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "’": "'"}))
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _newspaperarchive(s: dict[str, Any]) -> Built:
    words = " ".join(x for x in (full_name(s), s.get("words")) if x)
    slug = re.sub(r"[^a-z0-9]+", "-", plain_letters(words)).strip("-")
    if not slug:
        return {"missing": "Give a name or other words, in Latin letters."}
    span, state = days(s), us_state(s)
    city = re.fullmatch(r"(?:city_)?(\d+)", s.get("location_id", ""))
    params: dict[str, Any] = {"pci": 7, "pep": slug, "psi": NEWSPAPERARCHIVE_STATES.get(state), "pc": city and city[1], "pt": s.get("paper_id")}
    if span:
        first, last = span
        params.update(ndt="bd", pd=first.day, pm=first.month, py=first.year, pe=last.day, pem=last.month, pey=last.year)
    town = town_of(s)
    partly = {"place": (state.title(), f"The link holds only {state.title()}. Choose {town} beside the results.")} if state and town and not city else {}
    host, more = "newspaperarchive.com", list(_in_print(s))
    if state == "iowa":
        host = "access.newspaperarchive.com"
        more.insert(0, {"label": "First time, or it asks for money: go in through the link on this page of the State Historical Society of Iowa",
                        "url": "https://history.iowa.gov/research/collections/newspapers"})
    # The site drops the last sign of the address. Without the slash it loses a digit of the year, and the results never come.
    return {"url": link(f"https://{host}/tags/", **params) + "/", "line": words, "more": more, "partly": partly,
            "used": {"given", "surname", "words", "from", "to", "paper_id"} | ({"place"} if state else set()) | ({"location_id"} if city else set())}


def _veridian(home: str) -> Callable[[dict[str, Any]], Built]:
    """The program behind many state collections of newspapers. The words go into `txq`, the years into `dafyq` and `datyq`."""

    def build(s: dict[str, Any]) -> Built:
        span, name = years(s), full_name(s)

        def one(who: str) -> dict[str, str]:
            words = " ".join(x for x in (who, s.get("words")) if x)
            return {"url": link(home, a="q", hs=1, r=1, results=1, txq=words, dafyq=span and span[0], datyq=span and span[1]), "line": words}

        if not (name or s.get("words")):
            return {"missing": "Give a name or other words to search for."}
        side_by_side: list[Any] = [{"label": "Only with the names side by side", **one(quoted(name))}] if " " in name else []
        return {**one(name), "used": {"given", "surname", "words", "from", "to"}, "more": side_by_side + _in_print(s, words=False),
                "partly": _years_only(s, "The link holds only the years. Look for the day in the list.")}

    return build


def _chronam(s: dict[str, Any]) -> Built:
    span = days(s)
    words = " ".join(x for x in (full_name(s), s.get("words")) if x)
    state = us_state(s)
    # The phrase option did not narrow our test search, so the link asks for all the words.
    url = link("https://www.loc.gov/collections/chronicling-america/", dl="page", ops="AND", qs=words,
               searchType="advanced", start_date=span[0].isoformat() if span else "",
               end_date=span[1].isoformat() if span else "", location_state=state)
    return {"url": url, "line": words, "used": {"given", "surname", "from", "to", "words"} | ({"place"} if state else set()),
            "partly": {"place": (state.title(), f"The link holds only {state.title()}. Newspapers of the town have its name in their title.")}
            if state and "," in s["place"] else {}, "more": _in_print(s, words=False)}


def _fulton(s: dict[str, Any]) -> Built:
    spellings = _spellings(s)
    names = either(spellings)
    if spellings and _is_initial(s.get("given", "")):
        line = either([f"{s['given'][0]} {w}" for w in spellings])
    else:
        line = " w/4 ".join(x for x in (quoted(s.get("given", "").replace(".", "")), names) if x)
    line = " AND ".join(x for x in (line, s.get("words")) if x)
    town, state = town_of(s), us_state(s)
    if town and state and town.lower() != state:
        line += f" AND (Filename contains ({town} {US_STATES[state]}))"
    span = years(s)
    if span:
        line += f" AND (Filename contains ({span[0]}~~{span[1]}))"
    return {"url": "https://fultonhistory.com/", "line": line, "more": _in_print(s),
            "used": {"given", "surname", "also", "words", "from", "to"} | ({"place"} if town and state else set()),
            "partly": _years_only(s, "The line holds only the years. The file name shows no day.")}


def _together(s: dict[str, Any]) -> list[tuple[str, str]]:
    """How a clerk at the harbor may have written "De Vries" or "van der Berg"."""
    parts = s.get("surname", "").split()
    return [("The name as one word, as clerks often wrote it", "".join(parts)), ("Only the last part of the name", parts[-1])] if len(parts) > 1 else []


def _castle_garden(s: dict[str, Any]) -> Built:
    span, country = years(s), country_of(s)
    words = {"netherlands": "NETHERLAND"}.get(country, "")  # the site's own word. We know only this one.
    held = {"place": (words.title(), "The link holds only the country.")} if words and "," in s.get("place", "") else {}
    names = [(f"The spelling “{name}”", name) for name in s.get("also", [])] + _together(s)
    return {"url": link("https://www.castlegarden.org/search", country=words, year_from=span and span[0], year_to=span and span[1], sort="date"),
            "line": s.get("surname", ""), "more": [{"label": label, "line": name} for label, name in names],
            "partly": {**_years_only(s, "The link holds only the year."), **held},
            "held": {"also": ""}, "used": {"also", "from", "to"} | ({"place"} if words else set())}  # the name is not in the link


def _form(home: str, *labels: tuple[str, str], **extra: Any) -> Callable[[dict[str, Any]], Built]:
    """An archive with a form and no link that holds a search: the values, to copy one by one."""

    def build(s: dict[str, Any]) -> Built:
        fields, used = [], set()
        for label, keys in labels:
            if keys == "years":
                span = years(s)
                value = "" if not span else str(span[0]) if span[0] == span[1] else f"{span[0]} to {span[1]}"
                keys = "from to"
            elif keys == "dates":
                value, keys = in_words(s), "from to"
            else:
                value = " ".join(s.get(k, "") for k in keys.split() if s.get(k)) if "+" not in keys else \
                    ", ".join(s.get(k, "") for k in keys.split("+") if s.get(k))
            used |= set(re.split(r"[ +]", keys))
            if value:
                fields.append([label, value])
        return {"url": home, "fields": fields, "used": used, **{k: v(s) if callable(v) else v for k, v in extra.items()}}

    return build


def _illinois(s: dict[str, Any]) -> Built:
    def named(given: str, surname: str) -> str:
        return ", ".join(x for x in (surname, given) if x)

    me, other = named(s.get("given", ""), s.get("surname", "")), named(s.get("spouse_given", ""), s.get("spouse_surname", ""))
    county, below = county_of(s), _below_state(s)
    unsure = {"place": (county, f"The index needs a county. If {county} is a town, choose its county.")} \
        if len(below) == 1 and "county" not in below[0].lower() else {}

    def fields(groom: str, bride: str) -> list[list[str]]:
        return [[k, v] for k, v in (("Groom", groom), ("Bride", bride), ("County", county)) if v]

    if s.get("sex") == "woman":
        me, other = other, me
    more = [] if s.get("sex") else [{"label": "The other way round, as the bride", "fields": fields(other, me)}]
    return {"url": "https://apps.ilsos.gov/isavital/marriagesrch.jsp", "fields": fields(me, other), "more": more,
            "partly": unsure, "used": {"given", "surname", "spouse_given", "spouse_surname", "event"} | ({"place"} if county else set())}


def _freebmd(s: dict[str, Any]) -> Built:
    made = _form("https://www.freebmd.org.uk/", ("Surname", "surname"), ("First name(s)", "given"), ("Date range", "years"),
                 ("Spouse surname", "spouse_surname"), ("Mother surname", "mother_surname"), ("Districts or counties", "place"))(s)
    if "event" in s:
        made["fields"].insert(0, ["Type", s["event"].capitalize() + "s"])
    span, tell = years(s), {}
    for fact, label, first in (("mother_surname", "Mother surname", 1911), ("spouse_surname", "Spouse surname", 1912)):
        if s.get(fact) and span and span[1] < first:
            made["fields"] = [f for f in made["fields"] if f[0] != label]
            made["used"].discard(fact)
            tell[fact] = f"Leave it empty: the index gives it only from {first}."
    return {**made, "used": made["used"] | {"event"}, "tell": tell}


def _freecen(s: dict[str, Any]) -> Built:
    made = _form("https://www.freecen.org.uk/", ("Surname", "surname"), ("Forename", "given"), ("County", "place"))(s)
    span = years(s)
    if span:
        near = [y for y in range(1841, 1892, 10) if span[0] - 5 <= y <= span[1] + 5]
        made["fields"].insert(0, ["Census year", " or ".join(map(str, near)) or "none: it holds 1841 to 1891"])
    return {**made, "used": made["used"] | {"from", "to"}}


def _other(s: dict[str, Any]) -> Built:
    if "url" not in s:
        return {"missing": "Give the link (--url https://...)."}
    return {"url": s["url"], "line": s.get("line", ""), "used": {"url", "line"},
            "tell": {k: "Fill it in on the page." for k in FIELDS if k not in ("url", "line")}}


# ---------------------------------------------------------------------------
# The archives
# ---------------------------------------------------------------------------
# kind    what it holds, for the filter
# cost    what a person needs to get in
# why     why a person must do it. An archive on the PEOPLE_ONLY list of coord.py takes the reason from there.
# open    how the search gets into the archive: "link", "line" (paste it) or "form" (fill it in)
# signs   ? and * as the archive reads them, and how many plain letters must come first
# facts   what to know, for the person and the agent
# area    the countries that it holds, if it is only a few
# span    the years that it holds, as (first, last); None where there is no sharp end
# holds   the kinds of event that it holds, if not all. An empty tuple means that it is not about events.
# tell    what to do with a fact that the archive cannot take
SITES: dict[str, dict[str, Any]] = {
    "familysearch": {
        "name": "FamilySearch records", "host": "familysearch.org", "kind": "Records", "cost": "Free account",
        "open": "link", "link": "published", "build": _familysearch,
        "signs": {"one": "?", "many": "*"},
        "save": "Open the image itself, not only the index. Save it, and copy the citation.",
        "facts": ["The link fills in each box by its own name. One line with all the words does not work here.",
                  "Many records are not in this index. If you find nothing, try the full-text search or the film."],
        "tell": {"words": "This search has no box for other words. Try the full-text search."},
        "source": "https://community.rootsmagic.com/t/fixed-familysearch-websearch-broke-when-fs-changed-the-search-parameters/3062",
    },
    "familysearch-text": {
        "name": "FamilySearch full text", "host": "familysearch.org", "kind": "Records", "cost": "Free account",
        "open": "link", "link": "in use", "build": _full_text,
        "signs": {"one": "?", "many": "*"},
        "save": "Save the image. Write down the image group number, the image number and the page.",
        "facts": ["A + before a word means that the page must have it. A - keeps a word out. Quotation marks keep words together.",
                  "A computer read these pages, so a name can be spelled wrong in many ways. Try ? in place of a letter.",
                  "It reads wills, deeds and court books that no name index has."],
        "tell": {"from": "Choose the years with the Year filter above the results.",
                 "film": "Paste the image group number into the Image Group Number box to search only that film.",
                 "place": "Choose the place with the Place filter."},
        "source": "https://familytreemagazine.com/websites/familysearch/full-text-search",
    },
    "familysearch-film": {
        "name": "FamilySearch film", "host": "familysearch.org", "kind": "Records", "cost": "Free account",
        "open": "link", "link": "published", "build": _film, "signs": {},
        "save": "Save the image. Write down the film number and the image number that the page shows.",
        "facts": ["The link counts images from 0 and the page counts from 1. The desk does this sum for you.",
                  "If you see a camera with a key, the film opens only in a FamilySearch Center or an affiliate library."],
        "tell": {}, "source": "https://community.familysearch.org/en/discussion/110684/family-search-url-for-a-specific-image-within-a-source-permalink-simplest-link",
    },
    "findagrave": {
        "holds": ("birth", "death"),
        "name": "Find a Grave", "host": "findagrave.com", "kind": "Graves", "cost": "Free",
        "why": "The site asks visitors to prove that they are human.",
        "open": "link", "link": "in use", "build": _findagrave,
        "signs": {"one": "?", "many": "*"},
        "save": "Save the photo of the stone. Open the other photos too: people add death certificates and obituaries there.",
        "facts": ["The words on the page are what a volunteer typed. The stone is the source.",
                  "The site ignores a place that is only written in the link. It needs its own number for the place."],
        "tell": {"place": "Type the place in the location box and choose it from the list that opens.",
                 "from": "Fill in the years on the page and choose “before”, “after” or a range."},
        "source": "https://news.findagrave.com/2024/09/03/addition-to-memorial-search-bio-keywords/",
    },
    "newspapers": {
        "name": "Newspapers.com", "host": "newspapers.com", "kind": "Newspapers", "cost": "Paid, or a library card",
        "why": "The pages open only for subscribers.",
        "open": "link", "link": "in use", "build": _newspapers,
        "signs": {"one": "?", "many": "*"},
        "save": "Clip the article. Save the clipping with the name of the paper, the date and the page.",
        "facts": ["It reads quotation marks, AND, OR and brackets.",
                  "The number of hits shows without a subscription, so you can narrow the dates for free."],
        "tell": {"place": "Choose the state or town with the Location filter.",
                 "paper": "Choose the newspaper with the Paper filter."},
        "source": "https://blog.newspapers.com/tip-searching-with-wildcards-and-boolean-operators/",
    },
    "proquest": {
        "name": "ProQuest newspapers", "host": "proquest.com", "kind": "Newspapers", "cost": "Library card",
        "why": "You sign in through your library.",
        "open": "line", "link": "none", "build": _proquest,
        "signs": {"one": "?", "many": "*", "plain": 1},
        "save": "Save the page as a PDF, with the date and the page number in its name.",
        "facts": ["Open ProQuest through your library's website, so that you are signed in. Then paste the line.",
                  "NEAR/3 finds two words with up to three words between them, in any order. ? is one letter or none. * is up to five letters.",
                  "It has no search for “sounds like”. Write each spelling, or put ? in place of a letter.",
                  "A date in the line works better than a date that you set by hand."],
        "tell": {"place": "Choose the newspaper of that town in the list of publications."},
        "source": "https://www.proquest.com/help/academic/Search_Tips.html",
    },
    "town-papers": {
        "area": ("united states",),
        "name": "Community History Archives", "host": "historyarchives.online", "kind": "Newspapers", "cost": "Free",
        "why": "The site asks visitors to prove that they are human.",
        "open": "link", "link": "in use", "build": _advantage, "signs": {},
        "save": "Save the whole page as a PDF. Write down the date line and the column.",
        "facts": ["Each town or library has its own address. We found no public guide, so this comes from use.",
                  "Search one word at a time. A first name and a surname together often miss the page.",
                  "On worn print, search a common word for one single day. Then read every page of that day."],
        "tell": {"place": "The archive holds one town or county already.",
                 "words": "Search one word at a time, after the name."},
        "source": "",
    },
    "ancestry": {
        "name": "Ancestry", "host": "ancestry.com", "kind": "Records", "cost": "Paid, or a library card",
        "why": "The records open only for subscribers.",
        "open": "link", "link": "in use", "build": _ancestry,
        "signs": {"one": "?", "many": "*", "plain": 1, "plain_many": 3},
        "save": "Open the image. Save it, and copy the source citation under it.",
        "facts": ["* cannot be one of the first three characters of a name, and ? cannot be the first.",
                  "Many libraries give free access to Ancestry Library Edition in the building."],
        "tell": {"place": "Type the place on the page and choose it from the list that opens.",
                 "event": "Choose the event on the page.", "from": "Fill in the years on the page.",
                 "father_given": "Add the parents on the page, under “Add family member”."},
        "source": "https://proquest.libguides.com/ancestrylibraryedition/tips",
    },
    "genealogybank": {
        "area": ("united states",),
        "name": "GenealogyBank", "host": "genealogybank.com", "kind": "Newspapers", "cost": "Paid",
        "why": "The pages open only for subscribers.",
        "open": "form", "link": "none",
        "build": _form("https://www.genealogybank.com/", ("Last name", "surname"), ("First name", "given"),
                       ("Include keywords", "words"), ("Date range", "dates"), more=_in_print),
        "signs": {"one": "?", "many": "*"},
        "save": "Save the article with the name of the paper, the date and the page.",
        "facts": ["? is exactly one letter. * is up to five letters.",
                  "NEAR/5 between two keywords finds them within five words, in any order.",
                  "Do not put quotation marks in the two name boxes."],
        "tell": {"also": "Search each spelling by itself.", "place": "Choose the state or city beside the results."},
        "source": "https://www.genealogybank.com/information/help/advanced-techniques",
    },
    "fulton": {
        "area": ("united states", "canada"),
        "name": "Old Fulton New York Post Cards", "host": "fultonhistory.com", "kind": "Newspapers", "cost": "Free",
        "why": "The search page works only in a browser, and no link can hold a search.",
        "open": "line", "link": "none", "build": _fulton, "signs": {"one": "?", "plain": 0},
        "save": "Save the page as a PDF. Its file name holds the paper and the year, but check the date on the page.",
        "facts": ["Choose “boolean” as the kind of search before you paste the line.",
                  "w/4 finds two words within four words of each other.",
                  "* finds only a part of what it should. Use ? for each unsure letter."],
        "tell": {"place": "Name a town and its state, for example Albany, New York."},
        "source": "https://www.clifflamere.com/Newspapers/BooleanSearchesOnFultonHistorySite.htm",
    },
    "chronicling-america": {
        "area": ("united states",), "span": (None, 1963),
        "name": "Chronicling America", "host": "loc.gov", "kind": "Newspapers", "cost": "Free",
        "why": "The site stops programs that have no permit. An agent with a LOC_USER_AGENT permit can use tools/loc_bridge.py chronam.",
        "open": "link", "link": "published", "build": _chronam, "signs": None,
        "save": "Download the page as a PDF. Copy the link of the page.",
        "facts": ["It has no signs for unsure letters. Write each spelling by itself.",
                  "It skips very common words, also inside a phrase. In our test it skipped initials too.",
                  "In our test the exact-phrase choice did not make the list shorter. Read the text of a page before you trust a hit."],
        "tell": {"place": "Choose the state on the page.",
                 "paper": "Choose the title on the page."},
        "source": "https://blogs.loc.gov/headlinesandheroes/2025/01/tips-for-searching-in-chronicling-america/",
    },
    "newspaperarchive": {
        "area": ("united states",),
        "name": "NewspaperArchive", "host": "newspaperarchive.com", "kind": "Newspapers", "cost": "Paid, or free through a library (Iowa papers: through the State Historical Society of Iowa)",
        "why": "The site stops programs, and it needs an account or the way in through a library.",
        "open": "link", "link": "in use", "build": _newspaperarchive, "signs": None,
        "save": "Save the page image. Write down the paper, the date and the page.",
        "facts": ["The link holds the words, the state and the days.",
                  "For Iowa papers it goes to the door of the State Historical Society. Go in once through the link on the Society's own page, and the browser remembers it.",
                  "A town has a number on the site. An agent can give it as --location-id: it is in the page of the town under newspaperarchive.com/search/location."],
        "tell": {"place": "Choose the state or the town beside the results.", "paper": "Choose the newspaper beside the results."},
        "source": "https://history.iowa.gov/research/collections/newspapers",
    },
    "california-papers": {
        "area": ("california",),
        "name": "California Digital Newspaper Collection", "host": "cdnc.ucr.edu", "kind": "Newspapers", "cost": "Free",
        "why": "The site asks visitors to prove that they are human.",
        "open": "link", "link": "in use", "build": _veridian("https://cdnc.ucr.edu/"), "signs": {"one": "?", "many": "*"},
        "save": "Save the page image. Write down the paper, the date and the page.",
        "facts": ["Quotation marks keep words together.", "The link holds the years. The lists beside the results have the counties and the papers."],
        "tell": {"place": "Choose the county or the paper beside the results.", "paper": "Choose the newspaper beside the results."},
        "source": "https://cdnc.ucr.edu/?a=p&p=help",
    },
    "illinois-papers": {
        "area": ("illinois",),
        "name": "Illinois Digital Newspaper Collections", "host": "idnc.library.illinois.edu", "kind": "Newspapers", "cost": "Free",
        "why": "The site asks visitors to prove that they are human.",
        "open": "link", "link": "in use", "build": _veridian("https://idnc.library.illinois.edu/"), "signs": {"one": "?", "many": "*"},
        "save": "Save the page image. Write down the paper, the date and the page.",
        "facts": ["Quotation marks keep words together. With \"Mary Todd\"~3 up to three words can stand between the two.",
                  "The link holds the years. The lists beside the results have the counties and the papers."],
        "tell": {"place": "Choose the county or the paper beside the results.", "paper": "Choose the newspaper beside the results."},
        "source": "https://idnc.library.illinois.edu/?a=p&p=help",
    },
    "illinois-marriages": {
        "area": ("illinois",), "span": (1763, 1900), "holds": ("marriage",),
        "name": "Illinois Statewide Marriage Index", "host": "apps.ilsos.gov", "kind": "Records", "cost": "Free",
        "why": "The terms of use do not allow automated searches.",
        "open": "form", "link": "none", "build": _illinois, "signs": None,
        "save": "Copy the whole line: names, county, date, volume, page and licence number.",
        "facts": ["The first letters are enough: HAMM also finds HAMMER. Two letters is the least.",
                  "You can leave the groom or the bride empty, but a first name alone does not work.",
                  "The list stops at 150 lines and does not say so. If you see about 150, choose a county."],
        "tell": {"also": "Search each spelling by itself, or only the letters that they share.",
                 "from": "The index has no box for years. Look at the dates in the list.",
                 "place": "Choose the county on the page."},
        "source": "https://www.werelate.org/wiki/Source:Illinois%2C_United_States._Statewide_Marriage_Index%2C_1763-1900",
    },
    "freebmd": {
        "area": ("england", "wales"), "span": (1837, None),
        "name": "FreeBMD", "host": "freebmd.org.uk", "kind": "Records", "cost": "Free",
        "open": "form", "link": "none",
        "build": _freebmd,
        "signs": {"many": "*"},
        "save": "Copy the line: quarter, district, volume and page. You need them to order the certificate.",
        "facts": ["This is an index of England and Wales from 1837. The certificate is the source.",
                  "The index gives the mother's surname only from late 1911, and the other surname of a marriage only from 1912.",
                  "“Phonetic search surnames” finds names that sound alike.",
                  "A name with Mac also finds Mc, and the other way round."],
        "tell": {"also": "Tick “Phonetic search surnames”, or search each spelling by itself."},
        "source": "https://www.freebmd.org.uk/search-help.shtml",
    },
    "freereg": {
        "area": (*BRITISH, "ireland", "channel islands"),
        "name": "FreeREG", "host": "freereg.org.uk", "kind": "Church books", "cost": "Free", "open": "form", "link": "none",
        "build": _form("https://www.freereg.org.uk/", ("Surname", "surname"), ("Forename", "given"), ("Years", "years"),
                       ("County and place", "place")),
        "signs": None, "save": "Copy the whole entry, with the parish and the date.",
        "facts": ["This is a transcript of parish registers. Not every parish is there, so check the list of places first."],
        "tell": {"also": "Search each spelling by itself."}, "source": "https://www.freereg.org.uk/help",
    },
    "freecen": {
        "area": BRITISH, "span": (1841, 1891), "holds": ("birth",),
        "name": "FreeCEN", "host": "freecen.org.uk", "kind": "Records", "cost": "Free", "open": "form", "link": "none",
        "build": _freecen,
        "signs": None, "save": "Copy the whole household, with the census reference.",
        "facts": ["Not every county and year is there. Check the coverage before you write “not found”."],
        "tell": {"also": "Search each spelling by itself."}, "source": "https://www.freecen.org.uk/",
    },
    "scotlandspeople": {
        "area": ("scotland",),
        "name": "ScotlandsPeople", "host": "scotlandspeople.gov.uk", "kind": "Records", "cost": "Free account, credits for images",
        "open": "form", "link": "none",
        "build": _form("https://www.scotlandspeople.gov.uk/", ("Surname", "surname"), ("Forename", "given"),
                       ("Years", "years"), ("County or parish", "place"),
                       note=lambda s: "" if not years(s) else
                       "Choose the church registers: civil registers start in 1855." if years(s)[1] < 1855 else
                       "Choose the statutory registers, from 1855." if years(s)[0] >= 1855 else
                       "Search the church registers to 1854, and then the statutory registers from 1855."),
        "signs": {"one": "?", "many": "*", "least": 2},
        "save": "Save the image that you paid for. Write down the reference number.",
        "facts": ["The surname needs at least two real letters.",
                  "The search looks for the exact name. Choose “fuzzy matching” or “name variants” for other spellings.",
                  "The list is free to look at. An image costs credits, so ask before you buy several."],
        "tell": {"also": "Choose “fuzzy matching” for the surname."},
        "source": "https://www.scotlandspeople.gov.uk/guides/research-guides/surnames",
    },
    "matricula": {
        "area": ("austria", "germany", "poland", "serbia", "slovenia", "luxembourg"),
        "name": "Matricula", "host": "matricula-online.eu", "kind": "Church books", "cost": "Free", "open": "form", "link": "none",
        "build": _form("https://data.matricula-online.eu/en/", ("Parish", "place"), ("Book", "book"), ("Years", "years")),
        "signs": None, "save": "Save the page. Write down the parish, the book, and the page number that the site shows.",
        "facts": ["There is no search for names. You choose the parish, then the book, then turn the pages.",
                  "Most baptism, marriage and burial books have their own index at the end."],
        "tell": {k: "The books have no name index online. Look for it on the page." for k in ("given", "surname")},
        "source": "https://data.matricula-online.eu/en/",
    },
    "archion": {
        "area": ("germany",),
        "name": "Archion", "host": "archion.de", "kind": "Church books", "cost": "Paid pass", "open": "form", "link": "none",
        "build": _form("https://www.archion.de/en/", ("Parish", "place"), ("Book", "book"), ("Years", "years")),
        "signs": None, "save": "Save the page. Write down the archive, the parish, the book and the image number.",
        "facts": ["There is no search for names. You choose the church archive, the parish and the book.",
                  "You can see which books exist before you buy a pass."],
        "tell": {k: "The books have no name index online. Look for it on the page." for k in ("given", "surname")},
        "source": "https://www.archion.de/en/",
    },
    "geneanet": {
        "name": "Geneanet", "host": "geneanet.org", "kind": "Records", "cost": "Free account, some records paid",
        "open": "link", "link": "in use",
        "build": lambda s: {"url": link("https://en.geneanet.org/fonds/individus/", go="1", nom=s.get("surname"),
                                        prenom=s.get("given")), "used": {"given", "surname"}},
        "signs": {"one": "?", "many": "*", "plain_many": 1},
        "save": "A family tree is only a lead. Save the record that the tree names, not the tree.",
        "facts": ["* cannot be the first character of a name. ? can."],
        "tell": {"place": "Fill in the place on the page.",
                 "from": "Fill in the years on the page."},
        "source": "https://en.geneanet.org/cemetery/search/",
    },
    "filae": {
        "area": ("france",),
        "name": "Filae", "host": "filae.com", "kind": "Records", "cost": "Paid", "open": "form", "link": "none",
        "build": _form("https://www.filae.com/", ("Nom", "surname"), ("Prénom", "given"), ("Lieu", "place"), ("Années", "years")),
        "signs": None, "save": "Save the image, with the commune, the year and the number of the act.",
        "facts": ["The town or departmental archive often has the same register for free."],
        "tell": {"also": "Search each spelling by itself."}, "source": "https://www.filae.com/",
    },
    "antenati": {
        "area": ("italy",),
        "name": "Portale Antenati", "host": "antenati.cultura.gov.it", "kind": "Records", "cost": "Free", "open": "form", "link": "none",
        "build": _form("https://antenati.cultura.gov.it/?lang=en", ("Surname", "surname"), ("Name", "given"),
                       ("Place", "place"), ("Year", "years")),
        "signs": None, "save": "Save the image, with the town, the year and the number of the act.",
        "facts": ["Only a part of the registers is in the name search. If you find nothing, open the register of the town and year."],
        "tell": {"also": "Search each spelling by itself."}, "source": "https://antenati.cultura.gov.it/tools/search-guide/?lang=en",
    },
    "ellis-island": {
        "span": (1820, 1957), "holds": (),
        "name": "Ellis Island passenger search", "host": "statueofliberty.org", "kind": "Ships", "cost": "Free",
        "open": "form", "link": "none",
        "build": _form("https://heritage.statueofliberty.org/passenger", ("First name", "given"), ("Last name", "surname"),
                       ("Year of arrival", "years"), ("Last residence", "place"),
                       more=lambda s: [{"label": label, "fields": [["Last name", name]]} for label, name in _together(s)]),
        "signs": None, "save": "Save the ship's list, both pages. Write down the ship, the date, the frame and the line.",
        "facts": ["It holds the port of New York from 1820 to 1957, with Castle Garden.",
                  "Clerks wrote names as they heard them. Try the spelling of the old country."],
        "tell": {"also": "Search each spelling by itself."},
        "source": "https://www.statueofliberty.org/wp-content/uploads/2021/12/Tips-Tricks-Guide.pdf",
    },
    "castle-garden": {
        "span": (1820, 1892), "holds": (),
        "name": "Castle Garden", "host": "castlegarden.org", "kind": "Ships", "cost": "Free", "open": "link", "link": "in use",
        "why": "Its rules for programs turn away the ones of AI companies.",
        "build": _castle_garden, "signs": None,
        "save": "Save the line of the passenger, and the name of the ship and the date. Then look for the ship's list itself.",
        "facts": ["It is a list of names from the port of New York, 1820 to 1892. The ship's list is the source.",
                  "The link holds the years, and the country if we know the site's own word for it. Type the name on the page.",
                  "Clerks wrote names as they heard them, and often joined the parts: De Vries can be DEVRIES.",
                  "An age can be in months or weeks although the list does not say so."],
        "tell": {"surname": "Paste it into the name box.", "given": "Type the first name too, or leave it out if the list is short.", "place": "Choose the country on the page."},
        "source": "https://www.castlegarden.org/faq",
    },
    "other": {
        "name": "Another site", "host": "", "kind": "Other", "cost": "", "why": "", "open": "link", "link": "in use",
        "build": _other, "signs": {}, "save": "Save what you find, with its full reference.", "facts": [], "tell": {}, "source": "",
    },
}


def why_human(key: str) -> str:
    """The reason a person must do this search. coord.py is the only place that keeps the people-only list."""
    site = SITES[key]
    if site.get("why") is not None:
        return site["why"]
    if site["host"] == "familysearch.org":
        return "FamilySearch does not permit programs. You must also sign in."
    entry = PEOPLE_ONLY.get(site["host"])
    return f"This archive is for people only: {entry[1]}." if entry else "This archive does not permit programs."


# ---------------------------------------------------------------------------
# From facts to a search
# ---------------------------------------------------------------------------
def doubts(key: str, s: dict[str, Any]) -> list[str]:
    """Why this archive probably does not hold the record: wrong country, wrong years or wrong kind of event."""
    site, out = SITES[key], []
    area, (first, last), holds = site.get("area"), site.get("span", (None, None)), site.get("holds")
    here = us_state(s) if area and area[0] in US_STATES else country_of(s) or None
    if area and here is not None and here not in area and country_of(s):
        out.append(f"Its records are from {_listed(area)}.")
    span = years(s)
    if span and (first and span[1] < first or last and span[0] > last):
        out.append(f"It holds {first} to {last}." if first and last else f"It starts in {first}." if first else f"It ends in {last}.")
    if holds is not None and s.get("event") and s["event"] not in holds:
        out.append(f"It holds {' and '.join(holds)} dates only." if len(holds) > 1 else f"It holds only {holds[0]}s." if holds == ("marriage",)
                   else "It holds no births, marriages or deaths." if not holds else f"It does not hold {s['event']}s.")
    return out


def _listed(names: tuple[str, ...]) -> str:
    words = ["the " + n.title() if n in ("united states", "channel islands") else n.title() for n in names]
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def sign_problems(key: str, s: dict[str, Any]) -> list[str]:
    """Where a name uses ? or * in a way that this archive does not understand."""
    signs, name, out = SITES[key]["signs"], SITES[key]["name"], []
    if signs == {}:
        return out
    for word in [w for k in ("given", "surname") for w in s.get(k, "").split()] + \
                [w for v in s.get("also", []) for w in v.split()]:
        used = [c for c in "?*" if c in word]
        if not used:
            continue
        if signs is None:
            out.append(f"{name} has no signs for unsure letters, so {word!r} finds nothing. Write each spelling instead.")
            continue
        for sign in used:
            if sign not in (signs.get("one"), signs.get("many")):
                good = " and ".join(signs[k] for k in ("one", "many") if k in signs)
                out.append(f"In {name}, use only {good} for unsure letters. Change {word!r}.")
            first = max(signs.get("plain", 0), signs.get("plain_many", 0) if sign == "*" else 0)
            if word.index(sign) < first:
                out.append(f"In {name}, {sign} cannot be among the first {first} letters. Change {word!r}." if first > 1
                           else f"In {name}, {sign} cannot be the first letter. Change {word!r}.")
        if len(re.sub(r"[?*]", "", word)) < signs.get("least", 0):
            out.append(f"{name} needs at least {signs['least']} real letters in a name. Change {word!r}.")
    return list(dict.fromkeys(out))


def _left_out(key: str, s: dict[str, Any], built: Built) -> list[list[str]]:
    """Every given fact that did not get into the search, with what the person can do about it."""
    tell = {**SITES[key]["tell"], **built.get("tell", {}),
            **{fact: advice for fact, (_, advice) in built.get("partly", {}).items()}}
    # These are not lost: build() makes a search of its own for them.
    later = {"also"} if SITES[key]["open"] == "link" and key != "other" else set()
    if SITES[key]["kind"] == "Newspapers" and s.get("sex") == "woman" and built.get("more"):
        later |= {"spouse_given", "spouse_surname"}
    out = []
    for fact in s:
        if fact in built["used"] | later and fact not in built.get("partly", {}):
            continue
        value = ", ".join(s[fact]) if isinstance(s[fact], list) else s[fact]
        name, advice = FIELDS[fact], tell.get(fact)
        if fact in ("from", "to"):
            name, value, advice = "dates", span_text(s), tell.get("from")
        if fact == "sex" or fact == "event" and not advice:  # these two only steer the search
            continue
        if [name, value, advice or ""] not in out:
            out.append([name, value, advice or ""])  # no advice: the archive has no use for this fact
    return out


def _filled(s: dict[str, Any], built: Built) -> list[list[str]]:
    """The facts that the link or line holds already, so that the person can check them at a glance.
    `held` is what it holds of a fact, if that is only a part of it. Empty: the fact has a search of its own."""
    out, held = [], built.get("held", {})
    for fact in s:
        if held.get(fact):
            out.append([FIELDS[fact], held[fact]])
        elif fact not in held and fact in built["used"] and fact not in ("sex", "to", "url", "line"):
            value = built["partly"][fact][0] if fact in built.get("partly", {}) else ", ".join(s[fact]) \
                if isinstance(s[fact], list) else in_words(s) if fact == "from" else s[fact]
            out.append(["dates" if fact == "from" else FIELDS[fact], value])
    return out


EMPTY: Built = {"site": "", "url": "", "line": "", "fields": [], "filled": [], "left_out": [], "more": [], "note": "",
                "doubts": [], "problems": []}


def build(key: str, raw: dict[str, Any]) -> Built:
    """One search for one archive: url, line, fields, filled, left_out, more, note, doubts and problems."""
    if key not in SITES:
        raise ValueError(f"Unknown archive: {key}. Known: {', '.join(SITES)}")
    s, site = clean(raw), SITES[key]
    made = site["build"](s)
    if "missing" in made:
        return {**EMPTY, "site": key, "problems": [made["missing"]]}
    out = {**EMPTY, "site": key, "url": made.get("url", ""), "line": made.get("line", ""), "fields": made.get("fields", []),
           "filled": _filled(s, made), "left_out": _left_out(key, s, made), "more": [], "note": made.get("note", ""),
           "doubts": doubts(key, s), "problems": sign_problems(key, s)}
    if not (full_name(s) or s.get("words") or out["fields"] or key in ("familysearch-film", "other")
            or s.get("father_surname") or s.get("mother_surname")):
        out["problems"].append("Give a name or other words to search for.")
    follow = list(made.get("more", []))
    if "also" not in made["used"] and site["open"] == "link" and key != "other":
        follow += [(f"With the spelling “{v}”", with_name(s, surname=v, also="")) for v in s.get("also", [])]
    for item in follow:
        if isinstance(item, tuple):
            label, facts = item
            again = site["build"](clean(facts))
            item = {"label": label, "url": again.get("url", ""), "line": again.get("line", ""), "fields": again.get("fields", [])}
        entry = {"label": item["label"], "url": item.get("url", "") if site["open"] == "link" else "",
                 "line": item.get("line", ""), "fields": item.get("fields", [])}
        if [entry["url"], entry["line"], entry["fields"]] != [out["url"] if site["open"] == "link" else "", out["line"], out["fields"]]:
            out["more"].append(entry)
    return out


def describe(key: str) -> dict[str, Any]:
    """The table entry without its code, for the page and for `desk.py sites --json`."""
    site = SITES[key]
    signs = site["signs"]
    return {
        "key": key, "name": site["name"], "host": site["host"], "kind": site["kind"], "cost": site["cost"],
        "why": why_human(key), "open": site["open"], "link": site["link"], "save": site["save"], "facts": site["facts"],
        "signs": "" if signs == {} else "None. Write each spelling." if signs is None else " ".join(
            x for x in (f"{signs['one']} is one letter." if "one" in signs else "",
                        f"{signs['many']} is several letters." if "many" in signs else "") if x),
        "source": site["source"], "checked": CHECKED,
    }
