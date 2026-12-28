#!/usr/bin/env python3
"""Repository bridge to the library-of-congress-ethical-access skill CLI.

Combines `loc_archive_cli.py` with `tools/coord.py` shared per-site locks and
worktree-shared `.env` / `.cache/loc-archive/` storage so multiple AI agents
never collide or bypass Cloudflare challenges on `www.loc.gov`.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Prefer installed `.agents/skills/...`, fall back to bundled `skills/...`
_CANDIDATE_SCRIPT_DIRS = [
    ROOT / ".agents" / "skills" / "library-of-congress-ethical-access" / "scripts",
    ROOT / "skills" / "library-of-congress-ethical-access" / "scripts",
]
for _d in _CANDIDATE_SCRIPT_DIRS:
    if (_d / "loc_archive_cli.py").is_file():
        sys.path.insert(0, str(_d))
        break
sys.path.insert(0, str(ROOT / "tools"))

import coord  # noqa: E402
import loc_archive_cli as loc_cli  # noqa: E402

DIRECT_LOC_COMMANDS = {"loc-api", "chronam"}


def coord_lock_reason(site: str) -> str | None:
    """Return lock reason if tools/coord.py currently has `site` LOCKED/CLOSED."""
    turn_file = coord.coord_dir() / "research-log" / "turns" / f"{site}.json"
    if not turn_file.is_file():
        return None
    try:
        state = json.loads(turn_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if int(state.get("refusals", 0) or 0) > 1:
        return f"LOCKED ({state['refusals']}x: {state.get('why', 'refused')})"
    if float(state.get("until", 0) or 0) > time.time():
        return f"CLOSED ({state.get('why', 'cooldown')})"
    return None


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    subcmd: str | None = None
    i = 0
    while i < len(args):
        tok = args[i]
        if tok in ("--env-file", "--cache-dir", "--output"):
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        subcmd = tok
        break

    if subcmd in DIRECT_LOC_COMMANDS or (subcmd == "doctor" and "--probe-loc-api" in args):
        lock = coord_lock_reason("www.loc.gov") or coord_lock_reason("loc.gov")
        if lock:
            msg = {
                "ok": False,
                "error_type": "CoordSiteLockedError",
                "error": (
                    f"www.loc.gov is currently {lock} in tools/coord.py. "
                    "Use zero-Cloudflare subcommands (sanborn, labs, sru, id-suggest, iiif, "
                    "dpla, ia-loc, american-stories) now. Once LoC approves LOC_USER_AGENT "
                    "and it is saved in .env, clear the lock with: "
                    "python3 tools/coord.py turn clear www.loc.gov && python3 tools/coord.py turn clear loc.gov"
                ),
            }
            print(json.dumps(msg, indent=2), file=sys.stderr)
            return 2

    return loc_cli.main(args)


if __name__ == "__main__":
    sys.exit(main())
