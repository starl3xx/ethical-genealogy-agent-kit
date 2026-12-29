#!/usr/bin/env python3
"""Draw the star history of the kit for the README (stdlib only).

  python3 docs/assets/star_history.py OUTPUT_DIR [EARLIER_POINTS.json]

Writes stars-light.svg, stars-dark.svg and points.json. .github/workflows/stars.yml runs it every hour and keeps the
pictures on the branch `stars`. The chart holds counts and times only, never the names of people.
"""
from __future__ import annotations

import http.client
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY") or "starl3xx/ethical-genealogy-agent-kit"
W, H = 960, 420
LEFT, RIGHT, TOP, BOTTOM = 72, 40, 84, 56
THEMES = {
    "light": dict(bg="#f7f2e8", ink="#1f2933", sub="#52606d", accent="#a14a1a", grid="#e4d8c2"),
    "dark": dict(bg="#0d1117", ink="#e6edf3", sub="#9da7b3", accent="#f0a868", grid="#21262d"),
}
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"


def get(path: str, accept: str = "application/vnd.github+json"):
    headers = {"Accept": accept, "User-Agent": "ethical-genealogy-agent-kit-stars"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def when(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def exact() -> list[tuple[datetime, int]]:
    """One point for each hour with a new star. GitHub gives the exact times only to the people and workflows of the
    repository, and an exact time can lead to a person. So nothing finer than the hour leaves this function."""
    times: list[datetime] = []
    for page in range(1, 401):
        rows = get(f"/stargazers?per_page=100&page={page}", "application/vnd.github.star+json")
        times += [when(row["starred_at"]) for row in rows]
        if len(rows) < 100:
            break
    hours = {t.replace(minute=0, second=0, microsecond=0): i for i, t in enumerate(sorted(times), 1)}  # the last count of each hour
    return sorted(hours.items())


def daily() -> list[tuple[datetime, int]]:
    """One point for each day, from GitHub's public history."""
    days: dict[datetime, int] = {}
    for page in range(1, 101):
        weeks = get(f"/stargazers/history?per_page=30&page={page}")
        for week in weeks:
            start = datetime.fromtimestamp(week["week"], timezone.utc)
            for i, n in enumerate(week["days"]):
                if n:
                    days[start + timedelta(days=i)] = n
        if len(weeks) < 30:
            break
    total, out = 0, []
    for day in sorted(days):
        total += days[day]
        out.append((day, total))
    return out


def history(earlier: list[tuple[datetime, int]]) -> tuple[list[tuple[datetime, int]], int, datetime]:
    try:
        repo = get("")
    except (OSError, ValueError, http.client.HTTPException):
        repo = get("")
    created, count = when(repo["created_at"]), int(repo["stargazers_count"])
    try:
        points = exact()
    except (OSError, ValueError, http.client.HTTPException, KeyError, TypeError):  # no answer, or half of one
        points = []
    now = datetime.now(timezone.utc)
    if not points and count:
        # Without the exact times, keep what earlier runs saw and add this hour.
        points = list(earlier or daily())
        if not points or points[-1][1] != count:
            points.append((now.replace(minute=0, second=0, microsecond=0), count))
    points = [(max(t, created), n) for t, n in points if t <= now]
    return [(created, 0), *points], count, now


def nice(top: int) -> tuple[int, int]:
    """A round step and a round top for the vertical axis."""
    raw = max(top, 1) / 5
    mag = 10 ** math.floor(math.log10(raw))
    step = next(int(m * mag) if m * mag >= 1 else 1 for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    return step, step * math.ceil(max(top, 1) / step)


def ticks(start: datetime, end: datetime) -> list[tuple[datetime, str]]:
    span = (end - start).total_seconds()
    hours = next((h for h in (1, 2, 3, 6, 12, 24, 48, 24 * 7, 24 * 14, 24 * 30, 24 * 61, 24 * 91, 24 * 182, 24 * 365) if span / (h * 3600) <= 7), 24 * 365)
    label = (lambda d: f"{d:%H:%M}") if hours < 24 else (lambda d: f"{d.day} {d:%b}") if hours < 24 * 30 else (lambda d: f"{d:%b %Y}")
    base = start.replace(minute=0, second=0, microsecond=0)
    if hours >= 24:
        base = base.replace(hour=0)
    out, t = [], base
    while t <= end:
        if t >= start:
            out.append((t, label(t)))
        t += timedelta(hours=hours)
    return out


def chart(points: list[tuple[datetime, int]], count: int, now: datetime, t: dict[str, str]) -> str:
    start, end = points[0][0], points[-1][0]
    span = max((end - start).total_seconds(), 1)
    step, top = nice(max(n for _, n in points))
    pw, ph = W - LEFT - RIGHT, H - TOP - BOTTOM
    x = lambda d: LEFT + pw * (d - start).total_seconds() / span  # noqa: E731
    y = lambda n: TOP + ph - ph * n / top  # noqa: E731
    if len(points) > 600:  # enough for the width of the picture
        every = len(points) / 600
        points = [points[int(i * every)] for i in range(600)] + [points[-1]]
    line = " ".join(f"{x(d):.1f},{y(n):.1f}" for d, n in points)
    area = f"{LEFT},{TOP + ph} {line} {x(end):.1f},{TOP + ph}"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{count} GitHub stars">',
        f'<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["accent"]}" stop-opacity=".22"/>'
        f'<stop offset="1" stop-color="{t["accent"]}" stop-opacity="0"/></linearGradient></defs>',
        f'<rect width="{W}" height="{H}" rx="14" fill="{t["bg"]}"/>',
        f'<text x="{LEFT}" y="46" font-family="{SERIF}" font-size="28" fill="{t["ink"]}">{count:,} {"star" if count == 1 else "stars"}</text>',
        f'<text x="{W - RIGHT}" y="44" text-anchor="end" font-family="{SANS}" font-size="14" fill="{t["sub"]}">Updated {now.day} {now:%b %Y, %H:%M} UTC</text>',
    ]
    for n in range(0, top + 1, step):
        parts.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y(n):.1f}" y2="{y(n):.1f}" stroke="{t["grid"]}"/>')
        parts.append(f'<text x="{LEFT - 12}" y="{y(n) + 5:.1f}" text-anchor="end" font-family="{SANS}" font-size="14" fill="{t["sub"]}">{n:,}</text>')
    for d, label in ticks(start, end):
        parts.append(f'<text x="{x(d):.1f}" y="{H - BOTTOM + 26}" text-anchor="middle" font-family="{SANS}" font-size="14" fill="{t["sub"]}">{label}</text>')
    if span < 3 * 86400:
        parts.append(f'<text x="{W - RIGHT}" y="{H - 10}" text-anchor="end" font-family="{SANS}" font-size="12" fill="{t["sub"]}">{start.day} {start:%b} to {end.day} {end:%b %Y}, UTC</text>')
    parts += [
        f'<polygon points="{area}" fill="url(#fill)"/>',
        f'<polyline points="{line}" fill="none" stroke="{t["accent"]}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>',
        f'<circle cx="{x(end):.1f}" cy="{y(count):.1f}" r="5.5" fill="{t["accent"]}"/>',
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    earlier = []
    if len(sys.argv) > 2 and Path(sys.argv[2]).is_file():
        earlier = [(when(t), int(n)) for t, n in json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))]
    points, count, now = history(earlier)
    (out / "points.json").write_text(json.dumps([[t.isoformat(), n] for t, n in points[1:]]) + "\n", encoding="utf-8")
    for name, theme in THEMES.items():
        (out / f"stars-{name}.svg").write_text(chart([*points, (now, count)], count, now, theme), encoding="utf-8")
    print(f"{count} stars, {len(points)} points")
    return 0


if __name__ == "__main__":
    sys.exit(main())
