"""The places in a scan that a source of a claim rests on (stdlib Python 3.10+). `claims.py add --place ...` uses this.

One place is a page of an image or a PDF in the project, and a box on it. A source of a claim keeps them in order, in `places`:

  {"image": "media/Scans/parish-1870.pdf", "sha256": "<of the original file>", "page": 14, "page_label": "fol. 7v", "box": [0.12, 0.4, 0.55, 0.06]}

  image       the file in the project, named from its top folder
  sha256      the SHA-256 of the bytes of that file. With other bytes the place counts as `changed`: no program may draw the box then
  page        the page of a PDF or a TIFF with several pages, counted from 1. Left out when the file has one page
  page_label  what is written on the page, such as "fol. 7v" (can be left out)
  box         x, y, width and height from 0 to 1, from the top left corner of the page as a person sees it: upright, after the
              EXIF orientation of a photo or the rotation of a PDF page. For a PDF page this is the CropBox, or the MediaBox
              when it has none. Left out: the whole page

This file reads the kind of a file and its number of pages. It changes no scan, draws nothing and sends nothing.
"""
from __future__ import annotations

import math
import re
import struct
import zlib
from pathlib import Path
from typing import Any

from handwriting_queue import sha256_of

Place = dict[str, Any]
HOW = "--place FILE page=14 label=\"fol. 7v\" box=0.12,0.40,0.55,0.06"
KINDS = ((b"%PDF-", "pdf"), (b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png"), (b"GIF8", "gif"), (b"II*\x00", "tiff"), (b"MM\x00*", "tiff"),
         (b"II+\x00", "tiff"), (b"MM\x00+", "tiff"), (b"\x00\x00\x00\x0cjP  \r\n\x87\n", "jp2"))
SAME, CHANGED, AWAY, BROKEN = "same", "changed", "not here", "not readable"
MAX_LABEL = 80
REF = rb"\s+(\d+)\s+\d+\s+R\b"


class BadPlace(ValueError):
    """Why this place cannot be kept. The message says what to do."""


def kind_of(raw: bytes) -> str:
    """The kind of a scan from its first bytes, or nothing. The name of a file proves nothing."""
    return "webp" if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" else next((kind for sign, kind in KINDS if raw.startswith(sign)), "")


def tiff_pages(raw: bytes) -> int:
    """How many pages a TIFF has, or 0 when its list of pages cannot be read."""
    order, big = ("<" if raw[:2] == b"II" else ">"), raw[2:4] in (b"+\x00", b"\x00+")
    try:
        at, seen = struct.unpack_from(order + ("Q" if big else "I"), raw, 8 if big else 4)[0], set()
        while at:
            if at in seen:
                return 0
            seen.add(at)
            fields = struct.unpack_from(order + ("Q" if big else "H"), raw, at)[0]
            at = struct.unpack_from(order + ("Q" if big else "I"), raw, at + (8 + 20 * fields if big else 2 + 12 * fields))[0]
    except struct.error:
        return 0
    return len(seen)


def pdf_pages(raw: bytes) -> int:
    """How many pages a PDF has, from its own page tree, or 0 when this cannot be read (for example an encrypted file)."""
    found: dict[int, bytes] = {}
    for m in re.finditer(rb"(?<!\d)(\d+)\s+\d+\s+obj\b(.*?)\bendobj\b", raw, re.S):
        body = m[2]
        found[int(m[1])] = body  # a later object with the same number takes the place of the earlier one
        head, sign, rest = body.partition(b"stream")
        if not (sign and re.search(rb"/Type\s*/ObjStm\b", head)):
            continue
        try:  # objects that are packed into a stream
            count, first = (int(re.search(rb"/" + key + rb"\s+(\d+)", head)[1]) for key in (b"N", b"First"))  # type: ignore[index]
            packed = re.sub(rb"^\r?\n", b"", rest, count=1)
            packed = zlib.decompressobj().decompress(packed) if b"/FlateDecode" in head else packed
            numbers = [int(n) for n in packed[:first].split()[:2 * count]]
        except (TypeError, ValueError, zlib.error):
            continue
        starts = [*numbers[1::2], len(packed) - first]
        for n, (number, start) in enumerate(zip(numbers[::2], starts)):
            found[number] = packed[first + start:first + starts[n + 1]]
    roots = [found.get(int(m[1]), b"") for m in re.finditer(rb"/Root" + REF, raw)]
    for root in reversed([r for r in roots if r] or [b for b in found.values() if re.search(rb"/Type\s*/Catalog\b", b)]):
        if (tree := re.search(rb"/Pages" + REF, root)) and (pages := found.get(int(tree[1]))):
            count_at = re.search(rb"/Count\s+(\d+)(?!\s+\d+\s+R\b)", pages)
            return int(count_at[1]) if count_at else 0
    return 0


def pages_of(path: Path) -> tuple[str, int]:
    """(kind, number of pages). 0 pages means that nobody could count them."""
    with open(path, "rb") as fh:
        kind = kind_of(fh.read(16))
        if kind not in ("pdf", "tiff"):
            return kind, 1
        fh.seek(0)
        raw = fh.read()
    return kind, (pdf_pages if kind == "pdf" else tiff_pages)(raw)


def on_page(box: list[float]) -> bool:
    x, y, w, h = box
    return min(x, y) >= 0 and min(w, h) > 0 and x + w <= 1.000001 and y + h <= 1.000001


def sound(place: Any) -> bool:
    """A place of the list has the form that the top of this file describes. Another program can have written it."""
    def number(n: Any) -> bool:
        return isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n)

    if not isinstance(place, dict) or not isinstance(place.get("image"), str) or not re.fullmatch(r"[0-9a-f]{64}", str(place.get("sha256"))):
        return False
    page, label, box = (place.get(key) for key in ("page", "page_label", "box"))
    return ((page is None or type(page) is int and page > 0) and (label is None or isinstance(label, str))
            and (box is None or isinstance(box, list) and len(box) == 4 and all(map(number, box)) and on_page(box)))


