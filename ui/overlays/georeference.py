#!/usr/bin/env python3
"""Lay a scan of an old map on today's map.

You write down where some towns are on the scan (pixels) and on the globe (degrees). This tool finds the
bend that fits all towns best, tells you how far off each town is, and writes a picture that maps/map.js
can show in the right place.

    python3 georeference.py sheets/colton-1860.points.json --check
    python3 georeference.py sheets/colton-1860.points.json --scan colton.jpg

The points file:

    {
      "id": "colton-1860", "title": "...", "year": "1860", "credit": "...", "url": "...",
      "scan": "where to get the scan (for people; this tool downloads nothing)",
      "bounds": [west, south, east, north],
      "width": 2200,
      "cut": [[3011, 3024]],
      "edge": [[x, y], [x, y], [x, y]],
      "points": [{"name": "Chicago", "at": [x, y], "lon": -87.63, "lat": 41.88}]
    }

"cut" is optional: columns to take out, such as the gap between two halves of a scan. All other pixels
are counted on the scan as it was downloaded. "edge" is optional too: the corners of the part to keep.

--check needs only Python. Making the picture needs Pillow (pip install pillow).
"""
import argparse
import json
import math
import sys
from pathlib import Path

KM = 111.32  # kilometers in one degree at the equator
RAD = math.pi / 180


def to_y(lat):
    return -math.asinh(math.tan(lat * RAD)) / RAD


def to_lat(y):
    return math.atan(math.sinh(-y * RAD)) / RAD


def solve(rows, values):
    """Least squares with the normal equations. The input is already scaled to about -1..1, so this is stable."""
    n = len(rows[0])
    grid = [[sum(r[i] * r[j] for r in rows) for j in range(n)] + [sum(r[i] * v for r, v in zip(rows, values))] for i in range(n)]
    for i in range(n):
        top = max(range(i, n), key=lambda r: abs(grid[r][i]))
        if abs(grid[top][i]) < 1e-9:
            raise ValueError("the towns are too close to one line. Add towns in other corners of the sheet")
        grid[i], grid[top] = grid[top], grid[i]
        for r in range(n):
            if r != i:
                part = grid[r][i] / grid[i][i]
                grid[r] = [a - part * b for a, b in zip(grid[r], grid[i])]
    return [grid[i][n] / grid[i][i] for i in range(n)]


class Fit:
    """From degrees to the pixels of the scan, as a polynomial of degree 1 (no bend), 2 or 3."""

    def __init__(self, points, degree):
        self.degree = degree
        self.need = (degree + 1) * (degree + 2) // 2
        if len(points) < self.need:
            raise ValueError(f"degree {degree} needs at least {self.need} towns, and there are {len(points)}")
        where = [(p["lon"], to_y(p["lat"])) for p in points]
        self.middle = [sum(axis) / len(where) for axis in zip(*where)]
        self.scale = max(1e-9, max(abs(v - m) for w in where for v, m in zip(w, self.middle)))
        rows = [self.terms(*w) for w in where]
        self.x, self.y = (solve(rows, [p["at"][axis] for p in points]) for axis in (0, 1))

    def terms(self, lon, y):
        u, v = (lon - self.middle[0]) / self.scale, (y - self.middle[1]) / self.scale
        return [u ** i * v ** j for i in range(self.degree + 1) for j in range(self.degree + 1 - i)]

    def __call__(self, lon, y):
        t = self.terms(lon, y)
        return sum(a * b for a, b in zip(self.x, t)), sum(a * b for a, b in zip(self.y, t))

    def pixels_in_degree(self, lon, y):
        """Pixels of the scan for one degree of longitude, near one point."""
        d = 1e-3
        (ax, ay), (bx, by), (cx, cy) = self(lon, y), self(lon + d, y), self(lon, y + d)
        return math.sqrt(abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax))) / d

    def miss(self, point):
        """How far the fit puts a town from its place on the scan, in kilometers."""
        lon, y = point["lon"], to_y(point["lat"])
        x_, y_ = self(lon, y)
        pixels, scale = math.hypot(x_ - point["at"][0], y_ - point["at"][1]), self.pixels_in_degree(lon, y)
        if scale < 1e-6:
            raise ValueError('the towns are all at the same spot of the scan. Fill in the real pixels in "at"')
        return pixels / scale * KM * math.cos(point["lat"] * RAD)


def far(km):
    return f"{km * 1000:.0f} m" if km < 1 else f"{km:.1f} km"


def tidy(km):
    """Kilometers for the page: 5.3 for a map of a state, 0.004 for a map of a few streets."""
    return round(km, 1 if km >= 1 else 3)


def middle(values):
    values = sorted(values)
    half = len(values) // 2
    return values[half] if len(values) % 2 else (values[half - 1] + values[half]) / 2


def judge(points, degree):
    """The honest error: leave out one town, fit the others, and see how far off that town is."""
    return [Fit(points[:i] + points[i + 1:], degree).miss(p) for i, p in enumerate(points)]


def choose(points):
    """The degree with the smallest typical error on towns that the fit did not see."""
    tried, problem = {}, ValueError("give at least 4 towns, and better 12 or more")
    for degree in (1, 2, 3):
        if len(points) > (degree + 1) * (degree + 2) // 2:
            try:
                tried[degree] = middle(judge(points, degree))
            except ValueError as error:  # for example towns in only three rows: enough for degree 1, not for 3
                problem = problem if tried else error
    if not tried:
        raise problem
    # A higher degree must win clearly. It can bend wildly where there are no towns.
    best = min(tried)
    for degree in sorted(tried):
        if tried[degree] < tried[best] * .9 - .05:
            best = degree
    return best, tried


