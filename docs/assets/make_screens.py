"""Draw the kit's product pictures by running the real tools (light and dark).

Usage:
  python3 docs/assets/make_screens.py guardrails            [--out DIR] [--png]
  python3 docs/assets/make_screens.py review-sheet SCAN.jpg [--out DIR] [--png]
  python3 docs/assets/make_screens.py ui                    [--out DIR] [--png]
  python3 docs/assets/make_screens.py desk                  [--out DIR] [--png]
  python3 docs/assets/make_screens.py tree-copy             [--out DIR] [--png]
  python3 docs/assets/make_screens.py tree-pictures         [--out DIR] [--png]

`guardrails` runs tools/coord.py in a throwaway Git repository and draws what it
printed. `review-sheet` does the same with tools/handwriting_queue.py. `ui` draws
four pictures with the modules and the public examples of ui/. `desk` draws the
desk and the setup page with the made-up work of the demo, and the desk in each of
its color themes. `tree-copy` lets tools/tree_file.py copy a made-up tree and draws both
files (it gets the pinned program for tree files from GitHub first). `tree-pictures` makes
such a copy of the invented family of ui/ and lets the skill genealogy-research draw it:
the page of one person, the poster and the fan (it gets the pinned skill from GitHub
first). Nothing on the pictures is typed by hand, so run this again after a change to one
of them.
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
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1] / "tools"
UI = HERE.parents[1] / "ui"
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
    ("One register says who may search more than 200 archives", [
        ["who", "digitalarkivet.no"], ["who", "archive.org"]]),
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

# A made-up family for the picture of the copy.
TREE = """0 HEAD
1 CHAR UTF-8
0 @P91@ INDI
1 NAME Anders /Solheim/
1 SEX M
1 BIRT
2 DATE 1878
1 DEAT
2 DATE 4 MAY 1951
1 NOTE Farmer. Came to Wisconsin in 1902.
1 FAMS @P81@
0 @P92@ INDI
1 NAME Karen /Moen/
1 SEX F
1 BIRT
2 DATE 1884
1 DEAT
2 DATE 2 FEB 1960
1 NOTE Photo from Ingrid Solheim.
1 FAMS @P81@
0 @P93@ INDI
1 NAME Olav /Solheim/
1 SEX M
1 BIRT
2 DATE 1926
1 DEAT
2 DATE ABT 1995
1 FAMC @P81@
1 FAMS @P82@
0 @P94@ INDI
1 NAME Ingrid /Solheim/
1 SEX F
1 BIRT
2 DATE 3 MAR 1985
2 PLAC Madison, Wisconsin
1 NOTE Lives in Oslo.
1 FAMC @P82@
0 @P81@ FAM
1 HUSB @P91@
1 WIFE @P92@
1 CHIL @P93@
0 @P82@ FAM
1 HUSB @P93@
1 CHIL @P94@
0 TRLR
"""
TREE_PAGE = """<style>
.two {{ display:grid; grid-template-columns:1fr 1fr; gap:22px; margin-bottom:22px; }} .two h2 {{ margin:16px 0 14px; }} .two h2 small {{ color:var(--muted); font-size:15px; }}
.tree {{ display:grid; grid-template-columns:1fr 1fr; gap:26px 14px; font:400 14px/1.4 ui-sans-serif, system-ui, sans-serif; }}
.who {{ position:relative; min-height:88px; padding:10px 13px; border:1px solid var(--line); border-radius:11px; background:var(--bg); }} .who b {{ display:block; font:500 17px/1.25 "Iowan Old Style", Georgia, serif; }}
.who span {{ color:var(--muted); display:block; }} .one {{ grid-column:1 / 3; justify-self:center; width:calc(50% - 7px); }}
.one::before {{ content:""; position:absolute; left:50%; top:-27px; height:26px; border-left:1.5px solid var(--line); }}
.gone {{ border:1.5px dashed var(--good); background:none; display:grid; place-content:center; text-align:center; }} .gone b {{ color:var(--good); }}
.said p {{ font-size:13.5px; margin:5px 0; }}
</style><div class="two">{both}</div><div class="win said">{said}</div>"""

# Four pictures of the UI engine. Each one is a page of a few lines, as in ui/README.md.
UI_PAGE = """<!doctype html><html data-theme="THEME"><meta charset="utf-8">
<link rel="stylesheet" href="core/theme.css"><link rel="stylesheet" href="core/wipe.css"><link rel="stylesheet" href="medallions/medallions.css">
<link rel="stylesheet" href="fan/fan.css"><link rel="stylesheet" href="maps/map.css"><link rel="stylesheet" href="routes/routes.css"><link rel="stylesheet" href="scans/scan.css">
<style>body {{ margin:0; background:var(--kit-paper); }} #it {{ box-sizing:border-box; width:100vw; height:100vh; }} svg#it {{ padding:14px 22px; }} .kit-map-tools {{ display:none; }}</style>
{element}<img src="/hold" alt="" hidden><script type="module">
import {{ load }} from "./core/dom.js"; const it = document.getElementById("it");
{script}
await new Promise(done => setTimeout(done, 400)); fetch("/ready");</script>"""
UI_MAP = """import { PlaceMap } from "./maps/map.js"; import { Journey } from "./routes/routes.js"; import { Sheet } from "./overlays/sheets.js"; import { Wipe } from "./core/wipe.js";
const [world, { routes }, sheet] = await Promise.all(["maps/world.json", "sample/lincoln.json", "overlays/sheets/colton-1860.json"].map(load));
const map = new PlaceMap(it, { world }); new Journey(map, routes.find(r => r.id === "train")).go(null);
const old = new Sheet(map, sheet, "overlays/sheets/colton-1860.webp", { strength: .95 }); new Wipe(it, { left: "1860", right: "Today", at: .727, onMove: split => old.set({ split }) }); await old.ready;"""
UI_PICTURES = {
    "ui-fan": ("<svg id=it></svg>", """import { Family } from "./core/family.js"; import { Fan } from "./fan/fan.js"; import { colorMode } from "./fan/colors.js";
