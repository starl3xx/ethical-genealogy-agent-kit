#!/usr/bin/env python3
"""Make the title and the text of a GitHub Release from the entry in CHANGELOG.md (stdlib only).

    python3 .github/scripts/release_notes.py 1.0.57 --repo OWNER/NAME --out notes.md

Prints the title and writes the text. The Plugin workflow runs it after each new version.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = re.compile(r"(`+[^`]*`+)")
LINK = re.compile(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)")
MENTION = re.compile(r"(?<![\w/.@-])@[A-Za-z0-9][\w-]*")
# The last line of every release. The app is not out yet: change this line when it is.
CLOSING = ("Kinmark, a genealogy app for Mac built on this kit, is coming soon: "
           "[join the list](https://kinmark.family/?s=kit-release).")


def entry(changelog: str, version: str) -> str:
    """The text below the heading of one version, without the heading."""
    parts = re.split(rf"(?m)^## {re.escape(version)}(?=\s|$).*$", changelog, maxsplit=1)
    text = re.split(r"(?m)^## ", parts[1], maxsplit=1)[0].strip() if len(parts) == 2 else ""
    if not text:
        raise SystemExit(f"CHANGELOG.md has no entry for {version}. Add one and push: the release follows then.")
    return text


def title(version: str, text: str) -> str:
    """GitHub puts the title in the subject of its email, so an urgent version says so there."""
    return f"{version}: please update" if text.startswith("**Please update") else version


def body(text: str, version: str, repo: str) -> str:
    base = f"https://github.com/{repo}/blob"
    parts = CODE.split(text)
    for i in range(0, len(parts), 2):  # the odd parts are code: leave them as they are
        parts[i] = LINK.sub(rf"]({base}/v{version}/\1)", parts[i])  # a release has no folder for a relative link
        parts[i] = MENTION.sub(r"`\g<0>`", parts[i])  # names from other websites must not notify people on GitHub
    return "".join(parts) + (
        f"\n\n---\n\n[How to update]({base}/main/README.md#updating). Did you skip versions? "
        f"Look in the [changelog]({base}/main/CHANGELOG.md) for entries that start with “Please update”.\n\n{CLOSING}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version")
    parser.add_argument("--repo", required=True, help="OWNER/NAME on GitHub")
    parser.add_argument("--out", type=Path, required=True, help="write the text to this file")
    args = parser.parse_args()
    text = entry((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), args.version)
    args.out.write_text(body(text, args.version, args.repo), encoding="utf-8")
    print(title(args.version, text))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