def read(path):
    sheet = json.loads(Path(path).read_text(encoding="utf-8"))
    for name in ("id", "title", "year", "credit", "bounds", "points"):
        if name not in sheet:
            raise ValueError(f'"{name}" is missing in {Path(path).name}')
    west, south, east, north = sheet["bounds"]
    if not (west < east and south < north):
        raise ValueError('"bounds" must be [west, south, east, north]')
    cuts = sorted(sheet.get("cut", []))
    if any(a >= b for a, b in cuts):
        raise ValueError('each "cut" must be [first column, column after the last]')

    def moved(at):
        return [at[0] - sum(b - a for a, b in cuts if at[0] >= b), at[1]]
    sheet["points"] = [{**p, "at": moved(p["at"])} for p in sheet["points"]]
    sheet["edge"] = [moved(at) for at in sheet.get("edge", [])]
    sheet["cut"] = cuts
    return sheet


def warp(sheet, fit, scan, out, quality):
    """Draw the scan again, small tile by small tile, with north up and straight degrees."""
    from PIL import Image, ImageDraw
    Image.MAX_IMAGE_PIXELS = None  # large scans are normal here, and the file is the reader's own
    image = Image.open(scan).convert("RGB")
    for a, b in reversed(sheet["cut"]):
        joined = Image.new("RGB", (image.width - (b - a), image.height))
        joined.paste(image.crop((0, 0, a, image.height)), (0, 0))
        joined.paste(image.crop((b, 0, image.width, image.height)), (a, 0))
        image = joined
    image.putalpha(255)
    if sheet["edge"]:
        mask = Image.new("L", image.size, 0)
        ImageDraw.Draw(mask).polygon([tuple(at) for at in sheet["edge"]], fill=255)
        image.putalpha(mask)
    west, south, east, north = sheet["bounds"]
    top, low = to_y(north), to_y(south)
    width = int(sheet.get("width", 2000))
    step = (east - west) / width
    height = round((low - top) / step)
    # Make the scan smaller first. Without this, thin lines would break up.
    shrink = min(1, 1 / (fit.pixels_in_degree((west + east) / 2, (top + low) / 2) * step))
    if shrink < .95:
        image = image.resize((round(image.width * shrink), round(image.height * shrink)), Image.LANCZOS)
    else:
        shrink = 1

    def source(px, py):
        x, y = fit(west + px * step, top + py * step)
        return x * shrink, y * shrink
    mesh, tile = [], 32
    for y in range(0, height, tile):
        for x in range(0, width, tile):
            r, b = min(width, x + tile), min(height, y + tile)
            mesh.append(((x, y, r, b), (*source(x, y), *source(x, b), *source(r, b), *source(r, y))))
    done = image.transform((width, height), Image.MESH, mesh, Image.BICUBIC)
    done.save(out, "WEBP", quality=quality, method=6)
    return width, height


def main(argv=None):
    say = argparse.ArgumentParser(description="Lay a scan of an old map on today's map.")
    say.add_argument("points", help="the points file")
    say.add_argument("--scan", help="the scan. Without it, the tool only checks the points")
    say.add_argument("--check", action="store_true", help="only check the points")
    say.add_argument("--degree", type=int, choices=(1, 2, 3), help="1: no bend, 2 or 3: more bend. Default: the one with the smallest error")
    say.add_argument("--out", help="folder for the picture and its data. Default: the folder of the points file")
    say.add_argument("--quality", type=int, default=60, help="WebP quality. Default: 60")
    args = say.parse_args(argv)
    try:
        sheet = read(args.points)
        points = sheet["points"]
        degree, tried = choose(points)
        degree = args.degree or degree
        fit, unseen = Fit(points, degree), judge(points, degree)
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f"Cannot use {Path(args.points).name}: {error}", file=sys.stderr)
        return 1
    typical, worst = middle(unseen), max(unseen)
    print(f"{sheet['title']}: {len(points)} towns, degree {degree} (typical error by degree: {', '.join(f'{d}: {far(e)}' for d, e in tried.items())})")
    west, south, east, north = sheet["bounds"]
    small = (east - west) * KM * math.cos((south + north) / 2 * RAD) * .002  # nothing to look at below this
    for error, point in sorted(zip(unseen, points), key=lambda pair: -pair[0]):
        mark = "  <- look at this town again" if error > max(3 * typical, small) else ""
        print(f"  {far(error):>8}  {point['name']}{mark}")
    print(f"Typical error {far(typical)}, largest {far(worst)}. Each town was measured with a fit that did not know it.")
    if args.check or not args.scan:
        return 0
    folder = Path(args.out) if args.out else Path(args.points).parent
    picture, about = folder / f"{sheet['id']}.webp", folder / f"{sheet['id']}.json"
    if about.resolve() == Path(args.points).resolve():
        print(f"This would replace your points file. Rename it to {sheet['id']}.points.json, or give another folder with --out", file=sys.stderr)
        return 1
    try:
        folder.mkdir(parents=True, exist_ok=True)
        size = warp(sheet, fit, args.scan, picture, args.quality)
    except ImportError:
        print("This step needs Pillow: pip install pillow", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Cannot make the picture: {error}", file=sys.stderr)
        return 1
    data = {key: sheet[key] for key in ("id", "title", "year", "credit", "url") if key in sheet}
    data |= {"image": picture.name, "bounds": sheet["bounds"], "error": {"typicalKm": tidy(typical), "largestKm": tidy(worst), "towns": len(points)}}
    about.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {picture.name} ({size[0]} x {size[1]}, {picture.stat().st_size // 1024} KB) and {about.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
