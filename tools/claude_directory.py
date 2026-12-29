#!/usr/bin/env python3
"""Build the edition of the kit for Claude's plugin directory (stdlib only).

  python3 tools/claude_directory.py build FOLDER

The edition holds the skills, commands and tools of the kit, with a README and a hook of its own. It leaves out
the tests, the UI engine, the pictures and the manifests of other agents. GitHub Actions puts it on the branch
`claude-directory` after each change on main. See docs/CLAUDE_DIRECTORY.md.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWN = ROOT / "docs" / "claude-directory"
REPO = "https://github.com/starl3xx/ethical-genealogy-agent-kit"
LARGEST = 256 * 1024
MOST_FILES = 512

LEFT_OUT = {
    "tools/bump_plugin_version.py",
    "tools/validate_plugin.py",
    "tools/claude_directory.py",
    "skills/library-of-congress-ethical-access/README.md",
    "docs/ANY_AGENT.md",
    "docs/GROK_PLUGIN.md",
    "docs/CLAUDE_DIRECTORY.md",
}
LISTING = {
    "displayName": "Ethical Genealogy Agent Kit",
    "icon": "./.claude-plugin/icon.png",
    "documentationUrl": f"{REPO}#readme",
    "supportUrl": f"{REPO}/issues",
    "privacyPolicyUrl": f"{REPO}/blob/main/PRIVACY.md",
    "termsOfServiceUrl": f"{REPO}/blob/main/LICENSE",
}

# The directory allows no other variable and no inline program in a hook. If the plugin is updated or removed while a session is
# open, a file can be gone. Python ends with 2 then, and Claude Code reads that as a no to every tool. Bash ends with 127, which is no answer.
GUARD = """#!/bin/bash
# The guard of the Ethical Genealogy Agent Kit (tools/guard.py). If its file is gone, it says nothing, so your work goes on.
if [ -f "${CLAUDE_PLUGIN_ROOT}/tools/guard.py" ]; then
  exec python3 "${CLAUDE_PLUGIN_ROOT}/tools/guard.py"
