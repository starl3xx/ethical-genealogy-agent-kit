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
SECRET_LIKE = re.compile(r"(?:api[_-]?key|token|secret|password)\s*[=:]\s*[\"'][A-Za-z0-9+/=_-]{20,}", re.I)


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

    gemini = load_json(ROOT / "gemini-extension.json")
    require(check_named_manifest(gemini, "gemini-extension.json", errors) == grok_version, "gemini-extension.json: version mismatch", errors)
    require(gemini.get("name") == grok.get("name"), "gemini-extension.json: name mismatch", errors)
    check_rel_path(str(gemini.get("contextFileName", "")), errors, "gemini-extension.json contextFileName")
    openai = agent.get("extensions", {}).get("com.openai", {})
    face = openai.get("interface", {})
    for key, most in (("displayName", 30), ("shortDescription", 30), ("longDescription", 4000), ("developerName", 80), ("category", 80)):
        require(0 < len(str(face.get(key, ""))) <= most, f"plugin.json: com.openai interface.{key} needs 1 to {most} characters", errors)
    prompts = face.get("defaultPrompt", [])
    require(len(prompts) <= 3 and all(len(x) <= 128 for x in prompts), "plugin.json: at most three defaultPrompt of 128 characters", errors)
    for label, rel in (("logo", face.get("logo")), ("composerIcon", face.get("composerIcon")), ("hooks", openai.get("hooks")), ("onboardingSkill", openai.get("onboardingSkill"))):
        check_rel_path(str(rel or ""), errors, f"com.openai {label}")
    codex = load_json(ROOT / ".agents" / "plugins" / "marketplace.json").get("plugins") or [{}]
    require(codex[0].get("name") == grok.get("name") and codex[0].get("source", {}).get("path") == "./", ".agents/plugins/marketplace.json must list this plugin", errors)
    require(not (ROOT / "bin").exists(), "a top-level bin/ folder stops Claude on the web from installing the plugin", errors)
    require(not (ROOT / "hooks").exists(), "keep hooks in .claude-plugin/, so that no other agent loads them by surprise", errors)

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
        require(meta.get("name") == skill.parent.name, f"{rel}: name must match its folder", errors)
        require(len(meta.get("description", "")) < 160 and meta.get("description") != ">-", f"{rel}: description must be one line under 160 characters", errors)
        require(": " not in meta.get("description", "") and " #" not in meta.get("description", ""), f"{rel}: description may not hold ': ' or ' #'", errors)
        require(not re.search(r"\]\(\.\./", skill.read_text(encoding="utf-8")), f"{rel}: links must stay inside the skill", errors)

    for file in sorted(skills_dir.rglob("*")):
        if file.is_file() and file.suffix in (".md", ".py", ".json", ".txt", ".sh"):
            for number, line in enumerate(file.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if SECRET_LIKE.search(line):
                    errors.append(f"{file.relative_to(ROOT)}:{number}: Hermes reads this as a leaked key. Write the placeholder as <your key>.")

    import kit

    for name in kit.stale():
        errors.append(f"skills/genealogy-search-links/scripts/{name} is old. Run: python3 tools/kit.py package refresh")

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
