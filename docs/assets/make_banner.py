"""Write banner-light.svg and banner-dark.svg for the kit README (stdlib only).

Usage: python3 docs/assets/make_banner.py [OUTPUT_DIR]

OUTPUT_DIR defaults to this script's folder. Edit the text or THEMES here,
rerun, and commit both SVGs so the light and dark banners stay in sync.
"""
import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
W, H = 1280, 360
THEMES = {
    "light": dict(bg="#f7f2e8", bg2="#efe6d4", ink="#1f2933", sub="#52606d", accent="#a14a1a",
                  line="#c9b99b", node="#fffaf0", chip_bg="#fffaf0", chip_bd="#d8c8a8", faint="#e4d8c2"),
    "dark": dict(bg="#0d1117", bg2="#161b22", ink="#e6edf3", sub="#9da7b3", accent="#f0a868",
                 line="#3d4753", node="#161b22", chip_bg="#161b22", chip_bd="#3d4753", faint="#1f2630"),
}
SERIF = "Georgia, 'Iowan Old Style', 'Times New Roman', serif"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def tree(t):
    """A left-to-right pedigree chart: 1 -> 2 -> 4 -> 8, one unproven (dashed) link."""
    cols = [870, 985, 1090, 1185]
    top, bottom = 58, 302
    parts = []
    levels = []
    for i, x in enumerate(cols):
        n = 2 ** i
        step = (bottom - top) / n
        levels.append([(x, top + step * (k + 0.5)) for k in range(n)])
    radius = [13, 10, 8, 6]
    dashed_leaf = 5  # one great-grandparent link is not yet proven
    for i in range(len(levels) - 1):
        for k, (x, y) in enumerate(levels[i]):
            for j in (0, 1):
                cx, cy = levels[i + 1][2 * k + j]
                mid = (x + cx) / 2
                dash = ' stroke-dasharray="5 5"' if (i == 2 and 2 * k + j == dashed_leaf) else ""
                color = t["accent"] if dash else t["line"]
                parts.append(f'<path d="M{x + radius[i]} {y:.1f} H{mid:.1f} V{cy:.1f} H{cx - radius[i + 1]}" '
                             f'fill="none" stroke="{color}" stroke-width="2"{dash}/>')
    for i, level in enumerate(levels):
        for k, (x, y) in enumerate(level):
            if i == 3 and k == dashed_leaf:
                parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i] + 3}" fill="{t["bg"]}" '
                             f'stroke="{t["accent"]}" stroke-width="2" stroke-dasharray="3 3"/>')
                parts.append(f'<text x="{x + 16}" y="{y + 5:.1f}" font-family="{MONO}" font-size="15" '
                             f'fill="{t["accent"]}">[?]</text>')
                continue
            fill = t["accent"] if i == 0 else t["node"]
            parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i]}" fill="{fill}" '
                         f'stroke="{t["accent"] if i == 0 else t["line"]}" stroke-width="2"/>')
    return "\n    ".join(parts)


def chips(t, x, y):
    out = []
    for label in ("[?Kampen]", "[Miller|Muller]", "[illegible]"):
        w = 18 + len(label) * 9.6
        out.append(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="34" rx="17" fill="{t["chip_bg"]}" '
                   f'stroke="{t["chip_bd"]}" stroke-width="1.5"/>')
        out.append(f'<text x="{x + w / 2:.1f}" y="{y + 22}" text-anchor="middle" font-family="{MONO}" '
                   f'font-size="16" fill="{t["ink"]}">{label.replace("|", "&#124;")}</text>')
        x += w + 12
    return "\n  ".join(out)


for name, t in THEMES.items():
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">
  <title id="title">Ethical Genealogy Agent Kit</title>
  <desc id="desc">A pedigree chart with one dashed, unproven link, beside the kit name and three uncertainty marks used in transcriptions.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{t["bg"]}"/>
      <stop offset="1" stop-color="{t["bg2"]}"/>
    </linearGradient>
  </defs>
  <rect width="{W}" height="{H}" rx="18" fill="url(#bg)"/>
  <rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="17.5" fill="none" stroke="{t["faint"]}" stroke-width="1.5"/>
  <text x="80" y="88" font-family="{SANS}" font-size="15" font-weight="600" letter-spacing="3" fill="{t["accent"]}">OPEN SOURCE  ·  MIT  ·  ZERO DEPENDENCIES</text>
  <text x="78" y="160" font-family="{SERIF}" font-size="62" fill="{t["ink"]}">Ethical Genealogy</text>
  <text x="78" y="226" font-family="{SERIF}" font-size="62" fill="{t["ink"]}">Agent Kit</text>
  <text x="80" y="272" font-family="{SANS}" font-size="20" fill="{t["sub"]}">Archival research for Claude Code, Codex, Gemini and Grok Build.</text>
  {chips(t, 80, 296)}
  <g>
    {tree(t)}
  </g>
</svg>
'''
    (OUT / f"banner-{name}.svg").write_text(svg)
    print("wrote", OUT / f"banner-{name}.svg")