fi
"""

IN_CHAT = ("If you cannot reach the tools, as in a Claude chat, say so in one sentence and use the `genealogy-search-links` skill. "
           "The tools need Claude Code or Cowork on the person's own computer.")

# Words that only this edition uses. Each old text must be there, so that a change of the source is noticed.
CHANGES: dict[str, list[tuple[str, str]]] = {
    "skills/ethical-genealogy/SKILL.md": [
        ("[NARRATIVE_HISTORY.md](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/docs/NARRATIVE_HISTORY.md)",
         "[references/NARRATIVE_HISTORY.md](references/NARRATIVE_HISTORY.md)"),
        ("   - GPS grading, namesakes, blank fields, Latin names, Galicia routing: install `genealogy-research` with `python3 tools/bootstrap_skills.py sync --preset starter`, then read that skill. House rules in this kit override any FamilySearch MCP instructions in upstream skills.",
         "   - More skills for a place or a subject: the person chooses them on the setup page. The rules of this kit win over any FamilySearch MCP instructions in an outside skill."),
        ("Claude Duet, OpenAI dots, Skydive, Muse and other agents on a cloud computer follow these rules too:",
         "Claude Duet and other agents on a cloud computer follow these rules too:"),
        ("- Keys go into the platform's own store for secrets. If the platform adds a key to each request, set `ARCHIVE_KEYS_BY_PROXY` to the names of those keys.\n", ""),
        ("## Install the tools into a family repository\n\nWhen the user wants the kit inside their own archive:\n\n```bash\npython3 tools/bootstrap_skills.py install-local\npython3 tools/coord.py status\n```\n\nCopy `AGENTS.template.md` to `AGENTS.md` if the repository does not already have research rules.",
         "## Rules for a family repository\n\nIf the person asks for it, `python3 tools/setup.py rules` writes the research rules into the repository."),
    ],
    "skills/multi-agent-genealogy-coordinator/SKILL.md": [
        ("or install the kit into the repository first.", f"which in Claude Code is `${{CLAUDE_PLUGIN_ROOT}}/tools/`. {IN_CHAT}"),
    ],
    "skills/family-tree-file/SKILL.md": [
        ("If you cannot reach the tool, stop and tell the person.",
         "If you cannot reach the tool, as in a Claude chat, stop and tell the person that this needs Claude Code or Cowork on their own computer."),
    ],
    "skills/archival-document-restore/SKILL.md": [
        ("`SKILL_FOLDER` is the folder that holds this `SKILL.md`.",
         "`SKILL_FOLDER` is the folder that holds this `SKILL.md`. In Claude Code that is `${CLAUDE_SKILL_DIR}`. This needs the person's own computer."),
    ],
    "skills/library-of-congress-ethical-access/SKILL.md": [
        ("`scripts/` is beside this `SKILL.md`.",
         "`scripts/` is beside this `SKILL.md`, and in Claude Code its folder is `${CLAUDE_SKILL_DIR}/scripts`. These commands need the person's own computer."),
    ],
    "AGENTS.template.md": [
        ("## 6. Updating the Kit Safely\n", "## 6. Updating the Kit Safely\n\nThe plugin from Claude's directory updates through Claude. The rest of this section is for a copy of the kit in Git.\n\n"),
    ],
}


def sources() -> list[str]:
    found = ["AGENTS.template.md", "CITATIONS.md", "LICENSE", "PRIVACY.md"]
    found += [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "tools").iterdir()) if p.is_file()]
    found += [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "commands").glob("*.md"))]
    found += [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "docs").glob("*.md"))]
    found += [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "skills").rglob("*")) if p.is_file()]
    skip = {"__pycache__", ".DS_Store", "tests"}
    return [f for f in found if f not in LEFT_OUT and not skip & set(f.split("/")) and not f.endswith((".pyc", ".kit.local"))]


def change(rel: str, text: str) -> str:
    for old, new in CHANGES.get(rel, []):
        if old not in text:
            raise SystemExit(f"{rel} changed. Update tools/claude_directory.py for: {old[:80]}")
        text = text.replace(old, new)
    if rel.startswith("commands/"):
        text, count = re.subn(r"^(# [^\n]+)\n", lambda m: f"{m.group(1)}\n\n{IN_CHAT}\n", text, count=1, flags=re.M)
        if not count:
            raise SystemExit(f"{rel} has no heading.")
    return text


def link_outside(rel: str, text: str, inside: set[str]) -> str:
    """A link to a file that this edition leaves out goes to the repository."""
    def fix(m: re.Match[str]) -> str:
        target = m.group(1)
        if re.match(r"(https?:|mailto:|#)", target):
            return m.group(0)
        path, _, anchor = target.partition("#")
        full = posixpath.normpath(posixpath.join(posixpath.dirname(rel), path))
        if full in inside or any(f.startswith(full + "/") for f in inside):
            return m.group(0)
        return f"]({REPO}/blob/main/{full}{'#' + anchor if anchor else ''})"
    return re.sub(r"\]\(([^)\s]+)\)", fix, text)


def as_json(data: dict) -> bytes:
    return (json.dumps(data, indent=2) + "\n").encode()


def edition() -> dict[str, bytes]:
    files = {rel: (ROOT / rel).read_bytes() for rel in sources()}
    files["README.md"] = (OWN / "README.md").read_bytes()
    files[".claude-plugin/icon.png"] = (ROOT / "assets" / "icon.png").read_bytes()

    narrative = "skills/ethical-genealogy/references/NARRATIVE_HISTORY.md"
    text = (ROOT / "docs" / "NARRATIVE_HISTORY.md").read_text(encoding="utf-8")
    files[narrative] = link_outside("docs/NARRATIVE_HISTORY.md", text, set()).encode()

    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    manifest.pop("hooks", None)
    files[".claude-plugin/plugin.json"] = as_json({"name": manifest.pop("name"), **LISTING, **manifest})

    hooks = json.loads((ROOT / ".claude-plugin" / "hooks.json").read_text(encoding="utf-8"))
    for group in hooks["hooks"]["PreToolUse"]:
        for hook in group["hooks"]:
            hook["command"] = "bash"
            hook["args"] = ["${CLAUDE_PLUGIN_ROOT}/hooks/guard.sh"]
    files["hooks/guard.sh"] = GUARD.encode()
    files["hooks/hooks.json"] = as_json(hooks)

    inside = set(files)
    for rel in inside:
        if rel.endswith(".md") and rel != narrative:
            text = change(rel, files[rel].decode("utf-8"))
            files[rel] = link_outside(rel, text, inside).encode("utf-8")
    return dict(sorted(files.items()))


def problems(files: dict[str, bytes]) -> list[str]:
    out = []
    if len(files) > MOST_FILES:
        out.append(f"{len(files)} files; the directory holds more than {MOST_FILES} for review")
    for rel, data in files.items():
        if rel.endswith(".png"):
            continue
        if len(data) >= LARGEST:
            out.append(f"{rel} is 256 KiB or larger")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            out.append(f"{rel} is not text")
            continue
        if re.search(r"\b(git clone|brew install|apt(-get)? install|pip3? install|npm install|npx |uvx )\b", text) and rel.startswith(("skills/", "commands/", "docs/", "README")) and rel.endswith(".md"):
            out.append(f"{rel} names an install command. Link to the maker's installation guide instead.")
    return out


def build(folder: Path) -> int:
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty.")
    files = edition()
    wrong = problems(files)
    if wrong:
        raise SystemExit("The Claude directory edition is not ready:\n  " + "\n  ".join(wrong))
    for rel, data in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o644)
    print(f"Wrote {len(files)} files to {folder}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write the edition into an empty folder")
    b.add_argument("folder", type=Path)
    return build(parser.parse_args().folder)


if __name__ == "__main__":
    sys.exit(main())
