#!/usr/bin/env python3
"""Make the outlines for the map from Natural Earth (public domain). Standard library only.

    python3 ui/maps/build_geography.py                      # world.json: land, lakes, borders, states
    python3 ui/maps/build_geography.py --counties IL IN KY  # counties/IL.json and so on, or: --counties all

The files come from one fixed release and are checked against the hashes below. They are kept in
.cache/natural-earth/, which Git ignores. Borders are today's borders, not the borders of the past.
"""

import argparse
import hashlib
import json
import math
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RELEASE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
HASHES = {
    "ne_10m_admin_2_counties": "9a80308d80eef51a0c1ade49aeb9ca877957a346f880e177a85527ef6cfdd1bb",
    "ne_110m_admin_0_countries": "6866c877d39cba9c357620878839b336d569f8c662d3cfab4cb1dbe2d39c977f",
    "ne_50m_admin_0_boundary_lines_land": "2faac4f6b34386f3d21b6e018cf151f241f00e5c936d44dd17d7d9bfb147fa48",
    "ne_50m_admin_1_states_provinces": "69a0e06e640b2d505858ae1cb63034e4677f3000b35a98e16312932b98c426b9",
    "ne_50m_admin_1_states_provinces_lines": "72cca93c850d412628a5da4bc5ebfe21ba4d376eb34611bde6b623ee73f0fdcf",
    "ne_50m_lakes": "d350b75978b26fe839b797c2c529b2fb8f47fb3983c03f4964e36d5df9378a52",
    "ne_50m_land": "e874b27a51d146452be360cafb3cc50c86001074a67d534113e6534682f9826b",
}


def fetch(name: str, cache: Path) -> list[dict]:
    path = cache / f"{name}.geojson"
    if not path.exists():
        print(f"Downloading {name}", file=sys.stderr)
        request = urllib.request.Request(f"{RELEASE}{name}.geojson", headers={"User-Agent": "ethical-genealogy-agent-kit"})
        with urllib.request.urlopen(request, timeout=120) as answer:
            data = answer.read()
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != HASHES[name]:
        path.unlink()
        raise SystemExit(f"{name}: the file is not the one this script was written for. It was removed. Run the script again.")
    return json.loads(data)["features"]


def lines_of(geometry: dict) -> list[list]:
    kind, parts = geometry["type"], geometry["coordinates"]
    return {"LineString": lambda: [parts], "MultiLineString": lambda: parts, "Polygon": lambda: parts,
            "MultiPolygon": lambda: [ring for polygon in parts for ring in polygon]}[kind]()


def simplify(line: list, tolerance: float) -> list:
    """Douglas-Peucker: drop the points that change the line by less than the tolerance."""
    keep, stack = {0, len(line) - 1}, [(0, len(line) - 1)]
    while stack:
        a, b = stack.pop()
        (x0, y0), (x1, y1) = line[a][:2], line[b][:2]
        dx, dy, far, at = x1 - x0, y1 - y0, tolerance, None
        size = math.hypot(dx, dy)
        for i in range(a + 1, b):
            x, y = line[i][0] - x0, line[i][1] - y0
            away = abs(dx * y - dy * x) / size if size else math.hypot(x, y)
            if away > far:
                far, at = away, i
        if at is not None:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [line[i] for i in sorted(keep)]


def pack(line: list, scale: int) -> list[int]:
    """Whole numbers: the first point, then the step to each next point."""
    out, px, py = [], 0, 0
    for x, y, *_ in line:
        x, y = round(x * scale), round(y * scale)
        if not out or x != px or y != py:
            out += [x - px, y - py]
            px, py = x, y
    return out


def shared_lines(rings: list[list], scale: int) -> list[list]:
    """Each border once. Neighboring counties repeat their common border, and drawing it twice looks heavy."""
    links = defaultdict(set)
    for ring in rings:
        points = [(round(x * scale), round(y * scale)) for x, y, *_ in ring]
        for a, b in zip(points, points[1:]):
            if a != b:
                links[a].add(b)
                links[b].add(a)
    done, lines = set(), []

    def walk(a, b):
        line = [a, b]
        done.add(frozenset((a, b)))
        while len(links[line[-1]]) == 2:
            step = next((p for p in links[line[-1]] if frozenset((line[-1], p)) not in done), None)
            if step is None:
                break
            done.add(frozenset((line[-1], step)))
            line.append(step)
        lines.append(line)

    ends = [p for p in links if len(links[p]) != 2]
    for start in ends + list(links):  # the second round finds the islands, which have no end
        for near in list(links[start]):
            if frozenset((start, near)) not in done:
                walk(start, near)
    return lines


