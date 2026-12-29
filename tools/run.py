#!/usr/bin/env python3
"""Rules for a run without a person (stdlib Python 3.10+).

When agents work for hours and nobody is there, three things must hold: a limit, a reason for every stop,
and a switch that only the person sets.

For agents:
  python3 tools/run.py start --minutes 120 --requests 60 --label "1860 census, Sangamon County"
  python3 tools/run.py tick --requests 2      before each step: may the run go on? 0 yes, 2 no
  python3 tools/run.py stop --why "..."       end the run, with the reason
  python3 tools/run.py report --found "..." --checked "..." --not-checked "..." --limits "..." --decide "..."
  python3 tools/run.py status [--json]

For the person:
  python3 tools/run.py switch                 what the switch says
  python3 tools/run.py switch wait            agents start no new step, and ask again later
  python3 tools/run.py switch stop            agents end the run and hand over
  python3 tools/run.py switch go

The rules:
  - No run without both limits: minutes on the clock, and requests to archives. 12 hours is the longest run.
    `tick --requests N` counts the requests since the last tick. A request that failed or found nothing counts too.
  - `tick` answers GO, WAIT or STOP. A limit that is reached and a switch on `stop` mean STOP, every time.
  - Every run ends with a reason (`stop --why`) and a hand-over (`report`). The next run starts only after both.
  - The hand-over has five parts: Found, Checked, Not checked, Limits reached, For the person to decide.
    No part may be missing. "Not checked" may not say "nothing": an agent that checked everything writes what
    "everything" was. "Limits reached" may not say "none" when the run reached one.
  - While the switch says `wait` or `stop`, no run starts. A switch file that nobody can read means `stop`.
  - A scheduled job proposes, and a person decides. This tool starts nothing by itself, and it has no timer.

`switch go|wait|stop` works only in a terminal with a person at it. That is a reminder and not a wall: an
agent that wants to can write the small file itself, or pretend to be a terminal. The rules in AGENTS.md stay
the rules. The limits count what agents report with `tick`: the tool cannot see a request that nobody counts.
The runs are in `runs.json` and the switch is the file `run-switch`, both in the shared coordinator folder.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coord  # noqa: E402

LONGEST = 12 * 60  # minutes
WORDS = ("go", "wait", "stop")
PARTS = (("found", "Found"), ("checked", "Checked"), ("not_checked", "Not checked"), ("limits", "Limits reached"), ("decide", "For the person to decide"))
# An answer that says nothing. It is fine for "Found", and never for "Not checked".
BARE = re.compile(r"(?:none|nothing|no|nil|n/?a|all|everything|(?:all|everything|nothing)(?: (?:was|were|is))? (?:checked|left|missed|skipped|open))?\W*", re.I)
HAND_OVER = "python3 tools/run.py report --found \"...\" --checked \"...\" --not-checked \"...\" --limits \"...\" --decide \"...\""

Run = dict[str, Any]


class Refused(Exception):
    """What the tool does not do. The message says what to do next."""


def now() -> float:
    return time.time()


def clock(moment: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(moment))


def switch() -> str:
    """go, wait or stop. No file means go. A file that says anything else means stop: a run never goes on blind."""
    path = coord.coord_dir() / "run-switch"
    try:
        said = path.read_text(encoding="utf-8").split()[:1] if path.exists() else ["go"]
    except (OSError, ValueError):
        said = []
    return said[0] if said and said[0] in WORDS else "stop"


def set_switch(word: str, by: str) -> None:
    """Write the switch. Only call this for a person: the command asks for a terminal, and the human desk knows its person by the key."""
    path = coord.coord_dir() / "run-switch"
    new = path.with_suffix(".tmp")
    new.write_text(f"{word}\n{coord.now_iso()} {by}\n", encoding="utf-8")
    new.replace(path)


def person_here() -> bool:
    """True in a terminal with a person at it. An agent's command has no terminal. A reminder, not a wall."""
    return sys.stdin.isatty() and sys.stdout.isatty()


@contextlib.contextmanager
def runs(write: bool = False) -> Iterator[list[Run]]:
    """All runs, the newest last, under their lock."""
    path = coord.coord_dir() / "runs.json"
    with coord.file_lock(path.with_suffix(".lock")):
        if path.is_file() and not isinstance(coord.read_json(path, None), list):
            raise Refused(f"{path.name} cannot be read. Nothing was written, so that nothing gets lost. Look at the file: python3 tools/coord.py where")
        rows = coord.read_json(path, [])
        yield rows
        if write:
            coord.write_json(path, rows)


