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
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_SKILLS_DIR = ROOT / "skills"

UPSTREAM_SOURCES: dict[str, dict[str, Any]] = {
    "cuth": {
        "repo": "ItIsCuthNotCup/genealogy-agent-skills",
        "branch": "main",
        "license": "Apache-2.0",
        "layout": "multi-dir",
        "description": "25+ evidence-first regional and forensic genealogy skills (US, UK, Ireland, Benelux, DACH, Commonwealth, DNA, GPS, newspapers, manifests, etc.)",
    },
    "paper-trail": {
        "repo": "nachoiacovino/skills",
        "branch": "main",
        "license": "MIT",
        "layout": "subpath",
        "subpath": "skills/paper-trail",
        "skill_name": "paper-trail",
        "description": "Interview-first research discipline, shared logs, positive-control negative searches, turn-taking, and blind handwriting review (Nacho Iacovino)",
    },
    "genealogy-research": {
        "repo": "sliday/genealogy-research",
        "branch": "main",
        "license": "MIT",
        "layout": "root",
        "skill_name": "genealogy-research",
        "description": "GPS rigor, paleography anti-hallucination, column-strip montages, evidence cropping, and GEDCOM checking (Stas Kulesh)",
    },
    "autoresearch-genealogy": {
        "repo": "mattprusak/autoresearch-genealogy",
        "branch": "main",
        "license": "MIT",
        "layout": "root",
        "skill_name": "archive-checklists",
        "description": "Regional archive checklists, verification checklists, archive manners, and confidence tiers (Matt Prusak)",
    },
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


def list_upstream_tree(repo: str, branch: str) -> dict[str, Any]:
    branch_info = gh_api_json(f"repos/{repo}/branches/{branch}")
    sha = branch_info["commit"]["sha"]
    tree_resp = gh_api_json(f"repos/{repo}/git/trees/{sha}?recursive=1")
    blobs = {
        item["path"]: item["sha"]
        for item in tree_resp.get("tree", [])
        if item.get("type") == "blob"
    }
    return {"head_sha": sha, "blobs": blobs}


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
) -> tuple[bool, list[str]]:
    agents_dir = target_root / ".agents" / "skills"
    skill_dir = agents_dir / skill_name
    prefix = (src_prefix.rstrip("/") + "/") if src_prefix else ""

    up_files = {
        (p[len(prefix) :] if prefix else p): sha
        for p, sha in blobs.items()
        if (p.startswith(prefix) if prefix else True)
    }
    if not up_files:
        raise ValueError(f"No files found at prefix {src_prefix!r} in {repo}@{ref[:8]}")

    changed: list[str] = []
    py_written: list[Path] = []

    for rel, up_sha in sorted(up_files.items()):
        # Skip nested git/ci metadata for root-layout repos
        if rel.startswith((".github/", ".git")):
            continue
        dest = skill_dir / rel
        if dest.exists() and git_blob_sha(dest.read_bytes()) == up_sha:
            continue
        changed.append(rel)
        if not dry_run:
            data = fetcher(repo, ref, f"{prefix}{rel}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            if rel.endswith(".py"):
                py_written.append(dest)

    # Preserve upstream LICENSE & NOTICE inside every synced skill directory
    for legal in ("LICENSE", "NOTICE"):
        if legal in blobs and legal not in up_files:
            dest = skill_dir / legal
            if not dest.exists() or git_blob_sha(dest.read_bytes()) != blobs[legal]:
                changed.append(legal)
                if not dry_run:
                    skill_dir.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(fetcher(repo, ref, legal))

    if not dry_run:
        ensure_claude_symlink(target_root, skill_name)
        for pyf in py_written:
            py_compile.compile(str(pyf), doraise=True)

    return bool(changed), changed


def cmd_list_sources(_: argparse.Namespace) -> int:
    print("Bundled MIT skills (install via `install-local`):")
    for p in sorted(BUNDLED_SKILLS_DIR.iterdir()):
        if p.is_dir() and (p / "SKILL.md").is_file():
            print(f"  - {p.name}")
    print("\nSupported upstream open-source repositories (install via `sync`):")
    for key, info in UPSTREAM_SOURCES.items():
        print(f"  - {key:22s} | {info['repo']} ({info['license']}) — {info['description']}")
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
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sources_record: dict[str, Any] = manifest.setdefault("sources", {})

    plan: list[tuple[str, list[str] | None]] = []
    if args.preset == "starter":
        plan = [
            ("paper-trail", None),
            ("genealogy-research", None),
            ("cuth", STARTER_CUTH_SKILLS),
        ]
    elif args.preset == "all":
        plan = [
            ("paper-trail", None),
            ("genealogy-research", None),
            ("autoresearch-genealogy", None),
            ("cuth", None),
        ]
    elif args.source:
        plan = [(args.source, args.skill or None)]
    else:
        print("Specify --preset starter|all or --source <key> [--skill <name>].", file=sys.stderr)
        return 2

    for src_key, skill_filter in plan:
        info = UPSTREAM_SOURCES[src_key]
        tree = list_upstream_tree(info["repo"], info["branch"])
        sha = tree["head_sha"]
        blobs = tree["blobs"]

        if info["layout"] == "multi-dir":
            available = sorted(
                p.split("/", 1)[0]
                for p in blobs
                if p.endswith("/SKILL.md") and p.count("/") == 1
            )
            chosen = skill_filter if skill_filter else available
            for sk in chosen:
                changed, files = sync_files_into_skill(
                    target_root=target,
                    repo=info["repo"],
                    ref=sha,
                    blobs=blobs,
                    src_prefix=sk,
                    skill_name=sk,
                    dry_run=args.dry_run,
                )
                verb = "UPDATE" if changed else "OK    "
                print(f"  [{verb}] {src_key}/{sk} ({len(files)} file(s))")
            synced_names = chosen
        else:
            prefix = info.get("subpath", "")
            sk_name = info["skill_name"]
            changed, files = sync_files_into_skill(
                target_root=target,
                repo=info["repo"],
                ref=sha,
                blobs=blobs,
                src_prefix=prefix,
                skill_name=sk_name,
                dry_run=args.dry_run,
            )
            verb = "UPDATE" if changed else "OK    "
            print(f"  [{verb}] {src_key} -> {sk_name} ({len(files)} file(s))")
            synced_names = [sk_name]

        sources_record[src_key] = {
            "repo": info["repo"],
            "license": info["license"],
            "last_synced_sha": sha,
            "last_synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "skills": synced_names,
        }

    if not args.dry_run:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"Updated manifest: {manifest_path}")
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
    sy.add_argument("--dry-run", action="store_true")

    args = p.parse_args(argv)
    if args.cmd == "list-sources":
        return cmd_list_sources(args)
    if args.cmd == "install-local":
        return cmd_install_local(args)
    if args.cmd == "sync":
        return cmd_sync(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
