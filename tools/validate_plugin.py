#!/usr/bin/env python3
"""Validate the plugin manifests for Claude Code, Grok Build and Agent Plugins (stdlib only)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)


def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"{path.relative_to(ROOT)}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"{path.relative_to(ROOT)}: expected a JSON object")
    return data


def require(cond: bool, message: str, errors: list[str]) -> None:
    if not cond:
        errors.append(message)


def check_rel_path(rel: str, errors: list[str], label: str) -> Path | None:
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        errors.append(f"{label}: path must be relative and stay inside the plugin: {rel!r}")
        return None
    path = (ROOT / rel).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError:
        errors.append(f"{label}: path escapes the plugin root: {rel!r}")
        return None
    if not path.exists():
        errors.append(f"{label}: missing {rel}")
        return None
    return path


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip("\"'")
    return fields


def check_named_manifest(data: dict, label: str, errors: list[str]) -> str:
    name = str(data.get("name", ""))
    version = str(data.get("version", ""))
    require(bool(NAME_RE.match(name)), f"{label}: name must be lowercase kebab-case", errors)
    require(bool(SEMVER_RE.match(version)), f"{label}: version must be MAJOR.MINOR.PATCH", errors)
    require(bool(str(data.get("description", "")).strip()), f"{label}: description is required", errors)
    return version


def main() -> int:
    errors: list[str] = []
    grok = load_json(ROOT / ".cursor-plugin" / "plugin.json")
    agent = load_json(ROOT / "plugin.json")
    market = load_json(ROOT / ".cursor-plugin" / "marketplace.json")

    grok_version = check_named_manifest(grok, ".cursor-plugin/plugin.json", errors)
    agent_version = check_named_manifest(agent, "plugin.json", errors)
    claude = load_json(ROOT / ".claude-plugin" / "plugin.json")
    claude_version = check_named_manifest(claude, ".claude-plugin/plugin.json", errors)
    require(grok.get("name") == agent.get("name") == claude.get("name"), "plugin names must match across manifests", errors)
    require(grok_version == agent_version == claude_version, "plugin versions must match across manifests", errors)
    require(
        agent.get("$schema") == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        "plugin.json: missing Agent Plugins schema id",
        errors,
    )

    logo = grok.get("logo")
    if isinstance(logo, str):
        check_rel_path(logo, errors, "logo")
    for key in ("skills", "rules", "commands"):
        value = grok.get(key)
        if isinstance(value, str):
            check_rel_path(value, errors, key)

    skills_dir = ROOT / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md"))
    require(bool(skill_files), "skills/: expected at least one SKILL.md", errors)
    for skill in skill_files:
        meta = frontmatter(skill)
        rel = skill.relative_to(ROOT)
        require(bool(meta.get("name")), f"{rel}: missing name frontmatter", errors)
        require(bool(meta.get("description")), f"{rel}: missing description frontmatter", errors)

    for rule in sorted((ROOT / "rules").glob("*.mdc")):
        meta = frontmatter(rule)
        rel = rule.relative_to(ROOT)
        require(bool(meta.get("description")), f"{rel}: missing description frontmatter", errors)
        require("alwaysApply" in meta, f"{rel}: missing alwaysApply frontmatter", errors)

    for command in sorted((ROOT / "commands").glob("*.md")):
        meta = frontmatter(command)
        rel = command.relative_to(ROOT)
        require(bool(meta.get("name")), f"{rel}: missing name frontmatter", errors)
        require(bool(meta.get("description")), f"{rel}: missing description frontmatter", errors)

    for folder, listing in ((".cursor-plugin", market), (".claude-plugin", load_json(ROOT / ".claude-plugin" / "marketplace.json"))):
        label = f"{folder}/marketplace.json"
        plugins = listing.get("plugins")
        entry = plugins[0] if isinstance(plugins, list) and plugins else None
        if not isinstance(entry, dict):
            errors.append(f"{label}: plugins must be a non-empty list of objects")
            continue
        require(entry.get("name") == grok.get("name"), f"{label}: plugin name mismatch", errors)
        require(entry.get("version") == grok_version, f"{label}: plugin version mismatch", errors)
        require(entry.get("source") in {".", "./"}, f"{label}: the source must be this repository", errors)
        require(listing.get("metadata", {}).get("version") == grok_version, f"{label}: metadata.version mismatch", errors)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    require("Grok Bot plugin" in readme, "README.md must identify the Grok Bot plugin", errors)
    require(".cursor-plugin/plugin.json" in readme, "README.md must point to the plugin manifest", errors)

    if errors:
        print("Plugin validation failed:")
        for item in errors:
            print(f"  - {item}")
        return 1
    print(f"Plugin OK: {grok['name']} {grok_version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
