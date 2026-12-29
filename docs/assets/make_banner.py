"""Write flat 2D brand assets for the kit: banner-light.svg, banner-dark.svg, icon.svg, icon-light.svg, and assets/icon.png (stdlib only).

Usage: python3 docs/assets/make_banner.py [OUTPUT_DIR]

Pure flat 2D editorial vector art matching the Human Desk's archival palette
(#f6f5ef / #14342d / #97421f in light mode; #111816 / #eee9dc / #e08b63 in dark mode).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
W, H = 1280, 360

THEMES = {
    "light": dict(
        bg="#f6f5ef", card="#fffefb", ink="#14342d", sub="#4c5d55",
        accent="#97421f", accent_soft="#f5e6de", line="#c5c2b2",
        faint="#e4e1d4", grid="#ece9dc", node="#fffefb",
        chip_bg="#fffefb", chip_bd="#d3d0c0",
    ),
    "dark": dict(
        bg="#111816", card="#18221f", ink="#eee9dc", sub="#a9b7af",
        accent="#e08b63", accent_soft="#2a1f19", line="#394d46",
        faint="#263530", grid="#1a2521", node="#18221f",
        chip_bg="#18221f", chip_bd="#31423c",
    ),
}

SERIF = "'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif"
SANS = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"


def icon_svg(mode: str = "dark", size: int = 512) -> str:
    """Crisp flat 2D Archival Fan Chart mark: proven generations in solid ink/cream, one unproven sector in dashed terracotta."""
    if mode == "dark":
        bg, solid, accent, base = "#14342d", "#f2ede0", "#e08b63", "#2f574b"
    else:
        bg, solid, accent, base = "#f6f5ef", "#14342d", "#97421f", "#c9c5b4"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 128 128" role="img" aria-labelledby="t d">
  <title id="t">Ethical Genealogy Agent Kit</title>
  <desc id="d">Flat 2D archival fan chart mark: proven ancestral sectors in solid lines, with one unproven outer sector in terracotta dashes.</desc>
  <rect width="128" height="128" rx="28" fill="{bg}"/>
  <!-- Outer generation (4 sectors): 3 proven solid arcs + 1 unproven dashed terracotta arc -->
  <g fill="none" stroke-linecap="butt">
    <path d="M19 88 A45 45 0 0 1 30.6 57.8" stroke="{solid}" stroke-width="11.5"/>
    <path d="M35.0 53.5 A45 45 0 0 1 61.3 43.1" stroke="{solid}" stroke-width="11.5"/>
    <path d="M66.7 43.1 A45 45 0 0 1 93.0 53.5" stroke="{solid}" stroke-width="11.5"/>
    <path d="M97.4 57.8 A45 45 0 0 1 109 88" stroke="{accent}" stroke-width="11.5" stroke-dasharray="6.8 5.2"/>
    <!-- Middle generation (2 parents): solid arcs -->
    <path d="M36 88 A28 28 0 0 1 61.5 60.1" stroke="{solid}" stroke-width="10.5" opacity="0.88"/>
    <path d="M66.5 60.1 A28 28 0 0 1 92 88" stroke="{solid}" stroke-width="10.5" opacity="0.88"/>
  </g>
  <!-- Root subject hub -->
  <path d="M50.5 88 A13.5 13.5 0 0 1 77.5 88 Z" fill="{accent}"/>
  <!-- Quiet archival baseline -->
  <line x1="14" y1="92" x2="114" y2="92" stroke="{base}" stroke-width="2.6" stroke-linecap="round"/>
</svg>
'''


def ledger_grid(t: dict[str, str]) -> str:
    """Ultra-quiet flat 2D archival ledger lines on the canvas."""
    lines = []
    for y in range(44, H, 36):
        lines.append(f'<line x1="24" y1="{y}" x2="{W - 24}" y2="{y}" stroke="{t["grid"]}" stroke-width="1"/>')
    lines.append(f'<line x1="744" y1="24" x2="744" y2="{H - 24}" stroke="{t["faint"]}" stroke-width="1"/>')
    return "\n    ".join(lines)


def tree(t: dict[str, str]) -> str:
    """Smooth flat 2D pedigree chart (1 -> 2 -> 4 -> 8) over subtle fan-generation arcs, with one dashed unproven link + corner brackets."""
    cols = [804, 932, 1054, 1172]
    top, bottom = 46, 314
    parts = []

    # Subtle concentric generation arcs anchored on root node (echoes ui/ fan chart)
    rx, ry = cols[0], (top + bottom) / 2
    for r in (128, 250, 368):
        parts.append(f'<circle cx="{rx}" cy="{ry:.1f}" r="{r}" fill="none" stroke="{t["faint"]}" stroke-width="1" stroke-dasharray="2 6"/>')

    levels = []
    for i, x in enumerate(cols):
        n = 2 ** i
        step = (bottom - top) / n
        levels.append([(x, top + step * (k + 0.5)) for k in range(n)])

    radius = [12, 8.5, 6.5, 5]
    dashed_leaf = 2  # upper-middle unproven link for optimal visual balance

    for i in range(len(levels) - 1):
        for k, (x, y) in enumerate(levels[i]):
            for j in (0, 1):
                cx, cy = levels[i + 1][2 * k + j]
                is_dash = (i == 2 and 2 * k + j == dashed_leaf)
                x0, x1 = x + radius[i], cx - (radius[i + 1] + (3 if is_dash else 0))
                mx = (x0 + x1) / 2
                d = f"M{x0:.1f} {y:.1f} C{mx:.1f} {y:.1f} {mx:.1f} {cy:.1f} {x1:.1f} {cy:.1f}"
                if is_dash:
                    parts.append(f'<path d="{d}" fill="none" stroke="{t["accent"]}" stroke-width="2.2" stroke-dasharray="5 4.5" stroke-linecap="round"/>')
                else:
                    parts.append(f'<path d="{d}" fill="none" stroke="{t["line"]}" stroke-width="1.8" stroke-linecap="round"/>')

    for i, level in enumerate(levels):
        for k, (x, y) in enumerate(level):
            if i == 3 and k == dashed_leaf:
                # Subtle flat 2D corner-bracket inspection frame (echoes Human Desk handwriting viewer)
                bx, by, bw, bh, bl = x - 18, y - 16, 72, 32, 7
                parts.append(
                    f'<path d="M{bx} {by + bl} V{by} H{bx + bl} '
                    f'M{bx + bw - bl} {by} H{bx + bw} V{by + bl} '
                    f'M{bx} {by + bh - bl} V{by + bh} H{bx + bl} '
                    f'M{bx + bw - bl} {by + bh} H{bx + bw} V{by + bh - bl}" '
                    f'fill="none" stroke="{t["accent"]}" stroke-width="1.6" stroke-linecap="round"/>'
                )
                parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i] + 3}" fill="{t["bg"]}" stroke="{t["accent"]}" stroke-width="2" stroke-dasharray="3.2 2.8"/>')
                parts.append(f'<text x="{x + 15}" y="{y + 5:.1f}" font-family="{MONO}" font-size="14" font-weight="600" fill="{t["accent"]}">[?]</text>')
                continue
            if i == 0:
                parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i] + 6}" fill="none" stroke="{t["accent"]}" stroke-width="1.2" opacity="0.35"/>')
                parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i]}" fill="{t["accent"]}"/>')
            elif i == 3:
                parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i]}" fill="{t["ink"]}" opacity="0.82"/>')
            else:
                parts.append(f'<circle cx="{x}" cy="{y:.1f}" r="{radius[i]}" fill="{t["node"]}" stroke="{t["line"]}" stroke-width="2"/>')
    return "\n    ".join(parts)


def chips(t: dict[str, str], x: float, y: float) -> str:
    out = []
    for idx, label in enumerate(("[?Kampen]", "[Miller|Muller]", "[illegible]")):
        w = 24 + len(label) * 9.0
        is_first = idx == 0
        bg = t["accent_soft"] if is_first else t["chip_bg"]
        bd = t["accent"] if is_first else t["chip_bd"]
        fg = t["accent"] if is_first else t["ink"]
        dash = ' stroke-dasharray="4 3"' if is_first else ""
        out.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="32" rx="16" fill="{bg}" stroke="{bd}" stroke-width="1.4"{dash}/>')
        out.append(f'<text x="{x + w / 2:.1f}" y="{y + 21:.0f}" text-anchor="middle" font-family="{MONO}" font-size="14.5" font-weight="500" fill="{fg}">{label.replace("|", "&#124;")}</text>')
        x += w + 10
    return "\n  ".join(out)


def mini_emblem(name: str, x: int, y: int) -> str:
    """Compact flat 2D Archival Fan Chart mark nested cleanly beside the eyebrow."""
    tile = "#14342d"
    rim = "#2e5248" if name == "dark" else "none"
    fg = "#f2ede0"
    acc = "#e08b63"
    base = "#2f574b"
    return f'''<g transform="translate({x}, {y}) scale(0.265)">
    <rect width="128" height="128" rx="28" fill="{tile}" stroke="{rim}" stroke-width="3"/>
    <g fill="none" stroke-linecap="butt">
      <path d="M19 88 A45 45 0 0 1 30.6 57.8" stroke="{fg}" stroke-width="12"/>
      <path d="M35.0 53.5 A45 45 0 0 1 61.3 43.1" stroke="{fg}" stroke-width="12"/>
      <path d="M66.7 43.1 A45 45 0 0 1 93.0 53.5" stroke="{fg}" stroke-width="12"/>
      <path d="M97.4 57.8 A45 45 0 0 1 109 88" stroke="{acc}" stroke-width="12" stroke-dasharray="7.2 5.4"/>
      <path d="M36 88 A28 28 0 0 1 61.5 60.1" stroke="{fg}" stroke-width="11" opacity="0.88"/>
      <path d="M66.5 60.1 A28 28 0 0 1 92 88" stroke="{fg}" stroke-width="11" opacity="0.88"/>
    </g>
    <path d="M50.5 88 A13.5 13.5 0 0 1 77.5 88 Z" fill="{acc}"/>
    <line x1="14" y1="92" x2="114" y2="92" stroke="{base}" stroke-width="3" stroke-linecap="round"/>
  </g>'''


def render_icon_png(svg_path: Path, png_path: Path, size: int = 512) -> None:
    chrome = next((c for c in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        shutil.which("google-chrome") or "", shutil.which("chromium") or "",
    ) if c and Path(c).exists()), None)
    if not chrome:
        return
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "icon.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;padding:0;width:{size}px;height:{size}px;background:transparent;overflow:hidden}}svg{{display:block;width:100%;height:100%}}</style>{svg_path.read_text(encoding="utf-8")}', encoding="utf-8")
        subprocess.run([
            chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--default-background-color=00000000", "--force-device-scale-factor=1",
            f"--window-size={size},{size}", f"--screenshot={png_path}", page.as_uri(),
        ], check=True, stderr=subprocess.DEVNULL)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, t in THEMES.items():
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">
  <title id="title">Ethical Genealogy Agent Kit</title>
  <desc id="desc">Flat 2D archival pedigree chart with one dashed, unproven link beside the kit name and three uncertainty marks used in transcriptions.</desc>
  <rect width="{W}" height="{H}" rx="18" fill="{t["bg"]}"/>
  <g clip-path="inset(0 round 18px)">
    {ledger_grid(t)}
  </g>
  <rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="17.5" fill="none" stroke="{t["faint"]}" stroke-width="1.5"/>
  {mini_emblem(name, 64, 52)}
  <text x="110" y="74" font-family="{SANS}" font-size="13.5" font-weight="600" letter-spacing="2.6" fill="{t["accent"]}">OPEN SOURCE  ·  MIT  ·  ZERO DEPENDENCIES</text>
  <text x="64" y="152" font-family="{SERIF}" font-size="58" font-weight="500" fill="{t["ink"]}">Ethical Genealogy</text>
  <text x="64" y="216" font-family="{SERIF}" font-size="58" font-weight="500" fill="{t["ink"]}">Agent Kit</text>
  <text x="64" y="260" font-family="{SANS}" font-size="18.5" fill="{t["sub"]}">Archival research &amp; human desk for Claude, Codex, Gemini, Grok, and Hermes.</text>
  {chips(t, 64, 286)}
  <g>
    {tree(t)}
  </g>
</svg>
'''
        (OUT / f"banner-{name}.svg").write_text(svg, encoding="utf-8")
        print("wrote", OUT / f"banner-{name}.svg")

    (OUT / "icon-dark.svg").write_text(icon_svg("dark", 512), encoding="utf-8")
    (OUT / "icon-light.svg").write_text(icon_svg("light", 512), encoding="utf-8")
    print("wrote", OUT / "icon-dark.svg")
    print("wrote", OUT / "icon-light.svg")
    assets_dir = ROOT / "assets"
    if assets_dir.is_dir() or OUT == ROOT / "docs" / "assets":
        assets_dir.mkdir(exist_ok=True)
        (assets_dir / "icon.svg").write_text(icon_svg("dark", 512), encoding="utf-8")
        render_icon_png(assets_dir / "icon.svg", assets_dir / "icon.png", 512)
        print("wrote", assets_dir / "icon.svg", "and", assets_dir / "icon.png")


if __name__ == "__main__":
    main()
