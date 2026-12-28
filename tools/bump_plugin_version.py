#!/usr/bin/env python3
"""Keep Grok plugin manifests on one semantic version (stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
MANIFESTS = [
    ROOT / ".cursor-plugin" / "plugin.json",
    ROOT / "plugin.json",
    ROOT / ".cursor-plugin" / "marketplace.json",
]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def current_version() -> str:
    return str(load(ROOT / ".cursor-plugin" / "plugin.json")["version"])


def bump_patch(version: str) -> str:
    match = SEMVER_RE.match(version)
    if not match:
        raise SystemExit(f"Unsupported version: {version}")
    major, minor, patch = (int(part) for part in match.groups())
    return f"{major}.{minor}.{patch + 1}"


def write_version(version: str) -> None:
    grok = load(ROOT / ".cursor-plugin" / "plugin.json")
    grok["version"] = version
    dump(ROOT / ".cursor-plugin" / "plugin.json", grok)

    agent = load(ROOT / "plugin.json")
    agent["version"] = version
    dump(ROOT / "plugin.json", agent)

    market = load(ROOT / ".cursor-plugin" / "marketplace.json")
    market.setdefault("metadata", {})["version"] = version
    plugins = market.get("plugins") or []
    if plugins and isinstance(plugins[0], dict):
        plugins[0]["version"] = version
    dump(ROOT / ".cursor-plugin" / "marketplace.json", market)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync or bump the Grok plugin version.")
    parser.add_argument("--set", dest="set_version", help="Write this MAJOR.MINOR.PATCH version.")
    parser.add_argument("--patch", action="store_true", help="Bump the patch version.")
    parser.add_argument("--print", action="store_true", help="Print the current version.")
    args = parser.parse_args()

    version = current_version()
    if args.print and not (args.set_version or args.patch):
        print(version)
        return 0
    if args.set_version:
        version = args.set_version
    elif args.patch:
        version = bump_patch(version)
    else:
        parser.error("choose --print, --set, or --patch")
    if not SEMVER_RE.match(version):
        raise SystemExit(f"Unsupported version: {version}")
    write_version(version)
    print(version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
