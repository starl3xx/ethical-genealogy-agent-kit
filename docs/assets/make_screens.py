"""Draw the kit's product pictures by running the real tools (light and dark).

Usage:
  python3 docs/assets/make_screens.py guardrails            [--out DIR] [--png]
  python3 docs/assets/make_screens.py review-sheet SCAN.jpg [--out DIR] [--png]

`guardrails` runs tools/coord.py in a throwaway Git repository and draws what it
printed. `review-sheet` does the same with tools/handwriting_queue.py. Nothing on
the pictures is typed by hand, so run this again after a change to either tool.
`--png` also writes PNG files, for places that do not take WebP.

SCAN is the 1860 census page that lists Abraham Lincoln's household, published by
the U.S. National Archives (public domain):

  curl -LO https://www.archives.gov/files/research/census/presidents/images/lincoln-1860.pdf
  pdfimages -all lincoln-1860.pdf page        # writes page-000.jpg

Needs Google Chrome or Chromium and `cwebp`. The review sheet also needs Pillow or
ImageMagick for its crops.
"""
import argparse
import html
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "tools"
CHROME = next((c for c in (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "",
) if c and Path(c).exists()), None)

# Line 22 of the page. Historians write this boy's surname both ways.
REVIEW_ITEM = [
    "add", "US1860", "scans/1860-census-springfield-il.jpg",
    "--line", "Phillip [Dinkel|Dinkell], 14, male, born Ills",
    "--box", "485,1450,140,56",
    "--note", "Line 22: a boy who lived with Abraham and Mary Lincoln in 1860."]

GUARDRAILS = [
    ("Two agents, one boy: the second agent gets a warning", [
        ["claim", "Dinkel family, Springfield 1860", "--people", "US1860-22", "--who", "claude"],
        ["claim", "Lincoln household, 1860 census", "--people", "US1860-21,US1860-22", "--who", "codex"]]),
    ("Source numbers never collide", [
        ["reserve", "US", "3", "--who", "gemini", "--note", "1850 census pages"],
        ["reserve", "US", "2", "--who", "grok", "--note", "city directory, 1860"]]),
    ("“Not found” needs proof that the search works", [
        ["log", "search", "Marriage index", "Sangamon County", "Dinkel", "--result", "none"]]),
    ("FamilySearch stays with a person", [
        ["turn", "run", "familysearch.org", "--", "curl", "https://www.familysearch.org/"]]),
]

TERMINAL = """<!doctype html><meta charset="utf-8"><style>
:root {{ color-scheme: light; --bg:#f6f5ef; --card:#fffefb; --ink:#14342d; --muted:#52625a; --line:#dbdacd; --bad:#a1300f; --warn:#7a4a0d; --good:#1e6f5c; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#111816; --card:#18221f; --ink:#eee9dc; --muted:#9aa8a0; --line:#2a3a35; --bad:#ff9d7d; --warn:#f3c485; --good:#7fd1b9; }} }}
* {{ box-sizing: border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--ink); font:400 14.5px/1.55 ui-monospace, SFMono-Regular, Menlo, monospace; }}
.win {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:6px 24px 20px; }}
h2 {{ margin:18px 0 6px; font:500 19px/1.3 "Iowan Old Style", Georgia, serif; }}
p {{ margin:0; padding-left:1.4em; text-indent:-1.4em; overflow-wrap:anywhere; }}
.cmd {{ color:var(--muted); }} .bad {{ color:var(--bad); font-weight:600; }} .warn {{ color:var(--warn); font-weight:600; }} .good {{ color:var(--good); }}
</style><div class="win">{body}</div>"""


def shoot(page: str, name: str, size: tuple[int, int], out: Path, png: bool) -> None:
    for theme in ("light", "dark"):
        with tempfile.TemporaryDirectory() as tmp:
            # Chrome has no flag for the color scheme, so rewrite the media query.
            src, shot = Path(tmp) / "page.html", Path(tmp) / "shot.png"
            src.write_text(page.replace("(prefers-color-scheme: dark)", "all" if theme == "dark" else "not all")
                           .replace("color-scheme: light dark", f"color-scheme: {theme}"), encoding="utf-8")
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                            f"--window-size={size[0]},{size[1]}", f"--screenshot={shot}", src.as_uri()],
                           check=True, stderr=subprocess.DEVNULL)
            target = out / f"{name}-{theme}"
            subprocess.run(["cwebp", "-quiet", "-q", "84", "-m", "6", "-metadata", "none", str(shot),
                            "-o", str(target.with_suffix(".webp"))], check=True)
            if png:
                shutil.copy(shot, target.with_suffix(".png"))


def guardrails(root: Path) -> str:
    shutil.copytree(TOOLS, root / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run(["git", "init", "-q", "-b", "research/dinkel", "."], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=demo", "-c", "user.email=demo@example.com",
                    "commit", "-q", "--allow-empty", "-m", "demo"], cwd=root, check=True)
    env = {k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"} | {"PYTHONUNBUFFERED": "1"}
    parts = []
    for title, commands in GUARDRAILS:
        parts.append(f"<h2>{html.escape(title)}</h2>")
        for args in commands:
            r = subprocess.run([sys.executable, "tools/coord.py", *args], cwd=root, env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            parts.append(f'<p class="cmd">$ coord.py {html.escape(shlex.join(args))}</p>')
            for line in r.stdout.strip().splitlines():
                tone = "bad" if r.returncode else "warn" if line.startswith("WARNING") else "good"
                parts.append(f'<p class="{tone}">{html.escape(line)}</p>')
    return TERMINAL.format(body="".join(parts))


def review_sheet(root: Path, scan: str) -> str:
    (root / "scans").mkdir()
    shutil.copy(scan, root / "scans" / "1860-census-springfield-il.jpg")
    shutil.copy(TOOLS / "handwriting_queue.py", root)
    env = dict(os.environ, GENEALOGY_COORD_DIR=str(root / "coord"))
    for args in (REVIEW_ITEM, ["sheet", "--out", "sheet.html"]):
        subprocess.run([sys.executable, "handwriting_queue.py", *args], cwd=root, env=env, check=True, stdout=subprocess.DEVNULL)
    return (root / "sheet.html").read_text(encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("picture", choices=["guardrails", "review-sheet"])
    ap.add_argument("scan", nargs="?")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--png", action="store_true")
    args = ap.parse_args()
    if not CHROME:
        raise SystemExit("Google Chrome or Chromium not found")
    with tempfile.TemporaryDirectory() as tmp:
        if args.picture == "guardrails":
            page, size = guardrails(Path(tmp)), (960, 640)
        elif args.scan:
            page, size = review_sheet(Path(tmp), args.scan), (960, 905)
        else:
            ap.error("review-sheet needs the SCAN file")
        if str(Path.home()) in page or tmp in page:
            raise SystemExit("A local path is on the page. Nothing was drawn.")
        shoot(page, args.picture, size, args.out.resolve(), args.png)


if __name__ == "__main__":
    main()
