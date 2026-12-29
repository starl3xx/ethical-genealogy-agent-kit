#!/usr/bin/env python3
"""Made-up work for `python3 tools/desk.py demo` (stdlib Python 3.10+).

The Lincoln family is public history, and the Solheim family is invented. The three handwritten words are
from the 1860 census page with Abraham Lincoln's household, published by the U.S. National Archives.
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import desk
import handwriting_queue as handwriting

try:
    import setup
except ImportError:  # a copy of the desk without the setup page
    setup = None  # type: ignore[assignment]

PICTURES = Path(__file__).resolve().parents[1] / "docs" / "assets" / "desk-demo"

SEARCHES = [
    ("familysearch", {"given": "Abraham", "surname": "Lincoln", "from": "1860", "place": "Springfield, Sangamon, Illinois"},
     {"title": "The Lincoln household in the 1860 census", "branch": "Lincoln", "who": "Claude", "priority": 1,
      "why": "Two people in the house are not family. The page shows who they are, and who lived next door."}),
    ("familysearch-text", {"given": "Thomas", "surname": "Lincoln", "also": "Linkhorn", "from": "1803", "to": "1816", "place": "Hardin, Kentucky"},
     {"title": "Thomas Lincoln in the court books of Hardin County", "branch": "Lincoln", "who": "Codex", "priority": 1,
      "why": "He bought land here in 1803. A deed or a road order can name his neighbours."}),
    ("proquest", {"given": "Mary", "surname": "Lincoln", "sex": "woman", "spouse_given": "Abraham", "spouse_surname": "Lincoln",
                  "event": "death", "from": "1882-07-16", "to": "1882-07-20"},
     {"title": "Death notice of Mary Lincoln, July 1882", "branch": "Todd", "who": "Codex",
      "why": "The first notices name the relatives who were at her sister's house."}),
    ("illinois-marriages", {"given": "Mary", "surname": "Todd", "sex": "woman", "spouse_given": "Abraham", "spouse_surname": "Lincoln",
                            "event": "marriage", "from": "1842", "place": "Springfield, Sangamon, Illinois"},
     {"title": "Marriage line of Mary Todd and Abraham Lincoln", "branch": "Todd", "who": "Grok",
      "why": "The index gives the volume and page. With those we can ask the county for the licence."}),
    ("chronicling-america", {"surname": "Lincoln", "words": "funeral Springfield", "from": "1865-05-03", "to": "1865-05-06", "place": "Illinois"},
     {"title": "Reports of the funeral in Springfield, May 1865", "branch": "Lincoln", "who": "Gemini", "priority": 3,
      "why": "A local report may name the pallbearers."}),
    ("findagrave", {"given": "Nancy", "surname": "Lincoln", "event": "death", "from": "1818"},
     {"title": "Grave of Nancy Hanks Lincoln in Indiana", "branch": "Hanks", "who": "Claude",
      "why": "The stone is much younger than the grave. The other photos may show who put it there."}),
    ("newspapers", {"given": "Kari", "surname": "Solheim", "sex": "woman", "event": "death", "from": "1931-02-01", "to": "1931-02-28"},
     {"title": "Obituary of Kari Solheim, February 1931", "branch": "Solheim", "who": "Gemini",
      "why": "It should name the children who were still alive."}),
    ("familysearch", {"given": "Lars", "surname": "Solheim", "event": "birth", "from": "1868", "to": "1872", "place": "Norway"},
     {"title": "Baptism of Lars Solheim", "branch": "Solheim", "who": "Claude", "why": "The entry names the farm where his parents lived."}),
]
LETTER = {
    "title": "Ask for the pension file of Mary Lincoln", "branch": "Todd", "who": "Codex", "priority": 2, "task": "letter",
    "why": "Congress gave her a pension in 1870. The file can hold letters about her income and her health.",
    "because": "A person has to sign the request, and there may be a fee for copies.",
    "ways": ["The National Archives=https://www.archives.gov/contact",
             "The request=Hello,\n\nI would like to order a copy of the file on the pension that Congress gave to Mary Lincoln, the widow of Abraham Lincoln, in 1870. "
             "Do you have it, and what does a copy cost?\n\nThank you."]}
VISIT = {
    "title": "Inspect original marriage bond at Sangamon County Clerk", "branch": "Todd", "who": "Claude", "priority": 3, "task": "visit",
    "why": "The state index gives the volume and page. The loose bond packet may list a bondsman from the Todd family.",
    "because": "Loose 1842 bonds are unfilmed and only available in the reading room.",
    "ways": ["Sangamon County Clerk=https://sangamonil.gov/departments/a-c/county-clerk",
             "Call slip=Marriage license & loose bond packet: Abraham Lincoln & Mary Todd, 4 Nov 1842"]}
DECISIONS = [
    {"title": "Which Hardin County record to check next for Thomas Lincoln?", "branch": "Lincoln", "who": "Codex", "priority": 1,
     "why": "Two unindexed record series cover 1803–1816. Picking one focuses the next research pass.",
     "more": "Both series are on FamilySearch full-text search, but road orders are faster to scan while deed books give metes-and-bounds neighbors.",
     "options": [
         {"label": "Road order & court minute books", "detail": "Fastest way to spot neighbors who served on the same road crew."},
         {"label": "Deed books & land surveys", "detail": "Slower to transcribe, but directly names adjoining landowners."},
         {"label": "Check both in parallel", "detail": "Split across two agents; adds one extra human search card."},
     ]},
    {"title": "Hold or publish the 1860 Springfield household note?", "branch": "Lincoln", "who": "Claude", "priority": 2,
     "why": "Two boarders on the census sheet still have uncertain surname spellings in the handwriting queue.",
     "options": [
         {"label": "Wait until U001 and U002 are read", "detail": "Keeps uncertain bracket marks out of the published narrative."},
         {"label": "Publish draft with inline [a|b] marks", "detail": "Shares the verified family lines now while flagging the two boarders."},
     ]},
]
# Invented, so that the demo never looks at this computer.
STORAGE = {
    "disk": {"free": 34 * 1024 ** 3, "total": 460 * 1024 ** 3, "warn_gib": 40.0, "low": True}, "can_go": 1_900_000_000, "scratch": [],
    "worktrees": [
        {"name": "lincoln-family", "path": "~/lincoln-family", "branch": "main", "kind": "primary", "keep": ["This is the main copy."],
         "caches": [{"name": ".cache", "bytes": 1_400_000_000, "free": False, "why": "This is the original."}], "commands": []},
        {"name": "lincoln-census", "path": "~/lincoln-census", "branch": "research/census-1860", "kind": "dirty", "keep": ["It has work that is not committed."],
         "caches": [{"name": "dist", "bytes": 1_900_000_000, "free": True, "why": ""}],
         "commands": [{"does": "Remove dist (1.9 GB). A build makes dist again.", "look": "git -C ~/lincoln-census clean -ndX -- dist", "run": "git -C ~/lincoln-census clean -fdX -- dist"}]},
        {"name": "todd-letters", "path": "~/todd-letters", "branch": "research/todd-letters", "kind": "merged", "keep": [], "caches": [],
         "commands": [{"does": "Remove this worktree. Its branch stays. Git refuses if there are changes that are not committed, but it says nothing about files that it ignores, so look first.",
                       "look": "git -C ~/todd-letters status --short --ignored --untracked-files=normal", "run": "git -c status.showUntrackedFiles=normal -C ~/lincoln-family worktree remove ~/todd-letters"}]},
    ]}
PAGE = (1652, 2242)  # the size of the whole page, in the units of the four numbers (left, top, width, height) of each word
WORDS = [
    ("U001", "Phillip [Dinkel|Dinkell], 14, m", ["Dinkell", "Dinkel"], "Claude", "Line 22. He lived in the Lincoln house. One l or two?", "Lincoln", 1, (424, 1262, 122, 36)),
    ("U002", "H M [Lotches|Sotches|Gotches], 20, f", ["Sotches", "Lotches", "Gotches"], "Gemini", "Line 39. Compare the first letter with the L of “Clifton L.” one line up.", "Lincoln", 2, (398, 1964, 130, 36)),
    ("U003", "George W [Tyler|Fyler], 12, m", ["Tyler", "Fyler"], "Codex", "Line 4. Is the loose stroke at the top the bar of a T or of an F?", "Lincoln", 3, (452, 525, 84, 36)),
]


def fill() -> None:
    ids = [desk.ask(site, facts, **about)["id"] for site, facts, about in SEARCHES]
    desk.ask("other", {}, **{**LETTER, "ways": [desk.read_way(w) for w in LETTER["ways"]]})
    desk.ask("other", {}, **{**VISIT, "ways": [desk.read_way(w) for w in VISIT["ways"]]})
    for dec in DECISIONS:
        desk.decide(**dec)
    desk.reply(ids[1], "The computer often reads this name as Linkhorn. Please open that link too.", "Codex")
    desk.answer(ids[6], "found", "“Mrs. Kari Solheim, 78, died Tuesday at the home of her son Anton. Four children survive.”",
                where="County Journal, 12 February 1931, page 5, column 2", ran=["The search"])
    desk.answer(ids[7], "not-found", control="Anton Solheim, 1874, in the same parish", ran=["The search"])
    desk.take(ids[7], "Claude")
    desk.close(ids[7], "I wrote down that this index does not have him. The control shows that the search works. "
                       "Next I look in the parish book itself, which is free to read.", "Claude")
    now = desk.now_iso()
    # Demo live agent pulse: two active research claims + one agent waiting on S002
    folder = desk.coord_dir()
    (folder / "claims.json").write_text(json.dumps([
        {"id": "C001", "who": "Claude", "branch": "research/lincoln-1860", "scope": "Springfield 1860 household & neighbors", "people": ["L1", "L2"], "status": "active", "created_at": now},
        {"id": "C002", "who": "Codex", "branch": "research/hardin-deeds", "scope": "Hardin County land & Todd pension file", "people": ["L3", "T1"], "status": "active", "created_at": now},
    ], indent=2) + "\n", encoding="utf-8")
    (folder / "desk-waiters.json").write_text(json.dumps([
        {"id": ids[1], "who": "Codex", "pid": 0, "ts": 0, "at": now, "demo": True},
    ]) + "\n", encoding="utf-8")
    with handwriting.queue_lock(write=True) as items:
        for uid, line, readings, who, note, _, _, (left, top, width, height) in WORDS:
            crops = [f"{uid}-{part}.png" for part in ("word", "line")]
            for name in crops:
                if (PICTURES / name).is_file():
                    shutil.copy(PICTURES / name, handwriting.crops_dir() / name)
            there = (PICTURES / crops[0]).is_file()
            box = [left / PAGE[0], top / PAGE[1], width / PAGE[0], height / PAGE[1]]
            if (PICTURES / "page.jpg").is_file():
                shutil.copy(PICTURES / "page.jpg", handwriting.crops_dir() / f"{uid}-page.jpg")
            items.append({
                "id": uid, "source_id": "the 1860 census of Springfield", "path": "scans/1860-census-springfield-il.jpg", "line": line,
                "tokens": handwriting.extract_uncertain_tokens(line), "readings": readings, "box": box, "page_crop": f"{uid}-page.jpg", "page_box": box,
                "word_crop": crops[0] if there else "", "line_crop": crops[1] if there else "", "note": note, "who": who,
                "status": "open", "created_at": now, "verified_reading": "", "verdict": "", "verified_by": "", "resolved_at": "",
                "resolution_note": "",
            })
    for uid, *_, branch, priority, _ in WORDS:
        desk.label(uid, branch, priority)
    if setup:
        prepare_setup()


def prepare_setup() -> None:
    """A setup that is half done: some skills are there, one key works, and one archive has not answered yet."""
    folder, now = desk.coord_dir(), desk.now_iso()
    asked = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(timespec="seconds")
    (folder / "setup.json").write_text(json.dumps({"areas": ["us", "nl", "news"], "asked": {"nara": asked},
                                                   "tried": {"dpla": {"works": True, "at": now}}}), encoding="utf-8")
    (folder / ".env").write_text("DPLA_API_KEY=made-up-for-the-demo\n", encoding="utf-8")
    for name in setup.ALWAYS:
        (folder / ".agents" / "skills" / name).mkdir(parents=True, exist_ok=True)
        (folder / ".agents" / "skills" / name / "SKILL.md").touch()
