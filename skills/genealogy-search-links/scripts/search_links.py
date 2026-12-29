#!/usr/bin/env python3
"""Search links and archive rules for an agent that has no desk and no family folder (stdlib Python 3.10+).

This file and the three beside it (desk_sites.py, archives.py, archives.json) work alone. The skill
`genealogy-search-links` carries a copy of them. Nothing here opens a website, and nothing is saved.

  python3 search_links.py sites --place "Dubuque, Iowa" --from 1880
  python3 search_links.py link --site familysearch --given Anna --surname Keller --from 1880 --place "Dubuque, Iowa"
  python3 search_links.py who www.findagrave.com
  python3 search_links.py closed
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archives  # noqa: E402
import desk_sites  # noqa: E402


def for_the_person(built: dict) -> str:
    """One search as a message that the person can follow in a chat."""
    key = built["site"]
    site = desk_sites.SITES[key]
    out = [f"{site['name']}" + (f" ({site['cost']})" if site.get("cost") else "")]
    out += [f"Problem: {p}" for p in built["problems"]]
    out += [f"Check: {d} Is this the right archive?" for d in built["doubts"]]
    if built["url"]:
        out.append(("Open: " if site["open"] == "link" else "Go to: ") + built["url"])
    if built["line"] and site["open"] != "link":
        out.append(f"Paste this search: {built['line']}")
    if built["fields"]:
        out.append("Fill in:")
        out += [f"  {name}: {value}" for name, value in built["fields"]]
    if built["note"]:
        out.append(built["note"])
    out += [f"Not in the search: {name} ({value}). {advice}".rstrip() for name, value, advice in built["left_out"]]
    for more in built["more"]:
        found = more["url"] or more["line"] or ", ".join(f"{k}: {v}" for k, v in more["fields"])
        out.append(f"Also: {more['label']}: {found}")
    if site.get("save") and not built["problems"]:
        out.append(f"To save: {site['save']}")
    return "\n".join(out)


def fitting(facts: dict) -> list[dict]:
    """The archives that can hold this record, the ones of its own place first."""
    s = desk_sites.clean(facts)
    rows = []
    for key in desk_sites.SITES:
        if key == "other" or (key == "familysearch-film" and "film" not in s) or desk_sites.doubts(key, s):
            continue
        row = desk_sites.describe(key)
        if row["local"] and not desk_sites.country_of(s):
            continue
        rows.append(row)
    return sorted(rows, key=lambda r: not r["local"])


def verdict(text: str) -> tuple[int, str]:
    """Who may search this archive. 0: a program. 2: only a person. 3: nobody has checked it."""
    if "." not in text:
        found = [e for e in {id(e): e for e in archives.register().values()}.values() if text.lower() in e["name"].lower()]
        if not found:
            return 3, f"No archive with the name {text!r}. Give its address, such as www.example.org."
        text = found[0]["hosts"][0]
        if len(found) > 1:
            return 3, "More than one archive has this name. Give one address:\n" + "\n".join(f"  {e['hosts'][0]}  {e['name']}" for e in found)
    host = archives.host_of(text)
    if not host:
        return 2, f"This is not an address: {text!r}"
    entry = archives.who(host)
    lines = archives.in_words(entry, host)
    if entry["who"] != "program":
        site = archives.desk_name(host)
        lines.append(f"  Do not open it. Give the person a search: search_links.py link --site {site}" if site != "other"
                     else "  Do not open it. Give the person the address and what to look for.")
    elif entry.get("through"):
        lines.append(f"  Use only {entry['tool']}.")
    return {"program": 0, "unknown": 3}.get(entry["who"], 2), "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="search_links.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, text in (("sites", "the archives that can hold this record"), ("link", "one search, as a message for the person")):
        a = sub.add_parser(name, help=text, description=text)
        if name == "link":
            a.add_argument("--site", required=True, choices=list(desk_sites.SITES), metavar="SITE", help="see: search_links.py sites")
        for key, words in desk_sites.FIELDS.items():
            choices = {"event": desk_sites.EVENTS, "sex": desk_sites.SEXES}.get(key)
            a.add_argument("--" + key.replace("_", "-"), dest=key, default="", choices=choices, help=words)
        a.add_argument("--json", action="store_true")
    a = sub.add_parser("who", help="who may search this archive")
    a.add_argument("archive")
    sub.add_parser("closed", help="the archives that are for people only")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "who":
            code, text = verdict(args.archive)
            print(text)
            return code
        if args.cmd == "closed":
            for host, entry in archives.people_only().items():
                print(f"{host:<28} {entry['name']}")
            return 0
        facts = {k: getattr(args, k) for k in desk_sites.FIELDS if getattr(args, k)}
        if args.cmd == "sites":
            rows = fitting(facts)
            if args.json:
                print(json.dumps(rows, indent=2, ensure_ascii=False))
            else:
                for r in rows:
                    print(f"{r['key']:<22} {r['name']} ({r['kind']}, {r['cost']})" + (f"  An agent may use {r['agents']}." if r["agents"] else ""))
            return 0
        built = desk_sites.build(args.site, facts)
        print(json.dumps(built, indent=2, ensure_ascii=False) if args.json else for_the_person(built))
        return 2 if built["problems"] else 0
    except ValueError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