def world(cache: Path) -> dict:
    scale = 100

    def layer(name, tolerance, wanted=lambda p: True, least=0.0):
        out = []
        for feature in fetch(name, cache):
            if not wanted({k.lower(): v for k, v in feature["properties"].items()}):
                continue
            for line in lines_of(feature["geometry"]):
                xs, ys = [p[0] for p in line], [p[1] for p in line]
                if max(max(xs) - min(xs), max(ys) - min(ys)) >= least:
                    packed = pack(simplify(line, tolerance), scale)
                    if len(packed) >= 4:
                        out.append(packed)
        return out

    names = [[p["NAME"], round(p["LABEL_X"], 2), round(p["LABEL_Y"], 2), p["LABELRANK"]]
             for p in (f["properties"] for f in fetch("ne_110m_admin_0_countries", cache))]
    states = [[p["name"], round(p["longitude"], 2), round(p["latitude"], 2)]
              for p in (f["properties"] for f in fetch("ne_50m_admin_1_states_provinces", cache))
              if p["name"] and p["adm0_a3"] in {"USA", "CAN", "AUS", "BRA"}]
    return {
        "about": "Natural Earth 5.1.2, public domain. Whole numbers: the first point of a line in 1/scale degrees, then steps.",
        "scale": scale,
        "land": layer("ne_50m_land", .012, least=.06),
        "lakes": layer("ne_50m_lakes", .012, lambda p: p["scalerank"] <= 3, .15),
        "borders": layer("ne_50m_admin_0_boundary_lines_land", .010),
        "states": layer("ne_50m_admin_1_states_provinces_lines", .008),
        "names": sorted(names, key=lambda n: n[3]),
        "stateNames": sorted(states),
    }


def counties(cache: Path, wanted: list[str]) -> dict[str, dict]:
    scale, groups = 500, defaultdict(list)
    for feature in fetch("ne_10m_admin_2_counties", cache):
        groups[feature["properties"]["REGION"]].append(feature)
    pick = sorted(groups) if wanted == ["all"] else wanted
    missing = [code for code in pick if code not in groups]
    if missing:
        raise SystemExit(f"No counties for {', '.join(missing)}. Use the two letters of a state in the United States, such as IL.")
    out = {}
    for code in pick:
        rings = [ring for f in groups[code] for ring in lines_of(f["geometry"])]
        lines = [pack(simplify(line, 1.2), 1) for line in shared_lines(rings, scale)]
        names = [[p["NAME"], round(p["longitude"], 3), round(p["latitude"], 3)] for p in (f["properties"] for f in groups[code])]
        xs, ys = [p[0] for ring in rings for p in ring], [p[1] for ring in rings for p in ring]
        box = [round(v, 2) for v in (min(xs), min(ys), max(xs), max(ys))]
        out[code] = {"scale": scale, "box": box, "lines": [line for line in lines if len(line) >= 4], "names": sorted(names)}
    return out


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{path.name}: {path.stat().st_size // 1024} KB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--counties", nargs="+", metavar="STATE", help="two letters for each state, or all")
    parser.add_argument("--out", type=Path, default=HERE, help="folder for the result")
    parser.add_argument("--cache", type=Path, default=Path(".cache/natural-earth"))
    args = parser.parse_args()
    if args.counties:
        folder = args.out / "counties"
        for code, data in counties(args.cache, args.counties).items():
            save(folder / f"{code}.json", data)
        # The map reads this list first, and a state only when the reader comes close to it.
        states = [p for p in sorted(folder.glob("*.json")) if p.stem != "index"]
        save(folder / "index.json", {p.stem: json.loads(p.read_text(encoding="utf-8"))["box"] for p in states})
    else:
        save(args.out / "world.json", world(args.cache))


if __name__ == "__main__":
    main()
