#!/usr/bin/env python3
"""Install bundled skills and sync upstream open-source genealogy skills (stdlib only).

Installs skills into `.agents/skills/<name>/` and creates matching relative
symlinks in `.claude/skills/<name>` so Claude Code, Codex, Gemini/Antigravity, Grok Build,
and other agents share one unified skill registry.

Supported upstream repositories (preserving original LICENSE & NOTICE files):
  - ItIsCuthNotCup/genealogy-agent-skills  (Apache-2.0)
  - nachoiacovino/skills (paper-trail)     (MIT)
  - sliday/genealogy-research              (MIT)
  - mattprusak/autoresearch-genealogy      (MIT)
  - ilya-yarats/genealogy-skills           (MIT)
  - Mathias5/ashkenazi-genealogy           (MIT)
  - ParaProServices/open-genealogy-kit     (MIT): a program for tree files. It goes to `.agents/programs/`,
    and tools/tree_file.py runs it.

A skill is code and instructions that an agent will follow, so `sync` is strict:
  - Each repository is pinned to the commit in UPSTREAM_SOURCES. `--latest` opts out.
  - Every downloaded file must match its Git hash in that commit.
  - A path that leaves the skill folder, or a link, is refused.
  - Only text and pictures go in. A package (.zip, .skill) is left out, and a program file is refused.
  - skill_check.py looks at every line for things that the kit does not permit. A person has read each hit of
    the pinned commit (skill_reviewed.json). A new hit stops the installation of that skill.
  - The rules of the kit go to the top of each SKILL.md, in a block that says who added it. So the agent that
    reads the skill also reads what it may not do. The rest of the file stays as its author wrote it.
  - Each skill is built in a new folder and swapped in whole. One refused file leaves
    the old skill as it was. An old copy with files that the commit does not have is
    moved to `.agents/skills-set-aside/`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import skill_check  # noqa: E402
from skill_check import can_be_read  # noqa: E402
BUNDLED_SKILLS_DIR = ROOT / "skills"

# `commit` is the version that this kit installs. Before you change one, read what changed:
# https://github.com/<repo>/compare/<old commit>...<new commit>
UPSTREAM_SOURCES: dict[str, dict[str, Any]] = {
    "cuth": {
        "repo": "ItIsCuthNotCup/genealogy-agent-skills",
        "branch": "main",
        "commit": "b63893f2de804c2aa6ebcd5fca4be8196b685dc2",
        "license": "Apache-2.0",
        "layout": "multi-dir",
        "description": "25+ evidence-first regional and forensic genealogy skills (US, UK, Ireland, Benelux, DACH, Commonwealth, DNA, GPS, newspapers, manifests, etc.)",
    },
    "paper-trail": {
        "repo": "nachoiacovino/skills",
        "branch": "main",
        "commit": "9a9be07684e10a620a16ce75a9b9b12787850ffe",
        "license": "MIT",
        "layout": "subpath",
        "subpath": "skills/paper-trail",
        "skill_name": "paper-trail",
        "description": "Interview-first research discipline, shared logs, positive-control negative searches, turn-taking, and blind handwriting review (Nacho Iacovino)",
    },
    "genealogy-research": {
        "repo": "sliday/genealogy-research",
        "branch": "main",
        "commit": "3181946c5b2dc1a40515f9af7f0c3c6795e63d23",
        "license": "MIT",
        "layout": "root",
        "skill_name": "genealogy-research",
        "description": "GPS rigor, paleography anti-hallucination, column-strip montages, evidence cropping, GEDCOM checking, and family tree pictures (Stas Kulesh)",
    },
    "autoresearch-genealogy": {
        "repo": "mattprusak/autoresearch-genealogy",
        "branch": "main",
        "commit": "ce3c31ac7698f0599c934dc757e8c7d42f0b6376",
        "license": "MIT",
        "layout": "root",
        "skill_name": "archive-checklists",
        "description": "Regional archive checklists, verification checklists, archive manners, and confidence tiers (Matt Prusak)",
    },
    "interview-and-evidence": {
        "repo": "ilya-yarats/genealogy-skills",
        "branch": "main",
        "commit": "fec9c290e8b4cb8dd4662e3a08438e7d73584896",
        "license": "MIT",
        "layout": "listed",
        "skills": {n: f"skills/{n}" for n in ("family-interview-to-tree", "genealogy-evidence-review")},
        "description": "From a family interview to proposals for a tree, and a review of the evidence for one question (Illia Yarats)",
    },
    "ashkenazi-method": {
        "repo": "Mathias5/ashkenazi-genealogy",
        "branch": "main",
        "commit": "c0d033217343f58cad63dd46d57894aecaf0b626",
        "license": "MIT",
        "layout": "listed",
        "skills": {"ashkenazi-genealogy": "ashkenazi-genealogy"},
        "leave_out": ("ashkenazi-genealogy/tests/",),  # only for its author, and one of its pictures is no picture
        "description": "Ashkenazi families: names across borders, records before 1835, and Hebrew dates (the archive-first-genealogy contributors)",
    },
}

# A program, not a skill. No agent runs it directly: tools/tree_file.py does, without network and without living people.
UPSTREAM_SOURCES["open-genealogy"] = {
    "repo": "ParaProServices/open-genealogy-kit",
    "branch": "main",
    "commit": "b57b7b12689add749863f3268ee9ca36ac6e8860",
    "license": "MIT",
    "layout": "subpath",
    "subpath": "packages/open-genealogy-kit/src",
    "skill_name": "open-genealogy",
    "home": "programs",
    "python": (3, 11),
    "description": "Reads, checks and compares family tree files, GEDCOM 5.5.1 and 7.0 (ParaProServices)",
}

# Parts of an outside skill that an agent must not run. The files stay as their author wrote them.
SKILL_NOTES: dict[str, str] = {
    name: (
        f"Do not run its `{command}` command. The terms of Matricula prohibit retrieval by scripts and AI agents "
        "(https://data.matricula-online.eu/en/nutzungsbedingungen/). Give a person this link instead: "
        "https://data.matricula-online.eu/en/"
    )
    for name, command in {
        "german-austrian-swiss-dach-genealogy": "matricula",
        "polish-ukrainian-czech-central-european-genealogy": "matricula",
        "hungarian-romanian-moldovan-and-carpathian-genealogy": "matricula-danube",
    }.items()
}
# These guides let an agent work on FamilySearch through an MCP server or the person's signed-in browser.
SKILL_NOTES.update({
    name: (
        f"Its {where} lets an agent use FamilySearch through {way}. Do not do that: FamilySearch is for a person only. "
        "Put the search on the human desk (python3 tools/desk.py ask --site familysearch)."
    )
    for name, where, way in (
        ("genealogy-research", "`references/familysearch-and-mcp.md`", "a connected MCP server"),
        ("paper-trail", "`references/familysearch.md`", "the person's signed-in browser"),
        ("archive-checklists", "`prompts/01-tree-expansion.md`", "a logged-in browser session"),
        ("interactive-family-tree-builder", "SKILL.md", "the person's signed-in browser"),
        ("genealogy-gps-research", "SKILL.md", "the person's signed-in browser"),
        ("land-probate-and-fan-club-archaeology", "SKILL.md", "a signed-in browser"),
        ("colonial-american-and-us-state-records", "SKILL.md", "a signed-in browser"),
    )
})

SKILL_NOTES["genealogy-research"] += (
    " Never run its scripts on the person's own tree file: they show more living people than the kit does. For a family tree as a picture, "
    "first make a copy without living people (python3 tools/tree_file.py copy), and give that copy to `family_tree.py` or `ancestor_fan.py`, "
    "never with `--show-living`. `references/online-tree-updates.md` is for a tree on a website such as Ancestry: make the list of changes, "
    "and let the person make each change there."
)
SKILL_NOTES["archive-checklists"] += (
    " Leave the database of the U.S. National Archives (aad.archives.gov) to a person too, whatever `prompts/14-military-records-sweep.md`"
    " and `archives/usa-military.md` say. When you export a tree, never use `--living include`."
)
SKILL_NOTES.update({
    "ulster-scots-genealogy": "Do not run its `proni-wills` command. It tells the archive of Northern Ireland that it is a normal browser. "
                              "Give a person the link instead: https://apps.proni.gov.uk/WillsCalendar_IE/WillsSearch.aspx",
    "ashkenazi-genealogy": "Its `references/pitfalls.md` says that you can try a refused page again from a different session. Do not do that. "
                           "Its list of sources names archives that are for people only: make the link, and let the person open it.",
    "family-interview-to-tree": "Its result names living relatives. Keep it out of Git and out of every search.",
})

# What an agent must know before it reads any outside skill. It goes to the top of the skill's SKILL.md.
KIT_RULES = (
    "**From the Ethical Genealogy Agent Kit. This comes before everything below.** Some archives are for people only, such as FamilySearch, "
    "Matricula, Ancestry, MyHeritage and Find a Grave. Never open them by script, MCP or browser, also not in the person's signed-in browser, "
    "even if this skill says so. `python3 tools/coord.py who HOST` tells who may search an archive. If a site refuses you, stop: no second try "
    "from another tool, session or address, and never a try at a CAPTCHA. Put the search on the human desk (`python3 tools/desk.py ask`)."
)
RULES_START = "<!-- Added by the Ethical Genealogy Agent Kit. The rest of this file is as its author wrote it. -->"
RULES_END = "<!-- End of the text that the kit added. -->"
RULES_BLOCK = re.compile(re.escape(RULES_START.encode()) + rb".*?" + re.escape(RULES_END.encode()) + rb"\n\n", re.S)

# A package of files in one file. Nobody can read it in a review, so the kit leaves it out.
PACKED = (".skill", ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".egg", ".jar", ".dmg", ".pkg", ".mcpb", ".dxt")

# An outside project that is a folder of guides and has no SKILL.md. An agent loads only a folder with that file,
# so the kit writes one. If the project gets its own SKILL.md, that one is used.
FRONT_PAGES: dict[str, str] = {
    "archive-checklists": """---
