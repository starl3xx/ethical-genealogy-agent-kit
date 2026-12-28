#!/usr/bin/env python3
"""What takes space, and what may go (stdlib Python 3.10+). This tool only looks. It never deletes anything.

Agents work in copies of a project (Git worktrees), and each copy can hold gigabytes of build files. Research also
leaves large downloads behind: census films, page strips, archives. This tool lists them, says what to keep and why,
and prints commands that a person can read, copy and run.

  python3 tools/coord.py disk                         free space, worktrees, and their dist/ and .cache/ folders
  python3 tools/coord.py disk --scratch /tmp/my-work  also a folder of downloads: pictures apart from transcripts
  python3 tools/coord.py disk --json                  the same for a program

It keeps: work that is not committed or not merged, a worktree or folder that changed in the last 24 hours, files that
Git does not have, a .cache/ with something that the main copy does not have, transcripts (.txt, .md, .json, .csv, .py,
also as .gz), personal folders, and folders that an app or a package tool manages.
The output has the folder names of this computer. Do not paste it into a public place.
"""
from __future__ import annotations

import argparse
import filecmp
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

WARN_GIB = 40.0
ACTIVE_HOURS = 24.0
CACHES = ("dist", ".cache")
RAW = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".jp2", ".webp", ".pdf", ".zip", ".tar", ".gz"}
TEXT = {".txt", ".json", ".jsonl", ".csv", ".md", ".py"}
HARMLESS = {"__pycache__", ".DS_Store", "node_modules", ".venv", "venv", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
# An app made the worktree, and it removes it itself. These are neighbors in the path.
MANAGED = [(".t3", "worktrees"), (".codex", "worktrees"), (".claude", "worktrees"), (".cursor", "worktrees"),
           (".gemini", "worktrees"), (".grok", "worktrees"), ("conductor", "workspaces")]
RUNTIMES = [(".cache", "uv"), (".npm", "_npx"), ("ms-playwright",)]  # programs run from here
PROGRAMS = {".venv", "venv", "node_modules", "site-packages", "_npx", "ms-playwright", "archive-v0"}
PERSONAL = ("Documents", "Desktop", "Pictures", "Movies", "Videos", "Music", "Library", "Dropbox", "OneDrive", "Google Drive", "iCloud Drive")
SHOW_ALL = "--untracked-files=normal"  # a setting of the person can hide new files from `git status`
GIT_READS = {"rev-parse", "worktree", "status", "merge-base", "symbolic-ref", "ls-files", "show-ref"}


def git(*args: str, cwd: Path) -> tuple[int, str]:
    """Only questions. Without optional locks, `git status` does not even touch the index of a worktree."""
    if args[0] not in GIT_READS or (args[0] == "worktree" and args[1:2] != ("list",)):
        raise ValueError(f"This tool only reads, so it does not run: git {args[0]}")
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False,
                              env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    except OSError:
        return 127, ""
    return done.returncode, done.stdout.rstrip("\n")


def has_neighbors(path: Path, pairs: list[tuple[str, ...]]) -> bool:
    parts = tuple(p.lower() for p in path.parts)
    return any(parts[i:i + len(p)] == p for p in pairs for i in range(len(parts)))


def inside(path: Path, folder: Path) -> bool:
    """The folder itself, or something in it. It asks the disk, because /users and /Users can be one folder."""
    for each in (path, *path.parents):
        try:
            if os.path.samefile(each, folder):
                return True
        except OSError:
            pass
    return False


def kind_of(name: str) -> str:
    stem, ending = os.path.splitext(name.lower())
    if ending == ".gz" and os.path.splitext(stem)[1] in TEXT:
        return "text"
    return "raw" if ending in RAW else "text" if ending in TEXT else "other"


def shown(path: Path) -> str:
    """`~` for the home folder: shorter, and without the name of the person."""
    try:
        return str(Path("~") / path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def human(size: float) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"


def measure(folder: Path, deep: bool = True) -> dict[str, Any]:
    """Size on the disk, newest change, and what kind of files. It follows no link and counts a hard link once."""
    out: dict[str, Any] = {"bytes": 0, "raw": 0, "text": 0, "other": 0, "newest": 0.0, "git": False, "program": "", "odd": 0, "files": []}
    seen: set[tuple[int, int]] = set()
    todo = [folder]
    while todo:
        try:
            entries = list(os.scandir(todo.pop()))
        except OSError:
            out["odd"] += 1
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
                if entry.is_symlink():
                    out["odd"] += 1
                    continue
                if entry.name == ".git":
                    out["git"] = True
                # An archive that somebody unpacks keeps the old dates of its files. The change time tells the truth.
                out["newest"] = max(out["newest"], info.st_mtime, info.st_ctime)
                if entry.is_dir(follow_symlinks=False):
                    out["program"] = out["program"] or (entry.name if entry.name in PROGRAMS else "")
                    if deep:
                        todo.append(Path(entry.path))
                    continue
            except OSError:
                continue
            out["files"].append(os.path.relpath(entry.path, folder))
            if info.st_nlink > 1:
                if (info.st_dev, info.st_ino) in seen:
                    continue
                seen.add((info.st_dev, info.st_ino))
            size = getattr(info, "st_blocks", 0) * 512 or info.st_size
            out["bytes"] += size
            out[kind_of(entry.name)] += size
    return out


# ---------------------------------------------------------------------------
# Worktrees
# ---------------------------------------------------------------------------
def listed(cwd: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for line in git("worktree", "list", "--porcelain", cwd=cwd)[1].splitlines():
        key, _, value = line.partition(" ")
        if key == "worktree":
            out.append({"path": Path(value), "branch": "", "locked": False})
        elif out and key == "branch":
            out[-1]["branch"] = value.removeprefix("refs/heads/")
        elif out and key == "locked":
            out[-1]["locked"] = True
    return out


def main_refs(cwd: Path) -> list[str]:
    """The default branch, on the server and here. Being in one of them means that nothing gets lost."""
    names = [git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", cwd=cwd)[1], "origin/main", "origin/master", "main", "master"]
    refs = [f"refs/remotes/{n}" if n.startswith("origin/") else f"refs/heads/{n}" for n in names if n]
    return [r for r in dict.fromkeys(refs) if git("show-ref", "--verify", "--quiet", r, cwd=cwd)[0] == 0]


def last_change(path: Path) -> float:
    """When somebody last worked here, from Git's own files and the folder itself."""
    folder = git("rev-parse", "--absolute-git-dir", cwd=path)[1]
    times = [0.0]
    for file in [path, *(Path(folder) / n for n in ("HEAD", "index", "logs/HEAD") if folder)]:
        try:
            times.append(file.stat().st_mtime)
        except OSError:
            pass
    return max(times)


def private_files(path: Path, caches: tuple[str, ...]) -> list[str]:
    """Ignored files that are nowhere else. `git worktree remove` would delete them without a word."""
    out = []
    for line in git("status", "--porcelain", "--ignored", SHOW_ALL, cwd=path)[1].splitlines():
        name = line[3:].strip('"').rstrip("/")
        last = name.rsplit("/", 1)[-1]
        if not line.startswith("!!") or name in caches or last.endswith(".pyc"):
            continue
        # A folder of installed programs can hold a project that somebody works on, with its own Git.
        if last not in HARMLESS or (last in PROGRAMS and measure(path / name)["git"]):
            out.append(name)
    return out


def hidden_edits(path: Path) -> bool:
    """Somebody told Git to look away from a changed file. `git status` says nothing, and the change would be lost."""
    return any(line[:1] == "S" or line[:1].islower() for line in git("ls-files", "-v", cwd=path)[1].splitlines())


def same_file(one: Path, two: Path) -> bool:
    """The same content, byte by byte, in two files."""
    try:
        return not two.is_symlink() and not os.path.samefile(one, two) and filecmp.cmp(one, two, shallow=False)
    except OSError:
        return False


def why_keep(name: str, folder: Path, size: dict[str, Any], tree: dict[str, Any], kind: str, busy: bool, first: Path, since: float) -> str:
    """The reason that a build folder must stay, or nothing."""
    if kind == "primary":
        return "This is the original."
    if git("ls-files", "--", name, cwd=folder.parent)[1]:
        return "Git has files in it."
    if tree["locked"]:
        return "The worktree is locked in Git."
    if busy or size["newest"] > since:
        return "It changed not long ago."
    if size["git"]:
        return "It has a Git project in it."
    if name == ".cache":  # it can hold downloads that no build makes again
        if size["odd"]:
            return "It has links, or folders that cannot be read."
        there = first / name
        if there.is_symlink() or not there.is_dir():
            return "The main copy has no folder like this, and it can hold downloads."
        filecmp.clear_cache()
        alone = next((f for f in sorted(size["files"]) if not same_file(folder / f, there / f)), "")
        if alone:
            return f"Not all of its files are the same in the main copy, such as {alone}."
    return ""


def quoted(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'" if os.name == "nt" else shlex.quote(str(path))


def look_at(tree: dict[str, Any], first: Path, refs: list[str], active_hours: float, caches: tuple[str, ...], now: float) -> dict[str, Any]:
    path: Path = tree["path"]
    row: dict[str, Any] = {"name": path.name, "path": shown(path), "branch": tree["branch"] or "no branch", "kind": "", "keep": [], "caches": [], "commands": []}
    if not path.is_dir():
        return {**row, "kind": "missing", "keep": ["The folder is not there. Is it on a disk that is not connected?"]}
    if path == first:
        row.update(kind="primary", keep=["This is the main copy."])
    elif any(not line.startswith("!!") for line in git("status", "--porcelain", SHOW_ALL, cwd=path)[1].splitlines()):
        row.update(kind="dirty", keep=["It has work that is not committed."])
    elif not refs:
        row.update(kind="unmerged", keep=["There is no main branch to compare it with."])
    elif not any(git("merge-base", "--is-ancestor", "HEAD", ref, cwd=path)[0] == 0 for ref in refs):
        row.update(kind="unmerged", keep=["It has commits that are not in the main branch. After a squash merge it looks the same, so look at its pull request."])
    else:
        row["kind"] = "merged"
    busy = now - last_change(path) < active_hours * 3600
    if row["kind"] != "primary" and busy:
        row["keep"].append(f"Somebody worked here in the last {active_hours:g} hours." + (" A new worktree looks merged too." if row["kind"] == "merged" else ""))
    if tree["locked"]:
        row["keep"].append("It is locked in Git.")
    if has_neighbors(path, MANAGED):
        row["keep"].append("An app made it. Remove it in that app.")
    if row["kind"] == "merged":
        private = private_files(path, caches)
        if private:
            row["keep"].append(f"It has files that Git does not have, such as {private[0]}. Move them first.")
        if hidden_edits(path):
            row["keep"].append("Git was told to ignore changes in some of its files (skip-worktree). They would be lost.")
        if inside(Path.cwd(), path):
            row["keep"].append("You are in it now.")

    for name in caches:
        folder = path / name
        if folder.is_symlink() or not folder.is_dir():
            continue
        size = measure(folder)
        why = why_keep(name, folder, size, tree, row["kind"], busy, first, now - active_hours * 3600)
        row["caches"].append({"name": name, "bytes": size["bytes"], "free": not why, "why": why})
    free = [c for c in row["caches"] if c["free"]]
    if free:
        names = " ".join(quoted(Path(c["name"])) for c in free)
        # With -X, Git removes only what it ignores. It never touches a file that somebody added or changed.
        row["commands"].append({"does": f"Remove {' and '.join(c['name'] for c in free)} ({human(sum(c['bytes'] for c in free))}). " + " ".join(
            {".cache": "The main copy has the same files in .cache."}.get(c["name"], f"A build makes {c['name']} again.") for c in free),
                                "look": f"git -C {quoted(path)} clean -ndX -- {names}", "run": f"git -C {quoted(path)} clean -fdX -- {names}"})
    if row["kind"] == "merged" and len(free) < len(row["caches"]):
        row["keep"].append("It has a build folder that must stay.")
    if row["kind"] == "merged" and not row["keep"]:
        row["commands"].append({"does": "Remove this worktree. Its branch stays. Git refuses if there are changes that are not committed, but it says nothing about files that it ignores, so look first.",
                                "look": f"git -C {quoted(path)} status --short --ignored {SHOW_ALL}",
                                "run": f"git -c status.showUntrackedFiles=normal -C {quoted(first)} worktree remove {quoted(path)}"})
    return row


# ---------------------------------------------------------------------------
# A folder of downloads
# ---------------------------------------------------------------------------
def refuse_scratch(folder: Path, trees: list[Path]) -> str:
    """A folder that is not only downloads gets no commands."""
    if folder == Path(folder.anchor) or inside(Path.home(), folder):
        return "This is not a folder for downloads. Choose the folder itself."
    if has_neighbors(folder, RUNTIMES):
        return "Programs run from this folder. Its own tool cleans it."
    if any(inside(folder, t) or inside(t, folder) for t in [*trees, Path.cwd()]):
        return "This folder has the project or one of its worktrees in it."
    if git("rev-parse", "--show-toplevel", cwd=folder)[0] == 0:
        return "This folder is a part of a Git project, so it can be an archive."
    return ""


def scratch(folder: Path, trees: list[Path], active_hours: float, now: float) -> dict[str, Any]:
    folder = folder.expanduser().resolve()
    out: dict[str, Any] = {"path": shown(folder), "problem": "" if folder.is_dir() else "This folder is not there.", "rows": []}
    out["problem"] = out["problem"] or refuse_scratch(folder, trees)
    if out["problem"]:
        return out
    personal = any(inside(folder, Path.home() / name) for name in PERSONAL)
    try:
        children = sorted(p for p in folder.iterdir() if p.is_dir() and not p.is_symlink())
    except OSError as err:
        return {**out, "problem": f"This folder cannot be read: {err.strerror}."}
    with ThreadPoolExecutor(4) as pool:
        sizes = [(child, True, size) for child, size in zip(children, pool.map(measure, children))]
    for child, deep, size in [*sizes, (folder, False, measure(folder, deep=False))]:
        keep = []
        if now - size["newest"] < active_hours * 3600:
            keep.append(f"It changed in the last {active_hours:g} hours.")
        if size["git"]:
            keep.append("It has a Git project in it.")
        if size["program"] or has_neighbors(child, RUNTIMES):
            keep.append(f"It has installed programs in it{' (' + size['program'] + ')' if size['program'] else ''}.")
        if personal:
            keep.append("It is in a personal folder, so this tool gives no command for it.")
        row = {"name": child.name if deep else "(files that are in no folder)", **{k: size[k] for k in ("bytes", "raw", "text", "other")}, "keep": keep, "commands": []}
        if size["raw"] and not keep:
            row["commands"].append({"does": f"Remove pictures, PDFs and archives ({human(size['raw'])}). Transcripts and scripts stay. First make sure that your final scans are in your archive.", **strip_raw(child, deep)})
        if deep or size["bytes"]:
            out["rows"].append(row)
    out["rows"].sort(key=lambda r: -r["bytes"])
    return out


def strip_raw(folder: Path, deep: bool = True) -> dict[str, str]:
    """Only files that came more than a day ago, and only the raw kinds. A transcript as .txt.gz stays."""
    if os.name == "nt":
        kinds = ",".join(f"'{e}'" for e in sorted(RAW))
        base = (f"Get-ChildItem -LiteralPath {quoted(folder)}{' -Recurse' if deep else ''} -File | Where-Object {{ @({kinds}) -contains $_.Extension.ToLower() "
                f"-and $_.Name -notmatch '\\.({'|'.join(sorted(e[1:] for e in TEXT))})\\.gz$' -and $_.LastWriteTime -lt (Get-Date).AddDays(-1) -and $_.CreationTime -lt (Get-Date).AddDays(-1) }}")
        return {"look": base, "run": base + " | Remove-Item"}
    kinds = " -o ".join(f"-iname '*{e}'" for e in sorted(RAW))
    texts = " ".join(f"! -iname '*{e}.gz'" for e in sorted(TEXT))
    base = f"find {quoted(folder)}{'' if deep else ' -maxdepth 1'} -type f -mtime +0 -ctime +0 \\( {kinds} \\) {texts}"
    return {"look": base + " -print", "run": base + " -delete"}


# ---------------------------------------------------------------------------
def free_space(folder: Path, warn_gib: float = WARN_GIB) -> dict[str, Any]:
    use = shutil.disk_usage(folder)
    return {"free": use.free, "total": use.total, "warn_gib": warn_gib, "low": use.free < warn_gib * 1024 ** 3}


def audit(cwd: Path, *, warn_gib: float = WARN_GIB, active_hours: float = ACTIVE_HOURS, caches: tuple[str, ...] = CACHES,
          scratches: list[Path] | None = None, now: float | None = None) -> dict[str, Any]:
    now = time.time() if now is None else now
    trees = listed(cwd)
    rows: list[dict[str, Any]] = []
    if trees:
        first, refs = trees[0]["path"], main_refs(cwd)
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(lambda t: look_at(t, first, refs, active_hours, caches, now), trees))
    places = [t["path"].resolve() for t in trees]
    return {"disk": free_space(cwd, warn_gib), "worktrees": rows, "scratch": [scratch(s, places, active_hours, now) for s in scratches or []],
            "can_go": sum(c["bytes"] for r in rows for c in r["caches"] if c["free"])}


KINDS = {"primary": "primary", "dirty": "dirty", "unmerged": "unmerged", "merged": "merged & clean", "missing": "missing"}


def as_text(found: dict[str, Any]) -> str:
    disk = found["disk"]
    lines = [f"Free on this disk: {disk['free'] / 1024 ** 3:.0f} of {disk['total'] / 1024 ** 3:.0f} GiB"
             + (f"   LOW: under {disk['warn_gib']:g} GiB" if disk["low"] else "")]
    if found["worktrees"]:
        lines += ["", f"Worktrees ({len(found['worktrees'])}):"]
    for r in found["worktrees"]:
        lines.append(f"\n  {r['name']}  [{KINDS[r['kind']]}]  {r['branch']}\n    {r['path']}")
        lines += [f"    KEEP   : {k}" for k in r["keep"]]
        lines += [f"    {c['name']:<7}: {human(c['bytes'])}" + ("" if c["free"] else f"  (keep: {c['why'][0].lower() + c['why'][1:]})") for c in r["caches"]]
        lines += commands_text(r["commands"])
    for s in found["scratch"]:
        lines += ["", f"Downloads in {s['path']}:" + (f" {s['problem']}" if s["problem"] else "")]
        for r in s["rows"]:
            lines.append(f"\n  {r['name']}  {human(r['bytes'])}: pictures, PDFs and archives {human(r['raw'])}, transcripts and scripts {human(r['text'])}, other {human(r['other'])}")
            lines += [f"    KEEP   : {k}" for k in r["keep"]] + commands_text(r["commands"])
    lines += ["", "This tool deleted nothing. A person decides, runs “look” first, and then “run”.",
              "Some disks share the space of copied files (APFS, Btrfs). Then you get back less than the size here."]
    return "\n".join(lines)


def commands_text(commands: list[dict[str, str]]) -> list[str]:
    return [x for c in commands for x in (f"    MAY GO : {c['does']}", f"      look : {c['look']}", f"      run  : {c['run']}")]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--warn-gib", type=float, default=WARN_GIB, help="say LOW under this free space (default: %(default)g)")
    p.add_argument("--active-hours", type=float, default=ACTIVE_HOURS, help="what changed in this time stays (default: %(default)g)")
    p.add_argument("--scratch", action="append", type=Path, default=[], metavar="PATH", help="also look at a folder of downloads (more than once is fine)")
    p.add_argument("--cache", action="append", default=[], metavar="NAME", help=f"a build folder at the top of a worktree (default: {', '.join(CACHES)})")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    if any(not re.fullmatch(r"[\w.-]+", c) or c in (".", "..", ".git") for c in a.cache):
        p.error("--cache takes the name of one folder, such as build")
    found = audit(Path.cwd(), warn_gib=a.warn_gib, active_hours=max(1.0, a.active_hours), caches=tuple(a.cache) or CACHES, scratches=a.scratch)
    print(json.dumps(found, indent=2, ensure_ascii=False) if a.json else as_text(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
