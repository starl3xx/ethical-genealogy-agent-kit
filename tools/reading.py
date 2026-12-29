#!/usr/bin/env python3
"""How well does a reader read old handwriting? A test from your own settled words, and two reading rules (stdlib Python 3.10+).

The handwriting queue holds words that an agent could not read and that a person settled. They are the best
test that you have: your clerks, your scans, and an answer that a person gave. This tool makes a test of them.

  python3 tools/reading.py set                          make the private test set from the settled words
  python3 tools/reading.py sheet --out FOLDER           pictures under neutral names and a form, for the reader
  python3 tools/reading.py score ANSWERS --reader NAME  compare the filled form with the truth, and keep the run
  python3 tools/reading.py qualify ANSWERS --reader NAME    may this reader be the blind second reader?
  python3 tools/reading.py runs                         the runs so far

The points for one word:
   +1    right and certain
   +0.5  right, but unsure
    0    cannot read, or no answer
    0    wrong and unsure, but the true reading is one of the other readings
   -1    wrong and unsure, without the true reading
   -2    wrong and certain

"I cannot read this" does no harm. A reader that is wrong and certain puts a wrong ancestor into the tree, so
one such word stops `qualify`. Before it compares, the tool ignores capital letters and extra spaces, and
with --ignore-accents also accents.

Two reading rules are checks of their own (reading_rules.py), and this tool passes them on:

  python3 tools/reading.py order FILE             lines "entry number, date": is each date between its neighbours?
  python3 tools/reading.py changes BEFORE AFTER   did a correction step change a name, a date or a number?

Limits. Under about 20 words a score means little, and `qualify` says no. A pass is no proof for the next
word. The set is private and not locked: a reader that opens it knows the answers, so test a reader that sees
only the sheet folder. The tool trusts the queue: a word that an agent settled by itself is a wrong truth.
A sheet holds pieces of your scans. Keep it out of Git, and if a scan shows living people, a person decides
before it goes to a model of another company. The tool itself sends nothing anywhere.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coord  # noqa: E402
import handwriting_queue as hq  # noqa: E402
import reading_rules  # noqa: E402
from reading_rules import Refused  # noqa: E402

ENOUGH = 20  # under this many words a score means little
SHARE = 0.6  # the words in a set are the hard ones, so this is the share that `qualify` wants right
SURE = ("certain", "unsure", "cannot read")
POINTS = {"right and certain": 1.0, "right but unsure": 0.5, "cannot read": 0.0, "no answer": 0.0,
          "unsure, with the true reading among the others": 0.0, "wrong and unsure": -1.0, "wrong and certain": -2.0}
HOW_TO = """A reading test

Each word has a picture NAME-word (the word) and NAME-line (its whole line, to compare the letters).
Read the word in the word picture, and fill in answers.json. For each word give:

  "reading"         what the word says, letter by letter, as it is written. Do not make the spelling modern.
  "how_sure"        "certain", "unsure" or "cannot read"
  "other_readings"  with "unsure": every other reading that is possible, as a list: ["...", "..."]

