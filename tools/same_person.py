#!/usr/bin/env python3
"""Is this the same person? A score by rules that a person can follow (stdlib Python 3.10+).

Two records name a person. This tool compares them field by field, gives points, and says one of three things:
  likely the same          12 points or more, a father, mother or spouse agrees, and no field conflicts
  for a person to decide   everything between: some agreement, a conflict, or too little to compare
  likely not the same      the conflicts weigh as much as the agreement or more, or something cannot be

A score is a lead and not proof. A matching name is not an identity: two cousins can share a name, a year
and a village. Read both records before you join them. The middle band is wide on purpose.

  python3 tools/same_person.py A.json B.json [--json]
  python3 tools/same_person.py A.json --many CANDIDATES.json      rank several candidates for one record
  python3 tools/same_person.py --a given=Abraham --a surname=Lincoln --a age=51 --a year=1860 \\
      --b given=Abram --b "surname=Lincoln|Linkhorn" --b born=1809

A record is a small JSON object. Every field may be missing, and a missing field gives no points:
  label                    what the record is, for the report: "1860 census, Springfield"
  given, surname, sex      `A|B` in a name means that both forms are known for this person
  born                     the year of birth; or `age` and `year` (the year of the record)
  birth_place, residence   from small to large, with commas, written out: "Springfield, Sangamon, Illinois"
  father, mother, spouse   their names
  child_born               the year in which a child of this person was born
  by_self                  true if the person gave the facts of this record themselves

Points for agreement and for a conflict:
  given 3 / -5    surname 4 / -4    born 3 / -4    birth_place 2 / -2    sex 1 / cannot be
  father 3 / -3   mother 3 / -3     spouse 3 / -1  residence 2 / 0 (people move)

How it compares:
  - Names lose accents, capital letters and signs. Two name words agree if they are equal, or if the table
    below says that they are forms of one name (William, Wm, Willem). They agree in part (two thirds of the
    points) if they are one patronymic with another ending (Klaasen, Klaasz, Klaasdr), or if both have five
    letters or more and are spelled nearly alike (Jaro-Winkler 0.88 or more: Dinkel, Dinkell). An initial that
    fits gives 1 point. Mc and Mac are one. A woman's other surname takes no points: it can change at marriage.
  - An age gives two years of birth, because the birthday can come before or after the day of the record.
    Years that fit give 3 points, 1 or 2 years apart give 2, up to 5 apart give nothing, more is a conflict.
  - Places: the same smallest place gives all points. If one record names only the larger place, half.
  - What cannot be: a man in one record and a woman in the other; a parent younger than 12 at the birth of
    the child; years of birth more than 3 apart when the person gave both themselves.

With --many, the tool says when two candidates fit, and then it calls none of them "likely the same".
It ends with 0 for a clear answer, with 1 when a person must decide, and with 2 for wrong use.
Limits: it knows no map, no history and no count of names, so John Smith scores like Phillip Dinkel. It does
not know that Lincoln and Linkhorn are one family: write both. It reads no record and it sends nothing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

FIELDS = ("label", "given", "surname", "sex", "born", "age", "year", "birth_place", "residence", "father", "mother", "spouse", "child_born", "by_self")
POINTS = {"given": (3, -5), "surname": (4, -4), "born": (3, -4), "birth_place": (2, -2), "residence": (2, 0),
          "father": (3, -3), "mother": (3, -3), "spouse": (3, -1), "sex": (1, 0)}  # field: (agreement, conflict)
SAME, PERSON, NOT = "likely the same", "for a person to decide", "likely not the same"
SAME_FROM, CLOSE, NEARLY, PART, LITTLE = 12, 3, 0.88, 0.67, 0.34
REMINDER = "A score is a lead and not proof. A matching name is not an identity. Read both records before you join them."
ENDINGS = ("sdr", "sen", "son", "sz", "dr", "s")  # of a patronymic, the longest first
SEXES = {"m": "m", "male": "m", "man": "m", "f": "f", "female": "f", "woman": "f"}
NOT_A_NAME = ("county", "co", "township", "twp", "parish")
# Forms that can be one name, the usual form first. A short list for English, Dutch, German and Scandinavian records. No word is in two groups.
FORMS = """
abraham abram abm abe bram  ;  alexander alex alexr alec sander  ;  andrew andw andy andries andreas anders
ann anna anne annie nancy antje annetje  ;  anthony antony tony anton antonius antoine  ;  benjamin benj ben benny
bridget biddy brigid bridie  ;  catherine catharine katherine katharine kathryn cathrine catharina katharina kate katie kitty trijntje  ;  charles chas charlie carl karl karel carolus
cornelius cornelis kees cees  ;  daniel danl dan danny  ;  david davd dave davy
dorothy dorothea dolly dora  ;  edward edw edwd ed eddie ned eduard  ;  elizabeth elisabeth eliza betsy betsey betty bess bessie beth lizzie liz elsbeth lisbeth
frances fanny fannie  ;  francis frank franz frans franciscus  ;  frederick fredk fred freddie friedrich fritz frederik
george geo georg jorge  ;  gerard gerrit gerhard gerardus  ;  helen helena ellen nellie nell
henry hy harry hank hendrik hendrick heinrich henri henricus  ;  jacob jacobus jakob jaap  ;  james jas jim jimmy jamie
jane jennie jenny janie  ;  johanna joanna johanne  ;  john jno jon johannes joannes johann johan jan hans jack juan giovanni
joseph jos joe josef jose giuseppe  ;  lawrence laurence larry lars laurens lorenz  ;  louis lewis ludwig lodewijk
margaret margt maggie peggy meg margaretha margareta greta grietje marguerite  ;  martha patty mattie marta  ;  mary maria marie polly molly mollie mamie
matthew matt matthias mathias matthijs thijs  ;  michael michl mike michel michiel mick  ;  nicholas nick nicolaas nikolaus klaas claas niklas
patrick patk pat paddy  ;  peter pieter piet petrus pete pierre pedro peder  ;  philip phillip phil philipp philippus
richard richd rich dick rick  ;  robert robt rob bob bobby  ;  samuel saml sam sammy
sarah sara sally sadie  ;  stephen steven steve stephan stefan  ;  susan susanna susannah susie sukey
thomas thos tom tommy tomas  ;  william wm will willem wilhelm wilhelmus bill billy willie guillaume
"""
FORM_OF = {word: group.split()[0] for group in re.split(r"[;\n]", FORMS) for word in group.split()}

Record = dict[str, Any]


class Refused(Exception):
    """Wrong use. The message says what to do next."""


def letters(text: str) -> str:
    """A name without accents, capital letters, spaces and signs."""
    return "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if c.isalpha())


def words(text: str) -> list[str]:
    return [w for w in (letters(part) for part in re.split(r"[\s|.,/-]+", text)) if w]


def jaro_winkler(a: str, b: str) -> float:
    """1 for the same word, 0 for nothing in common. Letters that agree near the same place count, and the first four count more."""
    if not a or not b:
        return 0.0
    reach = max(len(a), len(b)) // 2 - 1
    in_a, in_b = [False] * len(a), [False] * len(b)
    for i, letter in enumerate(a):
        for j in range(max(0, i - reach), min(len(b), i + reach + 1)):
            if not in_b[j] and b[j] == letter:
                in_a[i] = in_b[j] = True
                break
    left, right = [c for c, hit in zip(a, in_a) if hit], [c for c, hit in zip(b, in_b) if hit]
    if not left:
        return 0.0
    moved = sum(x != y for x, y in zip(left, right)) / 2
    jaro = (len(left) / len(a) + len(left) / len(b) + (len(left) - moved) / len(left)) / 3
    start = next((i for i, (x, y) in enumerate(zip(a[:4], b[:4])) if x != y), min(len(a), len(b), 4))
    return jaro + start * 0.1 * (1 - jaro)


def stem(name: str) -> str:
    """A patronymic without its ending: Klaasen, Klaason, Klaas, Klaasz and Klaasdr all give `klaa`."""
    return next((name[:-len(end)] for end in ENDINGS if name.endswith(end) and len(name) - len(end) >= 3), name)


def alike(a: str, b: str, surname: bool = False) -> tuple[float, str]:
    """(share of the points, why) for two name words. A share of 0 is a conflict."""
    if a == b:
        return 1.0, "the same"
    if not surname and FORM_OF.get(a, a) == FORM_OF.get(b, b):  # the table is for given names: Henry and Harry are two surnames
        return 1.0, "forms of one name"
    if min(len(a), len(b)) == 1:
        return (LITTLE, "an initial that fits") if a[0] == b[0] else (0.0, "another initial")
    if surname and re.sub("^mc", "mac", a) == re.sub("^mc", "mac", b):
        return 1.0, "Mc and Mac are one"
    if surname and stem(a) == stem(b):  # the table is not asked here: Dickson, Richardson, Larsen and Hansen are four families
        return PART, "one name with another ending"
    if min(len(a), len(b)) >= 5 and jaro_winkler(a, b) >= NEARLY:
        return PART, "spelled nearly alike"
    return 0.0, "different names"


def best(pairs: Any) -> tuple[float | None, str]:
    """The pair of words that agrees most. A field without a letter in it gives nothing."""
    return max(pairs, key=lambda pair: pair[0], default=(None, "no name to compare"))


def whole_name(a: str, b: str, hers: bool) -> tuple[float | None, str]:
    """Two whole names, such as those of two fathers. With two words or more, the last word is the surname."""
    def pair(x: list[str], y: list[str]) -> tuple[float, str]:
        given, why = best(alike(p, q) for p in (x[:-1] or x) for q in (y[:-1] or y))
        if not given or len(x) < 2 or len(y) < 2:
            return (min(given, PART), "the given name fits, and a surname is missing") if given else (0.0, "different given names")
        family = alike(x[-1], y[-1], True)[0]
        if not family:
            return (LITTLE, "the given name fits; her surname can be that of her birth or of her marriage") if hers else (0.0, "another surname")
        return min(given, family), why
    return best(pair(x, y) for x in map(words, a.split("|")) for y in map(words, b.split("|")) if x and y)


def place(a: str, b: str) -> tuple[float | None, str]:
    """Two places, each from small to large. The tool has no map: it compares the words."""
    def near(x: str, y: str) -> bool:
        return x == y or min(len(x), len(y)) >= 5 and jaro_winkler(x, y) >= NEARLY
    x, y = ([p for p in ("".join(w for w in words(part) if w not in NOT_A_NAME) for part in text.split(",")) if p] for text in (a, b))
    larger = any(near(p, q) for p in x[1:] for q in y[1:])
    if not x or not y:
        return None, "no place to compare"
    if near(x[0], y[0]):
        return (1.0, "the same place") if larger or len(x) == 1 or len(y) == 1 else (None, "the same name, but the larger places differ: look at a map")
    if any(near(x[0], q) for q in y[1:]) or any(near(y[0], p) for p in x[1:]):
        return 0.5, "one record names only the larger place"
    return (None, "the larger place is the same and the smaller ones differ: look at a map") if larger else (0.0, "different places")


def born(one: Record) -> tuple[int, int] | None:
    """The first and the last year in which this person can be born. An age gives two years, not one."""
    if "born" in one:
        return one["born"], one["born"]
    return (one["year"] - one["age"] - 1, one["year"] - one["age"]) if "age" in one else None


def years(span: tuple[int, int]) -> str:
    return str(span[0]) if span[0] == span[1] else f"{span[0]}-{span[1]}"


def cannot_be(a: Record, b: Record) -> list[str]:
    """What rules out that the two records are one person, whatever the points say."""
    out, one, two = [], born(a), born(b)
    if "sex" in a and "sex" in b and a["sex"] != b["sex"]:
        out.append("One record says a man and the other a woman.")
    if one and two and a.get("by_self") and b.get("by_self") and max(one[0] - two[1], two[0] - one[1]) > 3:
        out.append(f"The person gave both years of birth themselves ({years(one)} and {years(two)}), and they are more than 3 years apart.")
    for parent, span in ((a, two), (b, one)):
        if "child_born" in parent and span and span[0] > parent["child_born"] - 12:
            out.append(f"One record names a child born in {parent['child_born']}. The other gives a birth in {years(span)}: a parent younger than 12 cannot be.")
    return out


def compare(a: Record, b: Record) -> dict[str, Any]:
    """The points for each field that both records have, and one of the three results."""
    rows: list[dict[str, Any]] = []

    def row(field: str, share: float | None, why: str, left: str = "", right: str = "") -> None:
        agree, conflict = POINTS[field]
        points = 0 if share is None else conflict if share == 0 else max(1, round(agree * share))
        rows.append({"field": field, "a": left or str(a[field]), "b": right or str(b[field]), "points": points, "why": why})

    both = [f for f in POINTS if f in a and f in b]
    if "given" in both:
        row("given", *best(alike(x, y) for x in words(a["given"]) for y in words(b["given"])))
    if "surname" in both:
        share, why = best(alike(x, y, True) for x in map(letters, a["surname"].split("|")) for y in map(letters, b["surname"].split("|")) if x and y)
        if share == 0 and "f" in (a.get("sex"), b.get("sex")):
            share, why = None, "another surname; a woman's surname can change at marriage, so no points are taken"
        row("surname", share, why)
    one, two = born(a), born(b)
    if one and two:
        gap = max(one[0] - two[1], two[0] - one[1], 0)
        share, why = ((1.0, "the years fit") if gap == 0 else (PART, f"{gap} apart: ages in old records drift") if gap <= 2 else
                      (None, f"{gap} years apart, which happens in old records: no points") if gap <= 5 else (0.0, f"{gap} years apart"))
        row("born", share, why, years(one), years(two))
    for field in ("birth_place", "residence"):
        if field in both:
            share, why = place(a[field], b[field])
            row(field, share, why + ("; people move, so no points are taken" if field == "residence" and share == 0 else ""))
    for field in ("father", "mother", "spouse"):
        if field in both:
            row(field, *whole_name(a[field], b[field], field == "mother" or field == "spouse" and "f" not in (a.get("sex"), b.get("sex"))))
    if "sex" in both and a["sex"] == b["sex"]:
        row("sex", 1.0, "the same")

    hard, total = cannot_be(a, b), sum(r["points"] for r in rows)
    conflict = [r["field"] for r in rows if r["points"] < 0]
    relative = any(r["points"] > 0 for r in rows if r["field"] in ("father", "mother", "spouse"))
    if hard or conflict and total <= 0:
        result, why = NOT, " ".join(hard) or "The conflicts weigh as much as the agreement, or more."
    elif total >= SAME_FROM and relative and not conflict:
        result, why = SAME, f"{total} points, a father, mother or spouse agrees, and no field conflicts."
    else:
        reasons = ["The two records share no field."] if not rows else [
            f"A field conflicts ({', '.join(conflict)})." if conflict else "",
            "" if relative else "No father, mother or spouse agrees, and a name, a year and a place are not an identity.",
            f"The total of {total} is under {SAME_FROM}." if total < SAME_FROM else "",
            "The same parent and another given name: a brother or a sister looks like this." if "given" in conflict and relative else ""]
        result, why = PERSON, " ".join(r for r in reasons if r)
    return {"a": label(a, "A"), "b": label(b, "B"), "fields": rows, "cannot_be": hard, "total": total, "result": result, "why": why}


def rank(a: Record, candidates: list[Record]) -> dict[str, Any]:
    """Every candidate against one record, the best first. Two candidates that fit are never both called the same person."""
    found = sorted(({**compare(a, c), "b": label(c, f"candidate {n}")} for n, c in enumerate(candidates, 1)), key=lambda r: (bool(r["cannot_be"]), -r["total"]))
    live = [r for r in found if r["result"] != NOT]
    fit = [r for r in live if r["result"] == SAME or live[0]["total"] - r["total"] <= CLOSE]
    note = ""
    if len(fit) > 1:
        scores = "; ".join(f"{r['b']}: {r['total']:+d}" for r in fit)
        note = (f"{'Two' if len(fit) == 2 else len(fit)} candidates fit: do not choose by score ({scores}). "
                "Look for a record that tells them apart, or put the question on the human desk.")
        for r in fit:
            if r["result"] == SAME:
                r["result"], r["why"] = PERSON, "Another candidate fits this record too. " + r["why"]
    return {"a": label(a, "A"), "candidates": found, "note": note}


def label(one: Record, name: str) -> str:
    return str(one.get("label") or " ".join(one[k] for k in ("given", "surname") if k in one) or name)


def checked(data: Any, name: str) -> Record:
    """One record, checked. A field with a wrong name is refused, so that a slip does not pass as `unknown`."""
    if not isinstance(data, dict):
        raise Refused(f"{name} is not a record. Write it as a JSON object, such as {{\"given\": \"Abraham\", \"surname\": \"Lincoln\"}}.")
    unknown = sorted(set(data) - set(FIELDS))
    if unknown:
        raise Refused(f"{name} has a field that the tool does not know: {', '.join(unknown)}. The fields are: {', '.join(FIELDS)}.")
    out = {key: str(value).strip() for key, value in data.items() if value is not None and str(value).strip()}
    for key in ("born", "age", "year", "child_born"):
        if key in out and not re.fullmatch(r"\d{1,4}", out[key]):
            raise Refused(f"{name}: {key} must be a whole number, such as 1809. For a year that is not sure, leave the field out.")
    out.update({key: int(out[key]) for key in ("born", "age", "year", "child_born") if key in out})
    if "sex" in out:
        if out["sex"].casefold() not in SEXES:
            raise Refused(f"{name}: sex must be m or f. If the record does not say it, leave the field out.")
        out["sex"] = SEXES[out["sex"].casefold()]
    if "age" in out and "born" not in out and ("year" not in out or out["age"] > 120):
        raise Refused(f"{name}: an age needs the year of the record, and it is 120 at most: age=51 year=1860.")
    if "by_self" in out:
        out["by_self"] = out["by_self"].casefold() in ("true", "yes", "1")
    return out


def read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise Refused(f"{path} cannot be read as JSON: {err}") from None


def in_words(found: dict[str, Any]) -> list[str]:
    lines = [f"  {r['field']:<12}{(r['a'] + ' / ' + r['b'])[:58]:<60}{r['points']:+3d}  {r['why']}" for r in found["fields"]]
    lines += [f"  CANNOT BE   {line}" for line in found["cannot_be"]]
    return [*lines, f"  {'total':<72}{found['total']:+3d}", f"  Result: {found['result']}. {found['why']}"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", type=Path, help="A.json and B.json: one record each")
    p.add_argument("--many", type=Path, help="a JSON list of candidates for record A")
    p.add_argument("--a", action="append", default=[], metavar="FIELD=VALUE", help="a field of record A; more than once")
    p.add_argument("--b", action="append", default=[], metavar="FIELD=VALUE", help="a field of record B")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        if len(args.files) > 2 or any("=" not in item for item in args.a + args.b):
            raise Refused("Give two records at most, and each option as FIELD=VALUE: --a given=Abraham --a surname=Lincoln")
        files = [read(path) for path in args.files] + [{}, {}]
        a, b = (checked({**data, **dict(item.split("=", 1) for item in options)} if isinstance(data, dict) else data, name)
                for data, options, name in zip(files, (args.a, args.b), ("Record A", "Record B")))
        if not a or bool(b) == bool(args.many):
            raise Refused("Give record A, and then record B or --many CANDIDATES.json: python3 tools/same_person.py A.json B.json")
        if args.many:
            listed = read(args.many)
            if not isinstance(listed, list) or not listed:
                raise Refused(f"{args.many} must be a JSON list of records: [{{\"given\": \"Abraham\"}}, ...]")
            found = rank(a, [checked(c, f"Candidate {n}") for n, c in enumerate(listed, 1)])
            clear = not found["note"] and all(r["result"] != PERSON for r in found["candidates"])
        else:
            found = compare(a, b)
            clear = found["result"] != PERSON
    except Refused as err:
        print(f"REFUSED: {err}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({**found, "reminder": REMINDER}, indent=2, ensure_ascii=False))
    elif args.many:
        print(f"A: {found['a']}")
        for number, one in enumerate(found["candidates"], 1):
            print(f"\n{number}. {one['b']}\n" + "\n".join(in_words(one)))
        print(("\n" + found["note"] if found["note"] else "") + "\n" + REMINDER)
    else:
        print(f"A: {found['a']}\nB: {found['b']}\n" + "\n".join(in_words(found)) + "\n" + REMINDER)
    return 0 if clear else 1


if __name__ == "__main__":
    sys.exit(main())