def used(run: Run) -> int:
    """Whole minutes on the clock, until now or until the end of the run."""
    return int((run.get("ended_at", now()) - run["started_at"]) // 60)


def reached(run: Run) -> list[str]:
    """The limits that this run has reached, in words."""
    out = [f"the limit of {run['minutes']} minutes"] if now() - run["started_at"] >= run["minutes"] * 60 else []
    return out + ([f"the limit of {run['requests']} requests"] if run["requests_used"] >= max(run["requests"], 1) else [])


def counts(run: Run) -> str:
    return f"{used(run)} of {run['minutes']} minutes, {run['requests_used']} of {run['requests']} requests"


def cmd_start(args: argparse.Namespace) -> dict[str, Any]:
    if args.minutes is None or args.requests is None or not 1 <= args.minutes <= LONGEST or args.requests < 0:
        raise Refused(f"A run needs both limits: --minutes N (1 to {LONGEST}) and --requests N (0 or more). Ask the person how long and how many, or choose small numbers.")
    with runs(write=True) as rows:
        last = rows[-1] if rows else {}
        if last and "ended_at" not in last:
            raise Refused(f"{last['id']} is still going ({counts(last)}). End it first: python3 tools/run.py stop --why \"...\"")
        if last and not last.get("report"):
            raise Refused(f"{last['id']} has no hand-over yet. Write it first: {HAND_OVER}")
        if switch() != "go":
            raise Refused(f"The switch says {switch()}. Only the person sets it back: python3 tools/run.py switch go (in a terminal). Tell the person, and start nothing.")
        run = {"id": f"RUN{len(rows) + 1:03d}", "label": " ".join(args.label.split()), "who": args.who or "agent", "minutes": args.minutes, "requests": args.requests,
               "started": coord.now_iso(), "started_at": now(), "requests_used": 0, "ticks": 0, "reached": []}
        rows.append(run)
    say = f"{run['id']} started: {run['minutes']} minutes and {run['requests']} requests at most. Before each step: python3 tools/run.py tick --requests N"
    return {"code": 0, "say": say, "run": run}


def cmd_tick(args: argparse.Namespace) -> dict[str, Any]:
    if args.requests < 0:
        raise Refused("--requests counts the requests since the last tick, so it is 0 or more.")
    with runs(write=True) as rows:
        run = rows[-1] if rows and "ended_at" not in rows[-1] else None
        if not run:
            return {"code": 2, "go": False, "word": "stop", "say": "STOP: no run is going, and nothing runs without a limit. "
                    "Start one: python3 tools/run.py start --minutes N --requests N"}
        run["requests_used"] += args.requests
        run["ticks"] += 1
        said, over = switch(), reached(run)
        run["reached"] += [r for r in ([*over, "the switch on stop"] if said == "stop" else over) if r not in run["reached"]]
    end = f"End the run and hand over: python3 tools/run.py stop --why \"...\", then {HAND_OVER}"
    if said == "stop":
        word, say = "stop", f"STOP: the person set the switch to stop. Start no new step. {end}"
    elif over:
        word, say = "stop", f"STOP: {' and '.join(over)} is reached ({counts(run)}). Start no new step. {end}"
    elif said == "wait":
        word, say = "wait", "WAIT: the person set the switch to wait. Start no new step, and ask again in a few minutes: python3 tools/run.py tick"
    else:
        word, say = "go", f"GO: {counts(run)}."
    return {"code": 0 if word == "go" else 2, "go": word == "go", "word": word, "say": say, "run": run}


def cmd_stop(args: argparse.Namespace) -> dict[str, Any]:
    why = " ".join(args.why.split())
    if not why:
        raise Refused("Every stop has a reason: python3 tools/run.py stop --why \"The time limit is reached.\"")
    with runs(write=True) as rows:
        run = rows[-1] if rows and "ended_at" not in rows[-1] else None
        if not run:
            raise Refused("No run is going, so there is nothing to stop. See the last one: python3 tools/run.py status")
        run["reached"] += [r for r in reached(run) if r not in run["reached"]]  # also when no tick saw it
        run.update({"ended": coord.now_iso(), "ended_at": now(), "why": why})
    return {"code": 0, "say": f"{run['id']} ended after {counts(run)}. Reason: {why}\nNow the hand-over: {HAND_OVER}", "run": run}


def cmd_report(args: argparse.Namespace) -> dict[str, Any]:
    parts = {key: [" ".join(text.split()) for text in getattr(args, key) or [] if text.strip()] for key, _ in PARTS}
    missing = [title for key, title in PARTS if not parts[key]]
    if missing:
        raise Refused(f"The hand-over is not complete. Missing: {', '.join(missing)}. All five parts are needed. If a part is empty, say so in words. {HAND_OVER}")
    if all(BARE.fullmatch(text) for text in parts["not_checked"]):
        raise Refused("\"Not checked\" may not be empty. Name what you did not check: which records, which years, which places. "
                      "If you checked everything, write what \"everything\" was.")
    with runs(write=True) as rows:
        run = rows[-1] if rows else None
        if not run or "ended_at" not in run:
            raise Refused("The hand-over comes after the end of a run. End the run first: python3 tools/run.py stop --why \"...\"")
        if run.get("report"):
            raise Refused(f"{run['id']} has its hand-over already, and it stays as it is. See it: python3 tools/run.py status")
        if run["reached"] and all(BARE.fullmatch(text) for text in parts["limits"]):
            raise Refused(f"This run reached {' and '.join(run['reached'])}. Say so under \"Limits reached\": --limits \"...\"")
        run["report"] = parts
    return {"code": 0, "say": "\n".join(in_words(run)), "run": run}


def cmd_status(_: argparse.Namespace) -> dict[str, Any]:
    with runs() as rows:
        run = rows[-1] if rows else None
    if not run:
        return {"code": 0, "say": f"No run yet. The switch says {switch()}.", "run": None, "switch": switch()}
    gap = "\n\n" if run.get("report") else "\n"
    return {"code": 0, "say": "\n".join(in_words(run)) + f"{gap}The switch says {switch()}.", "run": run, "switch": switch()}


def cmd_switch(args: argparse.Namespace) -> dict[str, Any]:
    if args.word and not person_here():
        raise Refused("Only the person sets the switch, in a terminal: python3 tools/run.py switch " + args.word + ". "
                      "If you are an agent, do not set it another way. Tell the person what you need, and wait.")
    if args.word:
        set_switch(args.word, "a person in a terminal")
    meaning = {"go": "Runs may go on.", "wait": "Agents start no new step, and ask again later.", "stop": "Agents end the run and hand over. No run starts."}[switch()]
    return {"code": 0, "say": f"The switch says {switch()}. {meaning}", "switch": switch()}


def in_words(run: Run) -> list[str]:
    """One run for a person to read, with its hand-over if it has one."""
    label = f" ({run['label']})" if run["label"] else ""
    if "ended_at" not in run:
        return [f"{run['id']}{label} is going since {clock(run['started_at'])}: {counts(run)}."]
    lines = [f"Hand-over of {run['id']}{label}" if run.get("report") else f"{run['id']}{label} has ended, and it has no hand-over yet: {HAND_OVER}",
             f"From {clock(run['started_at'])} to {clock(run['ended_at'])}: {counts(run)}.", f"It stopped because: {run['why']}"]
    for key, title in PARTS if run.get("report") else ():
        lines += ["", title, *(f"  - {text}" for text in run["report"][key])]
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("start", help="begin a run with its two limits")
    a.add_argument("--minutes", type=int, help=f"the longest time on the clock, {LONGEST} at most")
    a.add_argument("--requests", type=int, help="the most requests to archives")
    a.add_argument("--label", default="", help="what the run is for")
    a.add_argument("--who", default="")
    a = sub.add_parser("tick", help="may the run go on? 0 yes, 2 no")
    a.add_argument("--requests", type=int, default=0, help="the requests since the last tick, also those that failed")
    a = sub.add_parser("stop", help="end the run, with the reason")
    a.add_argument("--why", default="")
    a = sub.add_parser("report", help="the hand-over at the end of a run: all five parts")
    for key, title in PARTS:
        a.add_argument("--" + key.replace("_", "-"), dest=key, action="append", metavar="TEXT", help=f"{title}; more than once for more lines")
    sub.add_parser("status", help="the newest run, its hand-over and the switch")
    a = sub.add_parser("switch", help="for the person: go, wait or stop")
    a.add_argument("word", nargs="?", choices=WORDS)
    for a in sub.choices.values():
        a.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        found = {"start": cmd_start, "tick": cmd_tick, "stop": cmd_stop, "report": cmd_report, "status": cmd_status, "switch": cmd_switch}[args.cmd](args)
    except Refused as err:
        found = {"code": 2, "refused": str(err), "say": f"REFUSED: {err}"}
    code = found.pop("code")
    print(json.dumps(found, indent=2, ensure_ascii=False) if args.json else found["say"], file=sys.stderr if "refused" in found and not args.json else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