const family = new Family(await load("sample/family.json")), fan = new Fan(it, family); fan.draw(1); fan.recolor(colorMode("line", family).fill);"""),
    "ui-old-map": ("<div id=it></div>", UI_MAP),
    "ui-scan": ("<div id=it></div>", """import { Journey } from "./routes/routes.js"; import { Scan } from "./scans/scan.js";
const town = await load("scans/pictures/springfield-1867.json"), scan = new Scan(it, { picture: { address: "scans/pictures/springfield-1867.webp" }, size: town.size });
new Journey(scan, { stops: scan.spots(town.stops) }, { most: 380 }).go(null); await scan.ready;"""),
    "ui-then-now": ("<div id=it></div>", """import { Scan } from "./scans/scan.js"; const { size, places } = await load("scans/pictures/springfield-blocks.json");
const scan = new Scan(it, { picture: { address: "scans/pictures/springfield-1890.webp", name: "1890" }, other: { address: "scans/pictures/springfield-2019.webp", name: "2019" }, size, at: .55 });
scan.setPlaces(scan.spots(places)); scan.fit([-1.12, -.55, .75, .76], { pad: 0, ms: 0 }); await scan.ready;"""),
}


def shoot_ui(name: str, out: Path, png: bool) -> None:
    """The modules need a web server. This one answers only this computer, and only for a moment.
    Chrome takes the picture when everything is loaded, so /hold waits until the page says /ready."""
    element, script = UI_PICTURES[name]
    page = UI_PAGE.format(element=element, script=script)
    ready = threading.Event()

    class Pages(SimpleHTTPRequestHandler):
        def do_GET(self):
            theme = {"/light": "light", "/dark": "dark"}.get(self.path)
            if self.path in ("/hold", "/ready"):
                ready.wait(20) if self.path == "/hold" else ready.set()
                return self.send_error(404)
            if not theme:
                return super().do_GET()
            data = page.replace("THEME", theme).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        request_queue_size = 64  # a page asks for many small files at once

    with Server(("127.0.0.1", 0), lambda *a: Pages(*a, directory=str(UI))) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for theme in ("light", "dark"):
            ready.clear()
            picture(f"http://127.0.0.1:{server.server_port}/{theme}", f"{name}-{theme}", (720, 500), out, png,
                    "--force-prefers-reduced-motion")
            if not ready.is_set():
                raise SystemExit(f"The page of {name} never got ready.")
        server.shutdown()


def picture(address: str, name: str, size: tuple[int, int], out: Path, png: bool, *flags: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        shot, target = Path(tmp) / "shot.png", out / name
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2", *flags,
                        f"--window-size={size[0]},{size[1]}", f"--screenshot={shot}", address],
                       check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["cwebp", "-quiet", "-q", "84", "-m", "6", "-metadata", "none", str(shot),
                        "-o", str(target.with_suffix(".webp"))], check=True)
        if png:
            shutil.copy(shot, target.with_suffix(".png"))


def shoot(page: str, name: str, size: tuple[int, int], out: Path, png: bool) -> None:
    for theme in ("light", "dark"):
        with tempfile.TemporaryDirectory() as tmp:
            # Chrome has no flag for the color scheme, so rewrite the media query.
            src = Path(tmp) / "page.html"
            src.write_text(page.replace("(prefers-color-scheme: dark)", "all" if theme == "dark" else "not all")
                           .replace("color-scheme: light dark", f"color-scheme: {theme}"), encoding="utf-8")
            picture(src.as_uri(), f"{name}-{theme}", size, out, png)


COLORS_PAGE = """<!doctype html><meta charset="utf-8"><style>
body {{ margin: 0; padding: 8px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px 16px; font: 600 15px/1.3 system-ui, sans-serif; color: #7d8a80; text-align: center; }}
figure {{ margin: 0; }} div {{ position: relative; margin-bottom: 7px; border-radius: 10px; overflow: hidden; box-shadow: 0 0 0 1px rgb(125 138 128 / .45); }}
img {{ display: block; width: 100%; }} img + img {{ position: absolute; inset: 0; clip-path: polygon(60% 0, 100% 0, 100% 100%, 40% 100%); }}
</style>{tiles}"""


def shoot_desk(root: Path, out: Path, png: bool) -> None:
    os.environ["GENEALOGY_COORD_DIR"], os.environ["DESK_DEMO"] = str(root), "1"
    sys.path.insert(0, str(TOOLS))
    import desk
    import desk_demo

    desk_demo.fill()
    the_key = desk.desk_key()  # made here, because several threads at once would each make their own

    def shoot_page(job: tuple[str, str, str, tuple[int, int], str, str, Path, bool]) -> None:
        name, page, mode, size, colors, css, folder, keep_png = job

        class Themed(desk.Desk):
            key = the_key

            def send(self, code: int, body: bytes, kind: str, **extra: str) -> None:
                body = body.replace(b'<html lang="en">', f'<html lang="en" data-mode="{mode}" data-colors="{colors}">'.encode())
                super().send(code, body.replace(b"</style>", css.encode() + b"</style>", 1), kind, **extra)

        with desk.DeskServer(("127.0.0.1", 0), Themed) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            picture(f"http://127.0.0.1:{server.server_port}/?open={desk.ticket()}#/{page}", f"{name}-{mode}", size, folder, keep_png, "--force-prefers-reduced-motion")
            server.shutdown()

    # Chrome draws nothing on a page that has scrolled, so the picture of the keys leaves out the steps above them.
    no_note, keys_only = "#main .cards > .notice { display: none }", "#s-places, #s-skills, #s-open { display: none }"
    pages = (("desk-searches", "searches/S002", (1080, 940), ""), ("desk-handwriting", "handwriting/U001", (1080, 900), ""),
             ("setup-places", "setup", (1080, 900), no_note), ("setup-keys", "setup", (1080, 900), no_note + keys_only))
    names = dict(re.findall(r'"?([\w-]+)"?: "([^"]+)"', re.search(r"const COLORS = \{(.*?)\};", desk.PAGE.read_text(encoding="utf-8"))[1]))
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        jobs = [(name, page, mode, size, "archive", css, out, png) for name, page, size, css in pages for mode in ("light", "dark")]
        jobs += [(key, "searches/S002", mode, (900, 600), key, "", Path(tmp), True) for key in names for mode in ("light", "dark")]
        list(pool.map(shoot_page, jobs))
        tiles = "".join(f'<figure><div><img src="{key}-light.png"><img src="{key}-dark.png"></div>{html.escape(label)}</figure>' for key, label in names.items())
        (Path(tmp) / "all.html").write_text(COLORS_PAGE.format(tiles=tiles), encoding="utf-8")
        picture((Path(tmp) / "all.html").as_uri(), "desk-colors", (1080, 838), out, png, "--default-background-color=00000000")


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


def tree_copy(root: Path) -> str:
    """Both files, read from the disk, and what the tool said."""
    (root / "family.ged").write_text(TREE, encoding="utf-8")
    subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
    env = {k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"}
    subprocess.run([sys.executable, str(TOOLS / "tree_file.py"), "install"], cwd=root, env=env, check=True, stdout=subprocess.DEVNULL)
    command = ["copy", "family.ged", "--output", "cousin.ged"]
    said = subprocess.run([sys.executable, str(TOOLS / "tree_file.py"), *command], cwd=root, env=env, check=True, text=True, stdout=subprocess.PIPE).stdout

    def side(name: str, title: str) -> str:
        cards = []
        for number, record in enumerate(re.findall(r"^0 @\w+@ INDI\n(.*?)(?=^0 )", (root / name).read_text(encoding="utf-8"), re.M | re.S)):
            who = re.search(r"^1 NAME (.*)", record, re.M)[1].replace("/", "")
            dates = dict(re.findall(r"^1 (BIRT|DEAT)\n2 DATE (.*)", record, re.M))
            notes = [html.escape(n) for n in re.findall(r"^1 NOTE (.*)", record, re.M)]
            lines = ([f"{dates.get('BIRT', '?').title()} – {dates.get('DEAT', '').title()}"] if dates else []) + notes
            cards.append(f'<div class="who{" one" if number > 1 else ""}{"" if dates else " gone"}"><b>{html.escape(who)}</b>' + "".join(f"<span>{x}</span>" for x in lines) + "</div>")
        return f'<section class="win"><h2>{title} <small>{name}</small></h2><div class="tree">{"".join(cards)}</div></section>'

    lines = [f'<p class="cmd">$ tree_file.py {html.escape(shlex.join(command))}</p>'] + [f'<p class="good">{html.escape(x)}</p>' for x in said.strip().splitlines()]
    head = TERMINAL.partition('<div class="win">')[0].format()
    return head + TREE_PAGE.format(both=side("family.ged", "Your own file") + side("cousin.ged", "The copy to share"), said="".join(lines))


def tree_of_the_sample(family: dict) -> str:
    """The invented family of ui/sample/family.json as a tree file, with brothers, sisters and later people. Three may be living."""
    def date(said: str) -> str:
        day = re.match(r"(\d+) ([A-Z][a-z]{2})[a-z]* (\d{4})$", said)
        return f"{day[1]} {day[2].upper()} {day[3]}" if day else said.replace("about", "ABT")

    people, couples = {}, {}
    for p in family["people"]:
        n, events = p["n"], [(tag, p.get(key) or {}) for tag, key in (("BIRT", "born"), ("DEAT", "died"))]
        people[n] = (p["name"], "F" if n == 1 or n % 2 else "M", [(tag, date(e.get("date", "")), e.get("place", "")) for tag, e in events])
    for n in people:
        pair = [x if x in people else None for x in (2 * n, 2 * n + 1)]
        if any(pair):
            couples[n] = (pair, [n])
    later = [("Olav Solheim", "M", 1871, 1940, 2), ("Brita Solheim", "F", 1875, 1962, 2), ("Otto Weber", "M", 1876, 1949, 3), ("Rosa Weber", "F", 1880, 1969, 3),
             ("Nils Solheim", "M", 1899, 1972, 1), ("Ruth Solheim", "F", 1903, 1990, 1), ("Walter Lindqvist", "M", 1893, 1966, 0), ("Edith Lindqvist", "F", 1922, 2009, 0),
             ("Harold Lindqvist", "M", 1925, 1998, 0), ("June Abbott", "F", 1928, 0, 0), ("Karen Lindqvist", "F", 1953, 0, 0), ("Simon Lindqvist", "M", 1957, 0, 0)]
    for number, (name, sex, born, died, beside) in enumerate(later, 101):
        people[number] = (name, sex, [("BIRT", str(born), ""), ("DEAT", str(died or ""), "")])
        if beside:
            couples[beside][1].append(number)
    couples["Clara"], couples["Harold"] = ([107, 1], [108, 109]), ([109, 110], [111, 112])

    lines = ["0 HEAD", "1 NOTE An invented family. Nobody here lived.", "1 GEDC", "2 VERS 5.5.1", "2 FORM LINEAGE-LINKED", "1 CHAR UTF-8"]
    numbers = {key: f"@F{i}@" for i, key in enumerate(couples, 1)}
    for n, (name, sex, events) in people.items():
        given, last = name.rsplit(" ", 1)
        lines += [f"0 @P{n}@ INDI", f"1 NAME {given} /{last}/", f"1 SEX {sex}"]
        for tag, when, where in events:
            lines += [f"1 {tag}"] * bool(when or where) + [f"2 DATE {when}"] * bool(when) + [f"2 PLAC {where}"] * bool(where)
        lines += [f"1 FAMC {numbers[key]}" for key, (_, children) in couples.items() if n in children]
        lines += [f"1 FAMS {numbers[key]}" for key, (pair, _) in couples.items() if n in pair]
    for key, (pair, children) in couples.items():
        lines += [f"0 {numbers[key]} FAM"] + [f"1 {tag} @P{n}@" for tag, n in zip(("HUSB", "WIFE"), pair) if n] + [f"1 CHIL @P{n}@" for n in children]
        lines += ["1 MARR Y"] * all(pair)
    return "\n".join([*lines, "0 TRLR", ""])


def shoot_tree(root: Path, out: Path, png: bool) -> None:
    """The commands of the README, run on the invented family. The pages have no dark form."""
    family = tree_of_the_sample(json.loads((HERE.parents[1] / "ui" / "sample" / "family.json").read_text(encoding="utf-8")))
    (root / "family.ged").write_text(family, encoding="utf-8")
    subprocess.run(["git", "init", "-q", "."], cwd=root, check=True)
    env = {k: v for k, v in os.environ.items() if k != "GENEALOGY_COORD_DIR"}

    def run(*command: str) -> str:
        return subprocess.run([sys.executable, *command], cwd=root, env=env, check=True, text=True, stdout=subprocess.PIPE).stdout

    run(str(TOOLS / "bootstrap_skills.py"), "sync", "--source", "genealogy-research", "--target", str(root))
    run(str(TOOLS / "tree_file.py"), "install")
    run(str(TOOLS / "tree_file.py"), "copy", "family.ged", "--output", "share.ged")
    clara = json.loads(run(str(TOOLS / "tree_file.py"), "find", "share.ged", "Clara Solheim"))["matches"][0]["xref"]
    scripts = ".agents/skills/genealogy-research/scripts"
    run(f"{scripts}/family_tree.py", "share.ged", "-o", "poster.html")
    run(f"{scripts}/family_tree.py", "share.ged", "--person", clara, "--generations", "3", "-o", "person.html")
    run(f"{scripts}/ancestor_fan.py", "share.ged", "--person", clara, "-o", "fan.html")
    living = [name for name in ("June", "Abbott", "Karen", "Simon") if any(name in (root / f"{page}.html").read_text(encoding="utf-8") for page in ("poster", "person", "fan"))]
    if living:
        raise SystemExit(f"Somebody who may be living is on a page: {', '.join(living)}. Nothing was drawn.")
    for page, size in (("person", (1280, 1000)), ("poster", (1000, 1290)), ("fan", (1000, 1290))):
        picture((root / f"{page}.html").as_uri(), f"tree-{page}", size, out, png, "--virtual-time-budget=3000")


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
    ap.add_argument("picture", choices=["guardrails", "review-sheet", "ui", "desk", "tree-copy", "tree-pictures"])
    ap.add_argument("scan", nargs="?")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--png", action="store_true")
    args = ap.parse_args()
    if not CHROME:
        raise SystemExit("Google Chrome or Chromium not found")
    if args.picture == "ui":
        for name in UI_PICTURES:
            shoot_ui(name, args.out.resolve(), args.png)
        return
    with tempfile.TemporaryDirectory() as tmp:
        if args.picture == "desk":
            return shoot_desk(Path(tmp), args.out.resolve(), args.png)
        if args.picture == "tree-pictures":
            return shoot_tree(Path(tmp), args.out.resolve(), args.png)
        if args.picture == "guardrails":
            page, size = guardrails(Path(tmp)), (960, 964)
        elif args.picture == "tree-copy":
            page, size = tree_copy(Path(tmp)), (960, 690)
        elif args.scan:
            page, size = review_sheet(Path(tmp), args.scan), (960, 905)
        else:
            ap.error("review-sheet needs the SCAN file")
        if str(Path.home()) in page or tmp in page:
            raise SystemExit("A local path is on the page. Nothing was drawn.")
        shoot(page, args.picture, size, args.out.resolve(), args.png)


if __name__ == "__main__":
    main()
