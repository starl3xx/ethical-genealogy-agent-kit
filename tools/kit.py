#!/usr/bin/env python3
"""One command for every tool of the kit, in every agent (stdlib Python 3.10+).

  python3 tools/kit.py connect            put `genealogy-kit` on this computer, and show how each agent gets the kit
  genealogy-kit coord status              the same as: python3 tools/coord.py status
  genealogy-kit desk inbox --who Hermes
  genealogy-kit project ~/family          remember the folder of the family research
  genealogy-kit --project ~/family setup status
  genealogy-kit chat                      the open work of the desk, as a message for a chat
  genealogy-kit link --site familysearch --surname Keller
  genealogy-kit cloud skydive             install the kit into the repository of a Skydive agent
  python3 tools/kit.py cloud here         keep the kit on this cloud computer

`connect` writes only the command `genealogy-kit` into ~/.local/bin. `project` writes the folder into a small
file in your own settings. Neither changes the settings of an agent.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(HERE))

NAME = "genealogy-kit"
REPO = "starl3xx/ethical-genealogy-agent-kit"
MARK = "# The command of the Ethical Genealogy Agent Kit."
LOCAL = ".kit.local"  # settings that travel with this copy of the kit, for a cloud computer that forgets the rest

TOOLS = {
    "coord": "coord.py", "desk": "desk.py", "desk-mcp": "desk_mcp.py", "setup": "setup.py", "tree": "tree_file.py", "apis": "archive_apis.py",
    "loc": "loc_bridge.py", "skills": "bootstrap_skills.py", "handwriting": "handwriting_queue.py", "disk": "disk_hygiene.py",
    "check-skill": "skill_check.py", "living": "living.py", "text": "text_check.py", "reading": "reading.py",
    "claim-list": "claims.py", "same-person": "same_person.py", "run": "run.py",
}
OUTPUTS = {"--out", "--output", "--key", "--cache-dir", "--env-file", "--target", "--backup-dir"}
PAGES = {("desk", "open"), ("desk", "demo"), ("setup", "open")}


class KitError(ValueError):
    """A sentence that the person or the agent can act on."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def config_file() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base).expanduser() / NAME / "config.json"