def box_of(text: str) -> list[float]:
    try:
        box = [round(float(part), 6) for part in text.split(",")]
    except ValueError:
        box = []
    if len(box) != 4 or not all(map(math.isfinite, box)):
        raise BadPlace(f"A box has four numbers, x,y,width,height: box=0.12,0.40,0.55,0.06. This one is {text!r}.")
    if not on_page(box):
        raise BadPlace(f"The box {text} does not lie on the page. Each number goes from 0 to 1, from the top left corner of the upright page. "
                       "From pixels: divide x and width by the width of the page, and y and height by its height.")
    return box


def inside(name: str, root: Path) -> Path:
    """The file, when it is a normal file in the project. A link that leads out of the project is refused."""
    path = Path(name) if Path(name).is_absolute() else Path.cwd() / name
    real = path.resolve()
    if not real.is_relative_to(root):
        raise BadPlace(f"{name} is not in this project. Save the scan in the project, and name it from there.")
    if not real.is_file():
        raise BadPlace(f"There is no file {name}.")
    return real


def read(words: list[str], root: Path) -> Place:
    """One place from the words after --place, checked against the file itself."""
    name, *rest = words
    given: dict[str, str] = {}
    for word in rest:
        key, sign, value = word.partition("=")
        if not sign or key not in ("page", "label", "box") or key in given:
            raise BadPlace(f"{word!r} is not clear here. Write it like this: {HOW}. The sentence of the claim comes first.")
        given[key] = value.strip()
    path = inside(name, root)
    kind, pages = pages_of(path)
    if not kind:
        raise BadPlace(f"{name} is no image and no PDF. Name the scan. The transcript goes with --text.")
    page = given.get("page", "")
    if page and not (re.fullmatch(r"[0-9]{1,6}", page) and int(page)):
        raise BadPlace(f"page={page}: the pages of a file count from 1. What is written on the page goes with label=...")
    if pages != 1 and not page:
        many = f"{name} has {pages} pages" if pages else f"Nobody could count the pages of {name}"
        raise BadPlace(f"{many}. Say which one, counted from 1 in the file: page=...")
    if pages and page and int(page) > pages:
        raise BadPlace(f"{name} has {pages} page(s), so there is no page {page}. Count from 1 in the file. What is written on the page goes with label=...")
    label = " ".join(given.get("label", "").split())
    if len(label) > MAX_LABEL:
        raise BadPlace(f"The label is too long: at most {MAX_LABEL} signs.")
    return {"image": path.relative_to(root).as_posix(), "sha256": sha256_of(path), **({"page": int(page)} if page and pages != 1 else {}),
            **({"page_label": label} if label else {}), **({"box": box_of(given["box"])} if given.get("box") else {})}


def now(place: Any, root: Path) -> str:
    """Is the scan still the one that the person or the agent looked at? Only with `same` does the box mean anything."""
    if not sound(place):
        return BROKEN
    path = (root / place["image"]).resolve()
    if not path.is_relative_to(root):
        return BROKEN
    return AWAY if not path.is_file() else SAME if sha256_of(path) == place["sha256"] else CHANGED


def in_words(place: Any, answer: str) -> str:
    """One line for a list. A box on a scan that changed is left out: it can point at the wrong lines."""
    if answer == BROKEN:
        return "a place that cannot be read"
    page = f", page {place['page']}" if place.get("page") else ""
    label = f" ({place['page_label']})" if place.get("page_label") else ""
    box = f", box {','.join(f'{n:g}' for n in place['box'])}" if place.get("box") and answer != CHANGED else ""
    note = {CHANGED: ". THE SCAN CHANGED after this was noted: find the place again", AWAY: " (the scan is not in this folder; another worktree can have it)"}.get(answer, "")
    return f"{place['image']}{page}{label}{box}{note}"