name: archive-checklists
description: Checklists for family history research by country (which records exist, where they are, free or paid, for a program or only for a person), and how to check an AI finding, judge a source and share a tree safely. Use before you plan searches in a new country, add an ancestor, or trust an AI finding.
---

# Archive checklists

The guides in this folder are from [autoresearch-genealogy](https://github.com/mattprusak/autoresearch-genealogy) by Matt Prusak (MIT, see `LICENSE`). The Ethical Genealogy Agent Kit wrote only this page. Read only what fits your question:

- **A country or a kind of record:** `archives/README.md` has the list. Then read one file, such as `archives/netherlands.md` or `archives/usa-immigration.md`.
- **Before you add an ancestor:** `checklists/before-you-add-an-ancestor.md`, and `checklists/verify-an-ai-finding.md`.
- **How good is this source?** `reference/source-hierarchy.md` and `reference/confidence-tiers.md`.
- **Manners and mistakes:** `reference/archive-manners.md` and `reference/common-pitfalls.md`.
- **A relative, or a tree to share:** `checklists/interview-a-relative.md` and `checklists/share-safely.md`.

The rules of this folder's own AGENTS.md come first. Where a guide or a file in `prompts/` sends you to FamilySearch, Matricula, FreeBMD, ScotlandsPeople, Archion, Filae, Geneanet, Antenati, Find a Grave, Ancestry, MyHeritage or another archive that is for people only, do not search there. Put the search on the human desk (`python3 tools/desk.py ask`).
""",
}

STARTER_CUTH_SKILLS = [
    "evidence-citation-and-gps-proof-writer",
    "open-archives-and-books",
    "us-vital-census-bridge",
    "historic-newspaper-ocr-and-obituary-mining",
    "land-probate-and-fan-club-archaeology",
    "paleography-calendar-and-historical-currency",
    "surname-reverse-engineering",
]


def rules_for(name: str) -> str:
    note = f" In this skill: {SKILL_NOTES[name]}" if name in SKILL_NOTES else ""
    return f"{RULES_START}\n> {KIT_RULES}{note}\n{RULES_END}\n\n"


def rules_mark(name: str) -> str:
    """Changes when the rules of the kit for this skill change, so that an old copy gets the new ones."""
    return hashlib.sha256(rules_for(name).encode()).hexdigest()[:12]


def with_rules(page: bytes, rules: str) -> bytes:
    """The rules after the first lines between `---`, which an agent's program needs at the very top."""
    head = re.match(rb"---\r?\n.*?\n---[ \t]*\r?\n", page, re.S)
    at = head.end() if head else 0
    return page[:at] + rules.encode("utf-8") + page[at:]


def without_rules(page: bytes) -> bytes:
    return RULES_BLOCK.sub(b"", page, count=1)


class Refused(Exception):
    """An outside skill failed a safety check."""


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("utf-8")
    return hashlib.sha1(header + data).hexdigest()


def gh_api_json(endpoint: str) -> Any:
    try:
        out = subprocess.check_output(
            ["gh", "api", endpoint],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
        return json.loads(out)
    except Exception:
        url = f"https://api.github.com/{endpoint.lstrip('/')}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ethical-genealogy-agent-kit/1.0",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))