Read only these pictures. Use no other file, no search, and nothing that you know about a family.
"cannot read" costs nothing. A wrong reading that you call certain costs the most.
Write your name or your model in "reader".
"""


# ---------------------------------------------------------------------------
# The test set, the sheet and the score
# ---------------------------------------------------------------------------
def folder() -> Path:
    d = hq.coord_dir() / "reading-test"
    d.mkdir(parents=True, exist_ok=True)
    return d


def norm(text: Any, plain: bool = False) -> str:
    """The form in which two readings are compared: no capital letters, single spaces and, if `plain`, no accents."""
    text = unicodedata.normalize("NFC", " ".join(str(text or "").split())).lower()
    if plain:
        text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return text


def build_set(items: list[dict[str, Any]], old: dict[str, Any]) -> dict[str, Any]:
    """The test words from the queue. A word keeps its neutral name when the set is made again."""
    names: dict[str, str] = dict(old.get("names") or {})
    words, left = [], {"still illegible": 0, "without a cropped picture": 0, "with a scan that changed before the decision": 0}
    for it in items:
        truth = (it.get("verified_reading") or "").strip()
        if it.get("verdict") not in ("confirmed", "alternate") or not truth:
            left["still illegible"] += 1
        elif not (it.get("word_crop") or it.get("line_crop")):
            left["without a cropped picture"] += 1
        elif it.get("image_sha256") and it.get("resolved_image_sha256") and it["image_sha256"] != it["resolved_image_sha256"]:
            left["with a scan that changed before the decision"] += 1  # the picture may not show what the person read
        else:
            name = names.setdefault(it["id"], f"W{len(names) + 1:03d}")
            others = [r for r in it.get("readings") or [] if norm(r) not in (norm(truth), "illegible")]
            words.append({"id": name, "item": it["id"], "truth": truth, "look_alikes": others,
                          "word_image": it.get("word_crop") or "", "line_image": it.get("line_crop") or ""})
    return {"made": hq.now_iso(), "words": words, "left_out": left, "names": names}


def load_set(path: str | None) -> tuple[dict[str, Any], Path, bool]:
    """(the set, the folder of its pictures, is it your own set?)"""
    file = Path(path).expanduser() if path else folder() / "set.json"
    test = coord.read_json(file, None)
    if not isinstance(test, dict) or not isinstance(test.get("words"), list):
        raise Refused(f"There is no test set at {file}." + ("" if path else " Make it first: python3 tools/reading.py set"))
    if not all(isinstance(w, dict) and w.get("id") and w.get("truth") for w in test["words"]):
        raise Refused(f"{file} is not a test set: each word needs an \"id\" and a \"truth\". See tests/fixtures/reading_set.json.")
    return test, (file.parent if path else hq.crops_dir()), not path


def read_answers(path: str, test: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], str]:
    """({word: answer}, reader) from a filled form. A row with nothing in it is no answer."""
    form = coord.read_json(Path(path).expanduser(), None)
    if not isinstance(form, dict) or not isinstance(form.get("words"), list) or any("truth" in row for row in form["words"] if isinstance(row, dict)):
        raise Refused(f"{path} is not the form of a sheet. Fill in the answers.json that `sheet` made.")
    known, out = {w["id"] for w in test["words"]}, {}
    for row in form["words"]:
        name = str(row.get("id", "")) if isinstance(row, dict) else ""
        if name not in known or name in out:
            raise Refused(f"The word {name or row!r} is not in this test set, or it is there twice. These answers belong to another set: make a new sheet.")
        reading, sure = " ".join(str(row.get("reading") or "").split()), str(row.get("how_sure") or "").strip().lower()
        if not reading and not sure:
            continue
        if sure not in SURE:
            raise Refused(f'{name}: "how_sure" must be "certain", "unsure" or "cannot read". It is {sure!r}.')
        if not reading and sure != "cannot read":
            raise Refused(f'{name} has no reading. Write a reading, or set "how_sure" to "cannot read".')
        others = row.get("other_readings") or []
        out[name] = {"reading": reading, "how_sure": sure, "others": [str(o) for o in others] if isinstance(others, list) else [str(others)]}
    return out, str(form.get("reader") or "").strip()


def judge(word: dict[str, Any], answer: dict[str, Any] | None, plain: bool) -> str:
    """Which row of the table this answer is."""
    if answer is None:
        return "no answer"
    if answer["how_sure"] == "cannot read":
        return "cannot read"
    truth = norm(word["truth"], plain)
    right = norm(answer["reading"], plain) == truth
    if answer["how_sure"] == "certain":
        return "right and certain" if right else "wrong and certain"
    if right:
        return "right but unsure"
    return "unsure, with the true reading among the others" if truth in (norm(o, plain) for o in answer["others"]) else "wrong and unsure"


def score(test: dict[str, Any], answers: dict[str, dict[str, Any]], plain: bool = False) -> dict[str, Any]:
    """The count of each kind of answer, the points, and the words that the reader got wrong and called certain."""
    counts = dict.fromkeys(POINTS, 0)
    bluffs = []
    for word in test["words"]:
        kind = judge(word, answers.get(word["id"]), plain)
        counts[kind] += 1
        if kind == "wrong and certain":
            read = answers[word["id"]]["reading"]
            bluffs.append({"id": word["id"], "read": read, "true": word["truth"],
                           "look_alike": norm(read, plain) in (norm(o, plain) for o in word.get("look_alikes") or [])})
    words, right = len(test["words"]), counts["right and certain"] + counts["right but unsure"]
    return {"words": words, "score": sum(POINTS[k] * n for k, n in counts.items()), "right": right,
            "share_right": round(right / words, 3) if words else 0.0, "counts": counts, "wrong_and_certain": bluffs, "accents_ignored": plain}


def verdict(result: dict[str, Any], share: float) -> list[str]:
    """Why this run does not qualify the reader. Nothing: it does."""
    why = []
    if result["words"] < ENOUGH:
        why.append(f"the set has {result['words']} word(s), and {ENOUGH} are needed before a pass means anything")
    if result["wrong_and_certain"]:
        why.append(f"{len(result['wrong_and_certain'])} word(s) wrong and certain, and one is too many")
    if result["right"] < share * result["words"]:  # the count itself: a rounded share can pass a reader that is just under
        why.append(f"{result['share_right']:.0%} right, and {share:.0%} is needed")
    return why


def cmd_set(args: argparse.Namespace) -> int:
    with coord.file_lock(folder() / "set.lock"):
        old = coord.read_json(folder() / "set.json", {} if not (folder() / "set.json").exists() else None)
        if not isinstance(old, dict):  # it holds the names of the words, and a new start would give old names to other words
            raise Refused(f"{folder() / 'set.json'} is damaged. Repair it or move it away, then run this again. After a new start, old sheets do not fit.")
        test = build_set(hq.list_items("resolved"), old)
        coord.write_json(folder() / "set.json", test)
    if args.json:
        print(json.dumps({k: test[k] for k in ("made", "left_out")} | {"words": len(test["words"])}, indent=2))
        return 0
    print(f"The test set has {len(test['words'])} word(s) that a person settled: {folder() / 'set.json'}")
    left = ", ".join(f"{n} {why}" for why, n in test["left_out"].items() if n)
    print(f"Left out: {left}." if left else "No settled word was left out.")
    if len(test["words"]) < ENOUGH:
        print(f"Under about {ENOUGH} words the score means little. Each word that a person settles on the desk makes the test better.")
    print("It holds the true readings. Keep it away from the reader, and give the reader only: python3 tools/reading.py sheet --out FOLDER")
    return 0


def cmd_sheet(args: argparse.Namespace) -> int:
    test, pictures, _ = load_set(args.set)
    out = Path(args.out).expanduser()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Refused(f"{out} is not an empty folder. Give a new folder, so that no old file tells the reader anything.")
    out.mkdir(parents=True, exist_ok=True)
    rows, shown = [], 0
    for word in test["words"]:
        row: dict[str, Any] = {"id": word["id"]}
        for kind in ("word", "line"):
            source = pictures / word[f"{kind}_image"] if word.get(f"{kind}_image") else None
            if source and source.is_file():
                row[f"{kind}_image"] = f"{word['id']}-{kind}{source.suffix.lower()}"
                coord.strip_image_metadata(source, out / row[f"{kind}_image"])  # no text chunk, no EXIF, no comment
        shown += len(row) > 1
        rows.append({**row, "reading": "", "how_sure": "", "other_readings": []})
    coord.write_json(out / "answers.json", {"reader": "", "words": rows})
    (out / "HOW-TO.txt").write_text(HOW_TO, encoding="utf-8")
    print(f"Wrote a sheet with {len(rows)} word(s), {shown} with a picture: {out}")
    if shown < len(rows):
        print(f"{len(rows) - shown} word(s) have no picture here. The reader can only answer \"cannot read\" for them.")
    print("Give the reader this folder and nothing else. It holds no true reading, no source and no file name of yours.")
    if shown:
        print("It holds pieces of your scans: keep it out of Git. If a scan shows living people, a person decides before a model of another company reads it.")
    print(f"Then: python3 tools/reading.py score {out / 'answers.json'} --reader NAME")
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    """`score` and `qualify`: the same count, and `qualify` adds the answer to one question."""
    test, _, own = load_set(args.set)
    answers, reader = read_answers(args.answers, test)
    reader = (args.reader or reader).strip()
    if not reader:
        raise Refused('Say who read: --reader NAME (a model or a person), or fill in "reader" in the form.')
    result = {"at": hq.now_iso(), "reader": reader, "command": args.action, **score(test, answers, args.ignore_accents)}
    if args.action == "qualify":
        if not 0 <= args.share <= 1:
            raise Refused("--share is a share of the words, from 0 to 1. For example --share 0.7.")
        result.update(share_needed=args.share, not_qualified=verdict(result, args.share))
        result["qualified"] = not result["not_qualified"]
    if own:  # a run keeps the names of the words, and never the true readings
        coord.append_jsonl(folder() / "runs.jsonl", {**result, "wrong_and_certain": [b["id"] for b in result["wrong_and_certain"]]})
    bad = bool(result.get("not_qualified") if args.action == "qualify" else result["wrong_and_certain"])
    if args.json:
        print(json.dumps({**result, "kept": own}, indent=2, ensure_ascii=False))
        return int(bad)
    print(f"Reader {reader}: {result['words']} word(s), {result['at'][:10]}")
    print(f"Score: {result['score']:g} of {result['words']}")
    for kind, n in result["counts"].items():
        print(f"  {n:>3}  {kind}  ({POINTS[kind]:+g} each)")
    print(f"Right: {result['right']} of {result['words']} ({result['share_right']:.0%})")
    if result["wrong_and_certain"]:
        print("Wrong and certain:")
        for b in result["wrong_and_certain"]:
            print(f"  {b['id']}  read {b['read']!r}, and the person read {b['true']!r}" + (" (a known look-alike)" if b["look_alike"] else ""))
    print("Compared without capital letters and extra spaces" + (", and without accents." if args.ignore_accents else ". Accents count (--ignore-accents)."))
    if args.action == "qualify":
        if result["qualified"]:
            print(f"QUALIFIED as the blind second reader: no word wrong and certain, and {result['share_right']:.0%} right ({args.share:.0%} needed).")
            print("A pass is no proof for the next word. It says that this reader did not bluff on these words. A person or a second record still settles each word.")
        else:
            print("NOT QUALIFIED as the blind second reader: " + "; ".join(result["not_qualified"]) + ".")
            print("Use another reader, or settle more words on the desk and test again.")
    elif result["words"] < ENOUGH:
        print(f"Under about {ENOUGH} words the score means little.")
    print(f"Kept in {folder() / 'runs.jsonl'}." if own else "Not kept: this is not your own test set.")
    return int(bad)


def cmd_runs(args: argparse.Namespace) -> int:
    runs = coord.read_jsonl(folder() / "runs.jsonl")
    if args.json:
        print(json.dumps(runs, indent=2, ensure_ascii=False))
        return 0
    for run in runs:
        passed = {True: "  QUALIFIED", False: "  not qualified"}.get(run.get("qualified"), "")
        print(f"{run['at'][:10]}  {run['reader']:<24} {run['score']:g} of {run['words']}, {len(run['wrong_and_certain'])} wrong and certain{passed}")
    if not runs:
        print("No run yet. Start with: python3 tools/reading.py set")
    return 0


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] in (["order"], ["changes"]):
        return reading_rules.main(raw)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    a = sub.add_parser("set", help="make the private test set from the words that a person settled")
    a.add_argument("--json", action="store_true")
    a = sub.add_parser("sheet", help="write a folder for the reader: pictures under neutral names and a form")
    a.add_argument("--out", required=True, help="a new, empty folder")
    a.add_argument("--set", help="another test set than your own, such as tests/fixtures/reading_set.json")
    for name, text in (("score", "compare a filled form with the truth"), ("qualify", "may this reader be the blind second reader?")):
        a = sub.add_parser(name, help=text)
        a.add_argument("answers", help="the filled answers.json of a sheet")
        a.add_argument("--reader", help="who read: a model or a person")
        a.add_argument("--set", help="another test set than your own; such a run is not kept")
        a.add_argument("--ignore-accents", action="store_true", help="count Müller and Muller as the same reading")
        a.add_argument("--json", action="store_true")
        if name == "qualify":
            a.add_argument("--share", type=float, default=SHARE, help=f"the share of words that must be right (default {SHARE})")
    a = sub.add_parser("runs", help="the runs so far")
    a.add_argument("--json", action="store_true")
    sub.add_parser("order", help="is each date of a register between its neighbours? (reading_rules.py)")
    sub.add_parser("changes", help="did a correction step change a name, a date or a number? (reading_rules.py)")
    args = p.parse_args(raw)
    handlers = {"set": cmd_set, "sheet": cmd_sheet, "score": cmd_score, "qualify": cmd_score, "runs": cmd_runs}
    try:
        return handlers[args.action](args)
    except Refused as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