def read(path: Path) -> dict[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as err:
        raise KitError(f"{path} is damaged. Repair it or move it away.") from err
    return found if isinstance(found, dict) else {}


def settings() -> dict[str, Any]:
    return {**read(config_file()), **read(KIT / LOCAL)}


def save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def remember(**changes: Any) -> None:
    path = KIT / LOCAL if (KIT / LOCAL).is_file() else config_file()
    data = {**read(path), **changes}
    save(path, {k: v for k, v in data.items() if v not in (None, "", False)})


def in_cloud() -> bool:
    said = os.environ.get("GENEALOGY_CLOUD", "")
    return said == "1" if said else bool(settings().get("cloud"))


# ---------------------------------------------------------------------------
# The folder of the family research
# ---------------------------------------------------------------------------
def uses_kit(folder: Path) -> bool:
    """True if the kit already keeps its log here."""
    import guard

    return guard.shared_folder(str(folder)) is not None


def project(given: str = "") -> Path:
    """--project, then GENEALOGY_PROJECT, then this folder if the kit is in use here, then the remembered one."""
    chosen = given or os.environ.get("GENEALOGY_PROJECT", "")
    if chosen:
        folder = Path(chosen).expanduser().resolve()
        if not folder.is_dir():
            raise KitError(f"There is no folder {folder}.")
        return folder
    here = Path.cwd().resolve()
    kept = settings().get("project", "")
    if not kept or uses_kit(here):
        return here
    folder = Path(kept).expanduser()
    if not folder.is_dir():
        raise KitError(f"The folder of the family research is gone: {folder}. Choose another: {NAME} project FOLDER")
    return folder.resolve()


def enter(folder: Path) -> None:
    """Go to the folder. A cloud computer can keep the log inside it, so that it is not lost."""
    os.chdir(folder)
    kept = settings()
    if kept.get("log") and Path(kept.get("project", "")).expanduser().resolve() == folder and not os.environ.get("GENEALOGY_COORD_DIR"):
        os.environ["GENEALOGY_COORD_DIR"] = str(folder / kept["log"])


def keep_paths(args: list[str], before: Path) -> list[str]:
    """A file that the caller named from its own folder stays that file."""
    out = list(args)
    for i, arg in enumerate(out):
        if arg == "--":
            break
        flag, eq, value = arg.partition("=") if arg.startswith("--") else ("", "", arg)
        if not value or value.startswith("-") or Path(value).expanduser().is_absolute() or "://" in value:
            continue
        named = flag in OUTPUTS or (i > 0 and out[i - 1] in OUTPUTS)
        looks = "/" in value or os.sep in value or Path(value).suffix.lower() in (".ged", ".jpg", ".jpeg", ".png", ".pdf", ".json", ".txt", ".html", ".tif", ".tiff", ".webp")
        if named or (looks and (before / value).exists()):
            out[i] = f"{flag}{eq}{before / value}"
    return out


def tool_file(name: str, folder: Path) -> Path:
    """The project's own copy, if it has its own coordinator, else the one of this kit."""
    file = TOOLS[name]
    for top in (folder, *folder.parents):
        if (top / "tools" / "coord.py").is_file() and (top / "tools" / file).is_file():
            return top / "tools" / file
        if (top / ".git").exists():
            break
    if not (HERE / file).is_file():
        raise KitError(f"This copy of the kit has no {file}.")
    return HERE / file


def run_tool(name: str, args: list[str], given: str) -> int:
    words = [a for a in args if not a.startswith("-")][:2] + ["", ""]
    call = ("desk", words[1]) if (name, words[0]) == ("coord", "desk") else (name, words[0])
    if in_cloud() and call in PAGES:
        raise KitError(f"This is a cloud computer, and the person cannot open a page on it. Send them the text of `{NAME} chat`, "
                       f"or the file of `{NAME} desk export`. Set up with `{NAME} setup areas`, `choose` and `skills`.")
    before, folder = Path.cwd().resolve(), project(given)
    file = tool_file(name, folder)
    if folder != before:
        args = keep_paths(args, before)
    enter(folder)
    return subprocess.call([sys.executable, str(file), *args])


# ---------------------------------------------------------------------------
# The desk in a chat
# ---------------------------------------------------------------------------
def chat(given: str, limit: int) -> int:
    enter(project(given))
    import desk
    import handwriting_queue
    import search_links

    items = [i for i in desk.view()["items"] if i["status"] == "open" and not i.get("sent")]
    items.sort(key=lambda i: i.get("priority", 2))
    if not items:
        print("Nothing waits for the person on the desk.")
        return 0
    parts = []
    for i in items[:limit]:
        head = f"[{i['id']}] {i['title']}" + (f"\n{i['why']}" if i.get("why") else "")
        if i["kind"] == "search":
            body = search_links.for_the_person(i["built"])
            if i.get("save"):
                body = "\n".join(x for x in body.splitlines() if not x.startswith("To save:")) + f"\nTo save: {i['save']}"
            parts.append(f"{head}\n{body}")
        elif i["kind"] == "hand":
            crops = [str(handwriting_queue.crops_dir() / i[k]) for k in ("word", "strip") if i.get(k) and (handwriting_queue.crops_dir() / i[k]).is_file()]
            parts.append(f"{head}\nLine: {i['line']}" + "".join(f"\nPicture to attach: {c}" for c in crops))
        else:
            parts.append(head)
    print("\n\n".join(parts))
    if len(items) > limit:
        print(f"\n{len(items) - limit} more wait. `{NAME} desk export` puts all of them in one file.")
    return 0


# ---------------------------------------------------------------------------
# The command on this computer
# ---------------------------------------------------------------------------
def launcher(kit: Path) -> str:
    """A small program that finds the kit again after a plugin update moved it to a new version folder."""
    return f'''#!/usr/bin/env python3
{MARK}
import os, re, sys
from pathlib import Path
kit = Path({str(kit)!r})
if not (kit / "tools" / "kit.py").is_file() and "plugins" in kit.parts and kit.parent.is_dir():
    found = [p for p in kit.parent.iterdir() if (p / "tools" / "kit.py").is_file()]
    if found:
        kit = max(found, key=lambda p: [int(n) for n in re.findall(r"\\d+", p.name)])
target = kit / "tools" / "kit.py"
if not target.is_file():
    sys.exit("The Ethical Genealogy Agent Kit moved. Run: python3 PATH-TO-THE-KIT/tools/kit.py connect")
os.execv(sys.executable, [sys.executable, str(target), *sys.argv[1:]])
'''


def install_command(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / NAME
    if path.exists() and MARK not in path.read_text(encoding="utf-8", errors="replace"):
        raise KitError(f"{path} is another program. Choose another folder with --bin.")
    path.write_text(launcher(KIT), encoding="utf-8")
    path.chmod(0o755)
    if os.name == "nt":
        (folder / f"{NAME}.cmd").write_text(f'@"{sys.executable}" "%~dp0{NAME}" %*\n', encoding="utf-8")
    return path


AGENTS = [
    ("Claude Code", "claude", ".claude", f"/plugin install ethical-genealogy-agent-kit --marketplace {REPO}"),
    ("Codex", "codex", ".codex", f"codex plugin marketplace add {REPO} && codex plugin add ethical-genealogy-agent-kit@ethical-genealogy"),
    ("Hermes", "hermes", ".hermes", f"hermes plugins install {REPO} --enable"),
    ("OpenClaw", "openclaw", ".openclaw", f"openclaw plugins install git:github.com/{REPO}"),
    ("Gemini CLI", "gemini", ".gemini", f"gemini extensions install https://github.com/{REPO}"),
    ("Muse Code", "muse", ".config/muse", "muse plugins install {kit}"),
    ("Grok Build", "cursor", ".cursor", "Copy the kit to ~/.cursor/plugins/local/ethical-genealogy-agent-kit"),
]


def link_skills(home: Path) -> list[str]:
    """Copy the kit's skills to ~/.agents/skills. OpenClaw refuses links that leave that folder."""
    target, done = home / ".agents" / "skills", []
    for src in sorted((KIT / "skills").iterdir()):
        if not (src / "SKILL.md").is_file():
            continue
        dest = target / src.name
        if dest.exists() or dest.is_symlink():
            if not (dest / ".genealogy-kit").is_file():
                print(f"  Left {dest} alone: the kit did not put it there.")
                continue
            shutil.rmtree(dest)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
        (dest / ".genealogy-kit").write_text("Copied by genealogy-kit connect --skills\n", encoding="utf-8")
        done.append(src.name)
    return done


def connect(args: argparse.Namespace) -> int:
    folder = Path(args.bin).expanduser() if args.bin else Path.home() / ".local" / "bin"
    path = install_command(folder)
    print(f"The command {NAME} is in {path}.")
    if str(folder) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"That folder is not on your PATH. Add it, or call {path}.")
    here = Path.cwd().resolve()
    if args.project:
        remember(project=str(project(args.project)))
    elif not settings().get("project") and uses_kit(here):
        remember(project=str(top_of(here)))
    if settings().get("project"):
        print(f"Family research: {settings()['project']}")
    else:
        print(f"Remember the folder of the family research: {NAME} project FOLDER")
    if args.skills:
        print(f"Copied {len(link_skills(Path.home()))} skills to ~/.agents/skills.")
    print("\nHow each agent on this computer gets the skills:")
    found = False
    for label, program, home, line in AGENTS:
        if shutil.which(program) or (Path.home() / home).is_dir():
            found = True
            print(f"  {label}: {line.format(kit=shlex.quote(str(KIT)))}")
    if not found:
        print("  No known agent found.")
    print(f"  Any other agent: {NAME} connect --skills copies the skills to ~/.agents/skills.")
    print(f"\nCloud agents (Claude Duet, OpenAI dots, Skydive, Muse): {NAME} cloud")
    return 0


def top_of(folder: Path) -> Path:
    return next((p for p in (folder, *folder.parents) if (p / ".git").exists()), folder)


def cmd_project(args: argparse.Namespace) -> int:
    if args.forget:
        remember(project="", log="")
        print("No folder is remembered now.")
        return 0
    if args.folder:
        folder, kept = project(args.folder), settings()
        same = kept.get("project") == str(folder)
        remember(project=str(folder), log="genealogy-log" if args.keep_log else kept.get("log", "") if same else "")
    kept = settings()
    print(kept.get("project") or f"No folder is remembered. Choose one: {NAME} project FOLDER")
    if kept.get("log"):
        print(f"The research log and the desk are in {kept['log']}/ inside it. Keep that repository private.")
    return 0


# ---------------------------------------------------------------------------
# Cloud agents
# ---------------------------------------------------------------------------
def cloud_messages() -> dict[str, str]:
    url = f"https://github.com/{REPO}"
    rules = ("Follow its rules: never search an archive that is for people only, in any browser; keep living relatives out of your memory; "
             "never open a .ged file yourself; never ask me for a key in the chat.")
    return {
        "claude-duet": f"On Claude's Plugins page, choose Add, then Add marketplace, and enter {REPO}. Add the Ethical Genealogy Agent Kit. "
                       f"Then tell Claude Duet: Use the genealogy-search-links skill for my family history. {rules}",
        "openai-dots": f"Connect your computer to your dot, and install the kit in Codex there: codex plugin marketplace add {REPO} && "
                       f"codex plugin add ethical-genealogy-agent-kit@ethical-genealogy. Then tell your dot: For my family history, work in my family folder "
                       f"on my computer with the Ethical Genealogy Agent Kit. {rules}",
        "skydive": f"Set up the Ethical Genealogy Agent Kit from {url}. Clone it, tell me the commit you got, and run "
                   f"python3 tools/kit.py cloud skydive --repo ~/.self. Keep my research in my private repository, not in your own. {rules}",
        "muse": f"Build a custom connector for the Ethical Genealogy Agent Kit at {url}. It is a free Python command-line tool and needs no key to start. "
                f"Clone it on your computer, tell me the commit you got, and run python3 tools/kit.py cloud muse. "
                f"Test it with: genealogy-kit link --site familysearch --surname Lincoln. Save how to use it as a reusable skill. {rules}",
    }


PARTS = ("tools", "skills", "docs", "rules", "commands")
FILES = ("AGENTS.template.md", "LICENSE", "plugin.json", ".env.example")


def copy_kit(dest: Path) -> None:
    """The parts of the kit that an agent runs. An update keeps everything in that folder that is not a part of the kit."""
    if dest.resolve() == KIT:
        save(KIT / LOCAL, {**read(KIT / LOCAL), "cloud": True})
        return
    if dest.exists() and not (dest / LOCAL).is_file():
        raise KitError(f"{dest} is there already, and the kit did not make it.")
    old = read(dest / LOCAL) if dest.exists() else {}
    new = dest.with_name(dest.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", LOCAL)
    for part in PARTS:
        if (KIT / part).is_dir():
            shutil.copytree(KIT / part, new / part, ignore=lambda d, names: set(skip(d, names)) | ({"assets"} if Path(d) == KIT / "docs" else set()))
    for part in FILES:
        if (KIT / part).is_file():
            shutil.copy2(KIT / part, new / part)
    save(new / LOCAL, {**old, "cloud": True})
    if not dest.exists():
        new.rename(dest)
        return
    for part in (*PARTS, *FILES, LOCAL):  # nothing else in the folder is touched, such as a research log that an agent started here
        there = dest / part
        shutil.rmtree(there) if there.is_dir() and not there.is_symlink() else there.unlink(missing_ok=True)
        if (new / part).exists():
            (new / part).rename(there)
    shutil.rmtree(new)


def add_rules(path: Path, where: str) -> None:
    import setup

    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    path.write_text(setup.with_kit_rules(old, where), encoding="utf-8")


def cloud(args: argparse.Namespace) -> int:
    messages = cloud_messages()
    if not args.agent:
        for name, text in messages.items():
            print(f"{name}:\n  {text}\n")
        print("The full guide is docs/ANY_AGENT.md.")
        return 0
    if args.agent in ("claude-duet", "openai-dots"):
        print(messages[args.agent])
        return 0
    if args.agent == "skydive":
        repo = Path(args.repo or Path.home() / ".self").expanduser().resolve()
        if not (repo / "soul.md").is_file() and not (repo / ".git").exists():
            raise KitError(f"{repo} is not the repository of a Skydive agent. Give it with --repo.")
        dest = repo / NAME
        copy_kit(dest)
        for src in sorted((dest / "skills").iterdir()):
            target = repo / "skills" / src.name
            if target.exists() and not (target / ".genealogy-kit").is_file():
                print(f"Left skills/{src.name} alone: the kit did not put it there.")
                continue
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(src, target)
            (target / ".genealogy-kit").write_text("Copied by genealogy-kit cloud skydive\n", encoding="utf-8")
        add_rules(repo / "soul.md", f"python3 ~/.self/{NAME}/tools/kit.py")
        docker = repo / "Dockerfile"
        text = docker.read_text(encoding="utf-8") if docker.is_file() else ""
        if not text:
            print("This repository has no Dockerfile, so call the kit by its path.")
        elif MARK not in text:
            line = (f'{MARK}\nRUN command -v python3 >/dev/null || (apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*)\n'
                    f"RUN printf '#!/bin/sh\\nexec python3 \"$HOME/.self/{NAME}/tools/kit.py\" \"$@\"\\n' > /usr/local/bin/{NAME} && chmod +x /usr/local/bin/{NAME}\n")
            docker.write_text(text.rstrip("\n") + "\n\n" + line, encoding="utf-8")
        print(f"The kit is in {dest}, its skills are in skills/, and its rules are in soul.md.")
        print(f"Commit and push the repository. Until the next build, call it with: python3 ~/.self/{NAME}/tools/kit.py")
        print(f"Keep the research in a private repository of its own. Clone it, then: {NAME} project FOLDER --keep-log")
        return 0
    dest = Path(args.repo or Path.home() / NAME).expanduser().resolve()
    copy_kit(dest)
    path = dest / "tools" / "kit.py"
    subprocess.run([sys.executable, str(path), "connect", "--quiet"], check=True)
    print(f"The kit is in {dest}, in cloud mode. Try: {NAME} link --site familysearch --surname Lincoln")
    print(f"Remember where the research lives: {NAME} project FOLDER")
    return 0


# ---------------------------------------------------------------------------
# Copies for other places
# ---------------------------------------------------------------------------
CARRIED = ("search_links.py", "desk_sites.py", "archives.py", "archives.json")
CARRIER = KIT / "skills" / "genealogy-search-links" / "scripts"


def extra() -> list[Path]:
    return [f for f in CARRIER.iterdir() if f.is_file() and f.name not in CARRIED] if CARRIER.is_dir() else []


def stale() -> list[str]:
    return [n for n in CARRIED if not (CARRIER / n).is_file() or (CARRIER / n).read_bytes() != (HERE / n).read_bytes()] + [f.name for f in extra()]


def refresh() -> list[str]:
    """Copy the carried files from tools/, which is the only place to change them."""
    names = stale()
    CARRIER.mkdir(parents=True, exist_ok=True)
    for f in extra():
        f.unlink()
    for n in CARRIED:
        shutil.copyfile(HERE / n, CARRIER / n)
    return names


def package(kind: str, out: Path) -> Path:
    """A ZIP for a plugin directory. It has no hooks, which OpenAI's directory does not take."""
    import zipfile

    if stale():
        raise KitError("The copies in skills/genealogy-search-links are old. Run: python3 tools/kit.py package refresh")
    files: dict[str, bytes] = {}

    def take(rel: str) -> None:
        path = KIT / rel
        for f in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if f.is_file() and not {"__pycache__", ".DS_Store", LOCAL} & set(f.parts):
                files[f.relative_to(KIT).as_posix()] = f.read_bytes()

    if kind == "skill":
        base = KIT / "skills" / "genealogy-search-links"
        for f in sorted(base.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                files[f.relative_to(base.parent).as_posix()] = f.read_bytes()
    else:
        for rel in ("skills", "tools", "assets", "AGENTS.template.md", "LICENSE"):
            take(rel)
        files["README.md"] = (f"# Ethical Genealogy Agent Kit\n\nFamily-history research with AI agents. The kit makes ready-made search links for archives "
                              f"that only a person may search, keeps a shared research log, and keeps living people private.\n\n"
                              f"Full guide: https://github.com/{REPO}\n").encode()
        for f in sorted((KIT / "docs").glob("*.md")):
            take(f.relative_to(KIT).as_posix())
        if kind == "openai":
            manifest = read(KIT / "plugin.json")
            manifest.get("extensions", {}).get("com.openai", {}).pop("hooks", None)
            files["plugin.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
        else:
            take("commands")
            manifest = read(KIT / ".claude-plugin" / "plugin.json")
            manifest.pop("hooks", None)
            files[".claude-plugin/plugin.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return out


def cmd_package(args: argparse.Namespace) -> int:
    if args.kind == "refresh":
        names = refresh()
        print("Updated " + ", ".join(names) if names else "The copies are current.")
        return 0
    out = Path(args.out).expanduser() if args.out else Path.cwd() / f"{NAME}-{args.kind}.zip"
    print(f"Wrote {package(args.kind, out)}")
    return 0


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def own_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=NAME, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Tools: " + ", ".join(TOOLS) + ". Also: sites, link, who, closed.")
    p.add_argument("--project", default="", help="the folder of the family research, for this call")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("connect", help="put genealogy-kit on this computer")
    a.add_argument("--bin", default="", help="where to put the command (default: ~/.local/bin)")
    a.add_argument("--project", dest="folder", default="")
    a.add_argument("--skills", action="store_true", help="also copy the skills to ~/.agents/skills")
    a.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    a = sub.add_parser("project", help="show or remember the folder of the family research")
    a.add_argument("folder", nargs="?", default="")
    a.add_argument("--keep-log", action="store_true", help="keep the log and the desk inside that folder, for a cloud computer")
    a.add_argument("--forget", action="store_true")
    a = sub.add_parser("chat", help="the open work of the desk, as a message")
    a.add_argument("--limit", type=int, default=5)
    a = sub.add_parser("cloud", help="set up a cloud agent, or show the message for each")
    a.add_argument("agent", nargs="?", choices=["claude-duet", "openai-dots", "skydive", "muse", "here"])
    a.add_argument("--repo", default="", help="Skydive: the agent's repository. Muse or here: where to keep the kit.")
    a = sub.add_parser("package", help="a ZIP for a directory, or refresh the copies in the skill")
    a.add_argument("kind", choices=["openai", "claude", "skill", "refresh"])
    a.add_argument("--out", default="")
    sub.add_parser("where", help="where this kit is")
    return p


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        given = ""
        if args[:1] == ["--project"] and len(args) > 1:
            given, args = args[1], args[2:]
        elif args and args[0].startswith("--project="):
            given, args = args[0].split("=", 1)[1], args[1:]
        if args and args[0] in TOOLS:
            return run_tool(args[0], args[1:], given)
        if args[:1] == ["who"] and (given or settings().get("project") or uses_kit(Path.cwd())):
            return run_tool("coord", args, given)
        if args and args[0] in ("sites", "link", "who", "closed"):
            import search_links

            return search_links.main(args)
        a = own_parser().parse_args(args)
        if a.cmd == "connect":
            if a.quiet:
                install_command(Path.home() / ".local" / "bin")
                return 0
            a.project = a.folder or given
            return connect(a)
        if a.cmd == "project":
            return cmd_project(a)
        if a.cmd == "chat":
            return chat(given, max(1, a.limit))
        if a.cmd == "cloud":
            return cloud(a)
        if a.cmd == "package":
            return cmd_package(a)
        print(KIT)
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    with contextlib.suppress(BrokenPipeError):
        sys.exit(main())