def fetch_raw_file(repo: str, ref: str, rel_path: str) -> bytes:
    url = f"https://raw.githubusercontent.com/{repo}/{ref}/{rel_path}"
    req = urllib.request.Request(url, headers={"User-Agent": "ethical-genealogy-agent-kit/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def ensure_claude_symlink(target_root: Path, skill_name: str) -> None:
    claude_dir = target_root / ".claude" / "skills"
    claude_dir.mkdir(parents=True, exist_ok=True)
    sym = claude_dir / skill_name
    rel_target = Path("..") / ".." / ".agents" / "skills" / skill_name
    if sym.is_symlink():
        if os.readlink(sym) == str(rel_target):
            return
        sym.unlink()
    elif sym.exists():
        return
    os.symlink(str(rel_target), str(sym))


def install_local_skills(target_root: Path, dry_run: bool = False) -> list[str]:
    installed: list[str] = []
    agents_dir = target_root / ".agents" / "skills"
    for src_dir in sorted(BUNDLED_SKILLS_DIR.iterdir()):
        if not src_dir.is_dir() or not (src_dir / "SKILL.md").is_file():
            continue
        name = src_dir.name
        dest_dir = agents_dir / name
        if not dry_run:
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.copytree(
                src_dir,
                dest_dir,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
            )
            ensure_claude_symlink(target_root, name)
        installed.append(name)
    return installed


def latest_commit(repo: str, branch: str) -> str:
    return gh_api_json(f"repos/{repo}/branches/{branch}")["commit"]["sha"]


def list_upstream_tree(repo: str, commit: str) -> dict[str, Any]:
    tree_resp = gh_api_json(f"repos/{repo}/git/trees/{commit}?recursive=1")
    if tree_resp.get("truncated"):
        raise Refused(f"GitHub sent an incomplete file list for {repo}@{commit[:8]}")
    blobs: dict[str, str] = {}
    links: list[str] = []
    for item in tree_resp.get("tree", []):
        if item.get("type") == "blob" and item.get("mode") in ("100644", "100755"):
            blobs[item["path"]] = item["sha"]
        elif item.get("type") != "tree":  # symbolic link or submodule
            links.append(item["path"])
    return {"blobs": blobs, "links": links}


def check_skill_name(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise Refused(f"Unsafe skill name {name!r}")
    return name


def check_path(rel: str) -> str:
    """Refuse a path that could land outside the skill folder."""
    parts = rel.split("/")
    if "\\" in rel or ":" in rel or any(p in ("", ".", "..") or p.lower() == ".git" for p in parts):
        raise Refused(f"Unsafe path {rel!r}")
    return rel


def is_packed(path: str) -> bool:
    return path.lower().endswith(PACKED)


def installed_files(skill_dir: Path) -> dict[str, bytes | None]:
    """Files in an installed skill (None for a link). Python caches and .DS_Store do not count."""
    found: dict[str, bytes | None] = {}
    for folder, dirs, names in os.walk(skill_dir):
        here = Path(folder)
        links = [d for d in dirs if (here / d).is_symlink()]
        dirs[:] = [d for d in dirs if d != "__pycache__" and d not in links]
        for name in [*names, *links]:
            path = here / name
            if name != ".DS_Store":
                found[path.relative_to(skill_dir).as_posix()] = None if path.is_symlink() else path.read_bytes()
    return found


def sync_files_into_skill(
    *,
    target_root: Path,
    repo: str,
    ref: str,
    blobs: dict[str, str],
    src_prefix: str,
    skill_name: str,
    dry_run: bool = False,
    fetcher=fetch_raw_file,
    links: Iterable[str] = (),
    front_page: str = "",
    leave_out: tuple[str, ...] = (),
    rules: str = "",
    accept: bool | None = None,
    home: str = "skills",
) -> tuple[bool, list[str]]:
    """`rules` goes to the top of SKILL.md. `accept`: None checks nothing, False stops at a line that nobody has read yet,
    and True says that the person has read those lines now. `home`: skills, or programs."""
    agents_dir = target_root / ".agents"
    skill_dir = agents_dir / home / check_skill_name(skill_name)
    if skill_dir.is_symlink():
        raise Refused(f"{skill_name} is installed as a link. Remove the link first")
    prefix = (src_prefix.rstrip("/") + "/") if src_prefix else ""

    def installs(path: str) -> bool:  # skip nested git/ci metadata for root-layout repos, and packages
        return path.startswith(prefix) and not path[len(prefix):].startswith(".git") and not is_packed(path) and not path.startswith(leave_out or "\0")

    for link in filter(installs, links):
        raise Refused(f"{link!r} is a link, not a file")
    wanted = {check_path(p[len(prefix):]): (p, sha) for p, sha in blobs.items() if installs(p)}
    if not wanted:
        raise Refused(f"No files found at prefix {src_prefix!r} in {repo}@{ref[:8]}")
    # Preserve upstream LICENSE & NOTICE inside every synced skill directory
    for legal in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        if legal in blobs:
            wanted.setdefault(legal, (legal, blobs[legal]))
    ours = {"SKILL.md": front_page.encode("utf-8")} if front_page and "SKILL.md" not in wanted else {}
    wanted.update({rel: (rel, git_blob_sha(data)) for rel, data in ours.items()})

    present = installed_files(skill_dir)
    page = present.get("SKILL.md")
    if page:
        present["SKILL.md"] = without_rules(page)
    extra = sorted(set(present) - set(wanted))
    content = {
        rel: data for rel, data in present.items()
        if rel in wanted and data is not None and git_blob_sha(data) == wanted[rel][1]
    }
    stale = sorted(set(wanted) - set(content))
    changed = stale + [f"{rel} (not in this commit)" for rel in extra]
    if "SKILL.md" in content and with_rules(content["SKILL.md"], rules) != page:
        changed.append("SKILL.md (the rules of the kit)")
    if dry_run:
        return bool(changed), changed
    if changed:
        with ThreadPoolExecutor(4) as pool:
            downloads = pool.map(lambda rel: ours[rel] if rel in ours else fetcher(repo, ref, wanted[rel][0]), stale)
            for rel, data in zip(stale, downloads):
                source, sha = wanted[rel]
                if git_blob_sha(data) != sha:
                    raise Refused(f"{source} does not match its Git hash in {repo}@{ref[:8]}")
                if not can_be_read(rel, data):
                    raise Refused(f"{source} is neither text nor a picture, so nobody can read it in a review")
                if rel.endswith(".py"):
                    try:
                        compile(data, rel, "exec", dont_inherit=True)
                    except (SyntaxError, ValueError) as err:
                        raise Refused(f"{source} is not valid Python: {err}") from err
                content[rel] = data
        new = skill_check.unread(skill_name, skill_check.check({k: v for k, v in content.items() if k not in ours})) if accept is False else []
        if new:
            raise Refused(f"nobody has read {len(new)} line(s) of it yet that the check found. Read them:\n{skill_check.show(new)}\n"
                          "If they are fine for you, run the same command with --i-read-them")
        if "SKILL.md" in content:
            content["SKILL.md"] = with_rules(content["SKILL.md"], rules)
        swap_in(agents_dir, skill_dir, content, extra)
    if home == "skills":
        ensure_claude_symlink(target_root, skill_name)
    return bool(changed), changed


def swap_in(agents_dir: Path, skill_dir: Path, content: dict[str, bytes], extra: list[str]) -> None:
    """Build the whole skill in a new folder, then put it in place of the old one.

    The old copy is kept in `skills-set-aside` if it holds files that the new one does not have.
    """
    skill_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".skill-", dir=agents_dir) as tmp:
        new, old = Path(tmp) / "new", Path(tmp) / "old"
        for rel, data in content.items():
            dest = new / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        old = Path(tmp) / "old"
        if extra:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            old = agents_dir / "skills-set-aside" / f"{skill_dir.name}-{stamp}"
            old.parent.mkdir(exist_ok=True)
        try:
            if skill_dir.exists():
                os.rename(skill_dir, old)
            os.rename(new, skill_dir)
        except BaseException:  # Ctrl-C too: the old skill must not be lost with the temporary folder
            if old.exists() and not skill_dir.exists():
                os.rename(old, skill_dir)
            raise


def cmd_list_sources(_: argparse.Namespace) -> int:
    print("Bundled MIT skills (install via `install-local`):")
    for p in sorted(BUNDLED_SKILLS_DIR.iterdir()):
        if p.is_dir() and (p / "SKILL.md").is_file():
            print(f"  - {p.name}")
    print("\nSupported upstream open-source repositories (install via `sync`):")
    for key, info in UPSTREAM_SOURCES.items():
        print(f"  - {key:22s} | {info['repo']}@{info['commit'][:8]} ({info['license']}) — {info['description']}")
    print(f"\nStarter preset (`--preset starter`) installs: paper-trail, genealogy-research, + {len(STARTER_CUTH_SKILLS)} core cuth skills.")
    return 0


def cmd_install_local(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    names = install_local_skills(target, dry_run=args.dry_run)
    verb = "Would install" if args.dry_run else "Installed"
    print(f"{verb} {len(names)} bundled skill(s) into {target / '.agents' / 'skills'} (symlinked to .claude/skills):")
    for n in names:
        print(f"  - {n}")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    manifest_path = target / ".agents" / "skills" / ".upstream-manifest.json"
    manifest: dict[str, Any] = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError:
            print(f"Cannot read {manifest_path}. Repair or delete it, then run sync again.", file=sys.stderr)
            return 1
    manifest.pop("sources", None)  # older layout: one record for a whole repository
    skills_record: dict[str, Any] = manifest.setdefault("skills", {})

    plan: list[tuple[str, list[str] | None]] = []
    if args.preset == "starter":
        plan = [
            ("paper-trail", None),
            ("genealogy-research", None),
            ("cuth", STARTER_CUTH_SKILLS),
        ]
    elif args.preset == "all":
        plan = [(key, None) for key in UPSTREAM_SOURCES]
    elif args.source:
        plan = [(args.source, args.skill or None)]
    else:
        print("Specify --preset starter|all or --source <key> [--skill <name>].", file=sys.stderr)
        return 2

    refused = 0
    for src_key, skill_filter in plan:
        info = UPSTREAM_SOURCES[src_key]
        if sys.version_info < info.get("python", (3, 10)):
            print(f"  LEFT OUT: {src_key} needs Python {'.'.join(map(str, info['python']))} or newer.")
            continue
        sha = latest_commit(info["repo"], info["branch"]) if args.latest else info["commit"]
        if sha != info["commit"]:
            print(
                f"  NOTE: {info['repo']} moved past the pinned commit. Read what changed before an agent uses it:\n"
                f"        https://github.com/{info['repo']}/compare/{info['commit'][:12]}...{sha[:12]}"
            )
        tree = list_upstream_tree(info["repo"], sha)
        blobs = tree["blobs"]

        if info["layout"] == "multi-dir":
            available = sorted(
                p.split("/", 1)[0]
                for p in blobs
                if p.endswith("/SKILL.md") and p.count("/") == 1
            )
            chosen = [(name, name) for name in skill_filter or available]
        elif info["layout"] == "listed":
            unknown = sorted(set(skill_filter or []) - set(info["skills"]))
            if unknown:
                raise Refused(f"{src_key} has no skill {unknown[0]!r}. It has: {', '.join(info['skills'])}")
            chosen = [(info["skills"][name], name) for name in skill_filter or info["skills"]]
        else:
            chosen = [(info.get("subpath", ""), info["skill_name"])]

        for prefix, name in chosen:
            try:
                changed, files = sync_files_into_skill(
                    target_root=target,
                    repo=info["repo"],
                    ref=sha,
                    blobs=blobs,
                    links=tree["links"],
                    front_page=FRONT_PAGES.get(name, ""),
                    src_prefix=prefix,
                    skill_name=name,
                    dry_run=args.dry_run,
                    leave_out=info.get("leave_out", ()),
                    rules=rules_for(name) if info.get("home", "skills") == "skills" else "",
                    home=info.get("home", "skills"),
                    accept=args.i_read_them,
                )
            except Refused as err:
                print(f"REFUSED {src_key}/{name}: {err}. This skill was not changed.", file=sys.stderr)
                refused += 1
                continue
            verb = "UPDATE" if changed else "OK    "
            print(f"  [{verb}] {src_key}/{name} ({len(files)} file(s))")
            for path in sorted(p for p in blobs if is_packed(p) and p.startswith(prefix + "/" if prefix else "")):
                print(f"           LEFT OUT: {path}. It is a package, and nobody can read it in a review.")
            if name in SKILL_NOTES:
                print(f"           NOTE: {SKILL_NOTES[name]}")
            if args.dry_run:
                continue
            skills_record[name] = {
                "repo": info["repo"],
                "license": info["license"],
                "commit": sha,
                "pinned": sha == info["commit"],
                "rules": rules_mark(name),
                "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            manifest_path.parent.mkdir(parents=True, exist_ok=True)  # a program alone makes no folder for skills
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if refused:
        print(f"{refused} skill(s) refused.", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-sources", help="Show bundled and supported upstream skill repositories")

    il = sub.add_parser("install-local", help="Install bundled MIT skills into .agents/skills and .claude/skills")
    il.add_argument("--target", default=".", help="Target repository root (default: current directory)")
    il.add_argument("--dry-run", action="store_true")

    sy = sub.add_parser("sync", help="Fetch or update upstream open-source genealogy skills with license attribution")
    sy.add_argument("--preset", choices=["starter", "all"], help="Install starter bundle or all upstream skills")
    sy.add_argument("--source", choices=sorted(UPSTREAM_SOURCES.keys()), help="Sync one specific upstream repository")
    sy.add_argument("--skill", action="append", help="Specific skill name(s) for multi-dir repos (repeatable)")
    sy.add_argument("--target", default=".", help="Target repository root (default: current directory)")
    sy.add_argument("--latest", action="store_true", help="Use the newest upstream commit instead of the pinned one")
    sy.add_argument("--i-read-them", action="store_true", help="You read the lines that the check found, and they are fine")
    sy.add_argument("--dry-run", action="store_true")

    args = p.parse_args(argv)
    if args.cmd == "list-sources":
        return cmd_list_sources(args)
    if args.cmd == "install-local":
        return cmd_install_local(args)
    if args.cmd == "sync":
        try:
            return cmd_sync(args)
        except Refused as err:
            print(f"REFUSED: {err}.", file=sys.stderr)
            return 1
        except (urllib.error.URLError, TimeoutError) as err:
            print(f"Cannot reach GitHub: {err}. Run sync again later.", file=sys.stderr)
            return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
