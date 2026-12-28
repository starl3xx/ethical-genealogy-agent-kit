"""Draw the README pictures of the handwriting review sheet (light and dark).

Usage: python3 docs/assets/make_review_sheet.py SCAN.jpg [OUTPUT_DIR]

SCAN is the 1860 census page that lists Abraham Lincoln's household, published by
the U.S. National Archives (public domain):

  curl -LO https://www.archives.gov/files/research/census/presidents/images/lincoln-1860.pdf
  pdfimages -all lincoln-1860.pdf page        # writes page-000.jpg

The script runs the real tools/handwriting_queue.py in a temporary folder, so the
pictures always show what the tool makes today. It needs Google Chrome or Chromium,
ImageMagick or Pillow for the crops, and `cwebp`.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUEUE = HERE.parents[1] / "tools" / "handwriting_queue.py"
CHROME = next((c for c in (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "",
) if c and Path(c).exists()), None)

# Line 22 of the page. Historians write this boy's surname both ways.
ITEM = ["add", "US1860", "scans/1860-census-springfield-il.jpg",
        "--line", "Phillip [Dinkel|Dinkell], 14, male, born Ills",
        "--box", "485,1450,140,56",
        "--note", "Line 22: a boy who lived with Abraham and Mary Lincoln in 1860."]
SIZE = (960, 850)


def main() -> None:
    if len(sys.argv) < 2 or not CHROME:
        raise SystemExit(__doc__ if len(sys.argv) < 2 else "Google Chrome or Chromium not found")
    out = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else HERE
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "scans").mkdir()
        shutil.copy(sys.argv[1], root / "scans" / "1860-census-springfield-il.jpg")
        shutil.copy(QUEUE, root / QUEUE.name)
        env = dict(os.environ, GENEALOGY_COORD_DIR=str(root / "coord"))
        for args in (ITEM, ["sheet", "--out", "sheet.html"]):
            subprocess.run([sys.executable, QUEUE.name, *args], cwd=root, env=env, check=True, stdout=subprocess.DEVNULL)
        page = (root / "sheet.html").read_text(encoding="utf-8")
        for theme in ("light", "dark"):
            # Chrome has no flag for the color scheme, so rewrite the media query.
            swap = "all" if theme == "dark" else "not all"
            (root / "shot.html").write_text(
                page.replace("(prefers-color-scheme: dark)", swap).replace("color-scheme: light dark", f"color-scheme: {theme}"),
                encoding="utf-8")
            png = root / f"{theme}.png"
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                            f"--window-size={SIZE[0]},{SIZE[1]}", f"--screenshot={png}", (root / "shot.html").as_uri()],
                           check=True, stderr=subprocess.DEVNULL)
            subprocess.run(["cwebp", "-quiet", "-q", "84", "-m", "6", "-metadata", "none", str(png),
                            "-o", str(out / f"review-sheet-{theme}.webp")], check=True)


main()
