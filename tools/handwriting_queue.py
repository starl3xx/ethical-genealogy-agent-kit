#!/usr/bin/env python3
"""Word-level uncertain-handwriting human verification queue (stdlib Python 3.10+).

Prevents vision/LLM models from silently filling in plausible village names,
phonetic 19th-century parish surnames, or local abbreviations when transcribing
hard-to-read cursive scans:

  - Enforces explicit inline uncertainty markup in every flagged line:
      [?Kampen]         single uncertain guess
      [Miller|Muller]   competing candidate readings
      [illegible]       unreadable ink / torn paper / blot
  - Stores a shared cross-worktree queue at `<coord-dir>/uncertain-handwriting.json`.
  - Optionally auto-crops a tight word zoom (`U001-word.png`) plus a full-line
    scribe-comparison strip (`U001-line.png`) when `--box x,y,w,h` is given.
  - Keeps a better copy of the whole page (`page U001 FILE --box x,y,w,h`), such as the full-size
    original of an archive, so that the person can compare the letters of one clerk on the desk.
  - Builds a zero-server, self-contained HTML Human Verification Sheet with
    embedded crops and one ready command per reading to record human verdicts.
  - Binds a decision to the image. `add` keeps the SHA-256 of the scan and where the file was, and
    `resolve` keeps the hash of that moment. `list` and the sheet say when the file changed, and `resolve`
    then asks for `--image-changed-ok`. An item from before this rule has no hash and works as before, and
    a file that is not here any more says nothing.
  - Cites a word on a IIIF scan (`add --iiif URL`, then `cite U001`): the address of the word region, and a
    W3C Web Annotation with the reading, as text. It opens nothing and sends nothing. The box must count on
    the same whole page that the IIIF address serves. The standard for `xywh=percent:` names whole numbers;
    a word is smaller than that, so the kit writes two decimals, and a strict program may refuse them.
    The address uses the size word `max` of the IIIF Image API 3; an older server may want `full` there.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import functools
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]

UNCERTAIN_TOKEN_RE = re.compile(
    r"\[(?:\?[^\]\r\n]+|[^\]\r\n]+\|[^\]\r\n]+|illegible(?::[^\]\r\n]+)?)\]",
    re.IGNORECASE,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def git_common_dir(start: Path | None = None) -> Path | None:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(start or Path.cwd()), "rev-parse", "--git-common-dir"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if not out:
            return None
        p = Path(out)
        if not p.is_absolute():
            p = ((start or Path.cwd()) / p).resolve()
        return p
    except Exception:
        return None


def coord_dir(start: Path | None = None) -> Path:
    override = os.environ.get("GENEALOGY_COORD_DIR", "").strip()
    if override:
        d = Path(override).expanduser().resolve()
    else:
        common = git_common_dir(start)
        d = (common / "genealogy-coord") if common else ((start or Path.cwd()) / ".genealogy-coord").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


def queue_path(start: Path | None = None) -> Path:
    return coord_dir(start) / "uncertain-handwriting.json"


def crops_dir(start: Path | None = None) -> Path:
    d = coord_dir(start) / "uncertain-crops"
    d.mkdir(parents=True, exist_ok=True)
    return d


@contextlib.contextmanager
def queue_lock(write: bool = False, start: Path | None = None):
    d = coord_dir(start)
    qfile = d / "uncertain-handwriting.json"
    lfile = d / "uncertain-handwriting.lock"
    with open(lfile, "a+", encoding="utf-8") as lf:
        if fcntl is not None:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:
            if qfile.is_file():
                try:
                    items = json.loads(qfile.read_text(encoding="utf-8"))
                except ValueError:
                    items = None
                if not isinstance(items, list):  # an empty start here would erase the whole queue
                    raise SystemExit(f"ERROR: {qfile.name} is damaged. Repair it or move it away, then try again.")
            else:
                items = []
            yield items
            if write:
                tmp = qfile.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                tmp.replace(qfile)
        finally:
            if fcntl is not None:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def extract_uncertain_tokens(line: str) -> list[str]:
    return UNCERTAIN_TOKEN_RE.findall(line or "")


def readings_from_tokens(tokens: list[str]) -> list[str]:
    readings: list[str] = []
    for tok in tokens:
        for part in tok[1:-1].split("|"):
            word = part.strip().strip("?").strip()
            if word and word not in readings and not re.match(r"illegible(:|$)", word, re.IGNORECASE):
                readings.append(word)
    return readings


def parse_box(box_str: str) -> tuple[float, float, float, float]:
    parts = [p.strip() for p in box_str.split(",") if p.strip()]
    if len(parts) != 4:
        raise ValueError("--box must be four comma-separated numbers: x,y,w,h (0..1 normalized or pixels)")
    vals = tuple(float(p) for p in parts)
    x, y, w, h = vals
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise ValueError("--box requires x>=0, y>=0, w>0, h>0")
    return x, y, w, h


def scan_file(path: str, queued_at: str = "") -> Path:
    """Where the scan of an item is: where it was when it was queued, or seen from this folder, or from the top of the repository."""
    if queued_at and Path(queued_at).is_file():
        return Path(queued_at)
    here = Path(path) if Path(path).is_absolute() else Path.cwd() / path
    if here.is_file():
        return here
    common = git_common_dir()
    return common.parent / path if common and (common.parent / path).is_file() else here


@functools.lru_cache(maxsize=512)
def _sha256(path: str, changed_at: int, size: int, file_number: int, written_at: int) -> str:
    """Read once: the desk asks often. A copy that keeps the size and the time of change (cp -p) is still another file,
    so the number of the file and the time of its last write count too."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for piece in iter(lambda: fh.read(1 << 20), b""):
            digest.update(piece)
    return digest.hexdigest()


def sha256_of(path: Path) -> str:
    """The SHA-256 of a file, or nothing when the file is not here."""
    try:
        seen = path.stat()
        return _sha256(str(path), seen.st_mtime_ns, seen.st_size, seen.st_ino, seen.st_ctime_ns) if path.is_file() else ""
    except OSError:
        return ""


def images_now(item: dict[str, Any]) -> dict[str, str]:
    """The hashes of the scan and of the better page copy of an item, as the files are now."""
    page = item.get("page_crop") or ""
    return {
        "image_sha256": sha256_of(scan_file(item["path"], item.get("image_file") or "")) if item.get("path") else "",
        "page_sha256": sha256_of(crops_dir() / page) if page else "",
    }


def image_changed(item: dict[str, Any]) -> str:
    """What to say when a file is not the one that was queued or, for a settled word, the one of the decision.

    Nothing for an item without a hash (from before this rule) and for a file that is not here.
    """
    settled = item.get("status") == "resolved"
    now = images_now(item)
    names = []
    for key, name in (("image_sha256", "the scan"), ("page_sha256", "the page copy")):
        was = item.get(f"resolved_{key}" if settled and f"resolved_{key}" in item else key)
        if was and now[key] and was != now[key]:
            names.append(name)
    return f"{' and '.join(names)} changed after {'this decision' if settled else 'the word was queued'}" if names else ""


def iiif_base(url: str) -> str:
    """The base address of the IIIF image of a page, checked. Only https, and nothing after the name of the image."""
    url = url.strip().removesuffix("/info.json").rstrip("/")
    if not re.fullmatch(r"https://[^\s/?#\"'<>\\]+(/[^\s?#\"'<>\\]+)+", url):
        raise ValueError(
            "--iiif must be the https:// base address of the IIIF image of this page: "
            "the address before /info.json, without ? or #"
        )
    return url


def citation(item: dict[str, Any], service: str, box: tuple[float, ...]) -> dict[str, Any]:
    """The IIIF address of the word, and a W3C Web Annotation that says what the word reads. Text only."""
    x, y, w, h = box
    pct = ",".join(f"{max(low, round(v * 100, 2)):g}" for v, low in ((x, 0), (y, 0), (min(w, 1 - x), 0.01), (min(h, 1 - y), 0.01)))
    region = f"{service}/pct:{pct}/max/0/default.jpg"
    settled = item.get("status") == "resolved"
    readings = [item.get("verified_reading") or ""] if settled else list(item.get("readings") or [])
    texts = [{"type": "TextualBody", "purpose": "describing", "format": "text/plain", "value": r} for r in readings]
    said = (
        f"Verdict: {item.get('verdict')}, by {item.get('verified_by')}."
        if settled
        else "Not settled: no person has read this word yet. The readings are guesses."
    )
    annotation: dict[str, Any] = {
        "@context": "http://www.w3.org/ns/anno.jsonld",
        "id": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, region + '|' + '|'.join(readings))}",
        "type": "Annotation",
        "motivation": "describing",
        "body": [
            *(texts if len(texts) == 1 else [{"type": "Choice", "items": texts}] if texts else []),
            {"type": "TextualBody", "purpose": "assessing", "format": "text/plain", "value": said},
        ],
        "target": {
            "type": "SpecificResource",
            "source": f"{service}/full/max/0/default.jpg",
            "selector": {
                "type": "FragmentSelector",
                "conformsTo": "http://www.w3.org/TR/media-frags/",
                "value": f"xywh=percent:{pct}",
            },
        },
    }
    if settled:
        annotation.update(creator={"type": "Person", "name": item.get("verified_by") or ""}, created=item.get("resolved_at") or "")
    return {"region": region, "annotation": annotation}


def crop_rects(
    box: tuple[float, float, float, float], iw: int, ih: int
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """(left, top, right, bottom) of the zoomed word and of the full line across the page."""
    x, y, w, h = box
    if max(box) <= 1.0:
        x, y, w, h = x * iw, y * ih, w * iw, h * ih
    if x >= iw or y >= ih:
        raise ValueError(f"--box starts outside the {iw}x{ih} image")
    w, h = max(8.0, w), max(8.0, h)

    def span(start: float, size: float, pad: float, limit: int) -> tuple[int, int]:
        lo = max(0, int(start - size * pad))
        return lo, max(lo + 1, min(limit, int(start + size * (1 + pad))))

    wx0, wx1 = span(x, w, 0.25, iw)
    wy0, wy1 = span(y, h, 0.45, ih)
    ly0, ly1 = span(y, h, 0.85, ih)
    return (wx0, wy0, wx1, wy1), (0, ly0, iw, ly1)


def crop_word_and_line(
    image_path: Path,
    box: tuple[float, float, float, float],
    word_out: Path,
    line_out: Path,
) -> tuple[bool, str]:
    """Generate tight word crop and horizontal line-context strip.

    Uses Pillow if installed; falls back cleanly to ImageMagick `magick` if present.
    The box counts from the upright page, as an image viewer shows it. Of a file with
    several pages, only the first is used. Never modifies the original scan.
    """
    if not image_path.is_file():
        return False, f"Image not found: {image_path}"

    try:
        from PIL import Image, ImageOps  # type: ignore
    except ImportError:
        Image = None
    if Image is not None:
        try:
            with Image.open(image_path) as raw:
                im = ImageOps.exif_transpose(raw)  # turn a phone photo upright
                if im.mode in ("CMYK", "YCbCr", "LAB", "HSV"):  # PNG cannot hold these
                    im = im.convert("RGB")
                for out, rect in zip((word_out, line_out), crop_rects(box, *im.size)):
                    im.crop(rect).save(out, format="PNG")
            return True, "pillow"
        except Exception as err:
            return False, f"Pillow crop failed: {err}"

    magick = shutil.which("magick") or shutil.which("convert")
    if not magick:
        return False, "No image cropper available (install Pillow or ImageMagick to auto-crop)"
    upright = [magick, f"{image_path}[0]", "-auto-orient"]
    try:
        dims = subprocess.check_output(
            [*upright, "-format", "%w %h", "info:"], stderr=subprocess.DEVNULL, text=True
        ).split()
        for out, (x0, y0, x1, y1) in zip((word_out, line_out), crop_rects(box, int(dims[0]), int(dims[1]))):
            crop = ["-crop", f"{x1 - x0}x{y1 - y0}+{x0}+{y0}", "+repage", "-colorspace", "sRGB"]
            subprocess.run([*upright, *crop, str(out)], check=True, stderr=subprocess.DEVNULL)
        return True, "imagemagick"
    except subprocess.CalledProcessError:
        return False, "ImageMagick crop failed: the image could not be read"
    except Exception as err:
        return False, f"ImageMagick crop failed: {err}"


def list_items(status: str = "open", start: Path | None = None) -> list[dict[str, Any]]:
    with queue_lock(write=False, start=start) as items:
        if status == "all":
            return list(items)
        return [x for x in items if x.get("status", "open") == status]


def cmd_add(args: argparse.Namespace) -> int:
    tokens = extract_uncertain_tokens(args.line)
    if not tokens:
        print(
            "ERROR: --line must contain explicit uncertainty markup such as "
            "[?Kampen], [Miller|Muller], or [illegible] (never silently guess).",
            file=sys.stderr,
        )
        return 2

    readings = [r.strip() for r in (args.readings or "").split("|") if r.strip()]
    if not readings:
        readings = readings_from_tokens(tokens)

    box_tuple: tuple[float, float, float, float] | None = None
    if args.box:
        try:
            box_tuple = parse_box(args.box)
        except ValueError as err:
            print(f"ERROR: {err}", file=sys.stderr)
            return 2
    try:
        iiif = iiif_base(args.iiif) if args.iiif else ""
    except ValueError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2

    raw_path = args.path.strip()
    img_path = Path(raw_path)
    resolved_img = scan_file(raw_path)
    rel_display = raw_path
    if img_path.is_absolute():
        try:
            rel_display = str(img_path.resolve().relative_to(Path.cwd().resolve()))
        except ValueError:
            rel_display = img_path.name

    with queue_lock(write=True) as items:
        uid = f"U{len(items) + 1:03d}"
        word_crop = ""
        line_crop = ""
        crop_note = ""
        if box_tuple is not None:
            cdir = crops_dir()
            w_out = cdir / f"{uid}-word.png"
            l_out = cdir / f"{uid}-line.png"
            ok, msg = crop_word_and_line(resolved_img, box_tuple, w_out, l_out)
            if ok:
                word_crop = w_out.name
                line_crop = l_out.name
            else:
                crop_note = msg

        entry = {
            "id": uid,
            "source_id": args.source_id.strip(),
            "path": rel_display,
            "line": args.line.strip(),
            "tokens": tokens,
            "readings": readings,
            "box": list(box_tuple) if box_tuple else None,
            "image_sha256": sha256_of(resolved_img),
            "image_file": str(resolved_img.resolve()) if resolved_img.is_file() else "",  # stays in this local queue
            "iiif": iiif,
            "word_crop": word_crop,
            "line_crop": line_crop,
            "note": (args.note or "").strip(),
            "who": args.who or os.environ.get("WHO") or "agent",
            "status": "open",
            "created_at": now_iso(),
            "verified_reading": "",
            "verdict": "",
            "verified_by": "",
            "resolved_at": "",
            "resolution_note": "",
        }
        items.append(entry)

    extra = f" (cropped {word_crop} + {line_crop})" if word_crop else (f" ({crop_note})" if crop_note else "")
    print(f"Queued uncertain handwriting [{uid}] on {entry['source_id']} ({', '.join(tokens)}){extra}")
    return 0


def cmd_page(args: argparse.Namespace) -> int:
    """Keep a JPEG of the whole page, from the best copy there is, with the place of the word on it."""
    source, target = Path(args.path).expanduser(), args.item_id.strip().upper()
    try:
        box = parse_box(args.box)
    except ValueError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    if not source.is_file():
        print(f"ERROR: Image not found: {source}", file=sys.stderr)
        return 2
    with queue_lock(write=True) as items:
        item = next((i for i in items if i.get("id") == target), None)
        if item is None:
            print(f"ERROR: Uncertain item '{args.item_id}' not found.", file=sys.stderr)
            return 2
        out = crops_dir() / f"{target}-page.jpg"
        tmp = out.with_suffix(".tmp.jpg")
        try:
            try:
                from PIL import Image, ImageOps  # type: ignore

                Image.MAX_IMAGE_PIXELS = 400_000_000  # a page of microfilm at full size
                with Image.open(source) as raw:
                    im = ImageOps.exif_transpose(raw)
                    if im.mode.startswith("I"):  # 16 bits: a plain conversion would turn nearly everything white
                        im = im.convert("I")
                        if im.getextrema()[1] > 255:
                            im = im.point(lambda v: v * (1 / 257) + 0)
                        im = im.convert("L")
                    im.convert("L" if im.mode in ("1", "L", "LA") else "RGB").save(tmp, "JPEG", quality=95)
            except ImportError:
                magick = shutil.which("magick") or shutil.which("convert")
                if not magick:
                    raise OSError("install Pillow or ImageMagick first") from None
                subprocess.run([magick, f"{source}[0]", "-auto-orient", "-quality", "95", str(tmp)], check=True, stderr=subprocess.DEVNULL)
            tmp.replace(out)
        except (OSError, ValueError, subprocess.CalledProcessError) as err:
            tmp.unlink(missing_ok=True)
            print(f"ERROR: The image could not be read: {err}", file=sys.stderr)
            return 2
        item.update(page_crop=out.name, page_box=list(box), page_sha256=sha256_of(out))
    print(f"[{target}] The desk shows {out.name} now ({out.stat().st_size // 1024} KB).")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    items = list_items(status=args.status)
    if args.json:
        print(json.dumps([{**it, "image_changed": image_changed(it)} for it in items], indent=2, ensure_ascii=False))
        return 0
    if not items:
        print(f"No {args.status} uncertain-handwriting items.")
        return 0
    for it in items:
        st = it.get("status", "open")
        cands = " | ".join(it.get("readings") or [])
        changed = image_changed(it)
        changed = f"  [{changed}: look again]" if changed else ""
        if st == "resolved":
            print(
                f"[{it['id']}] RESOLVED ({it.get('verdict')}) {it['source_id']} -> "
                f"{it.get('verified_reading')!r} (by {it.get('verified_by')}){changed}"
            )
        else:
            crops = " [cropped]" if it.get("word_crop") else ""
            print(
                f"[{it['id']}] OPEN {it['source_id']} ({it['path']}){crops}: "
                f"{it['line']}  (candidates: {cands}){changed}"
            )
    return 0


def cmd_resolve(args: argparse.Namespace) -> int:
    target = args.item_id.strip().lower()
    with queue_lock(write=True) as items:
        for it in items:
            if it.get("id", "").lower() == target:
                changed = image_changed(it)
                if changed and not args.image_changed_ok:
                    print(
                        f"ERROR: [{it['id']}] {changed}. The cropped pictures can show the old file. Look at the "
                        "file as it is now. If the reading holds there, run this again with --image-changed-ok.",
                        file=sys.stderr,
                    )
                    return 2
                it.update({f"resolved_{key}": value for key, value in images_now(it).items()})
                it["status"] = "resolved"
                it["verified_reading"] = args.reading.strip()
                it["verdict"] = args.verdict
                it["verified_by"] = args.by.strip()
                it["resolution_note"] = (args.note or "").strip()
                it["resolved_at"] = now_iso()
                print(
                    f"Resolved [{it['id']}] {it['source_id']} -> {it['verified_reading']!r} "
                    f"({it['verdict']}, by {it['verified_by']})"
                )
                return 0
    print(f"Uncertain item '{args.item_id}' not found.", file=sys.stderr)
    return 1


def _highlight_line(line: str) -> str:
    parts: list[str] = []
    last = 0
    for m in UNCERTAIN_TOKEN_RE.finditer(line):
        parts.append(html.escape(line[last : m.start()]))
        parts.append(f'<mark class="tok">{html.escape(m.group(0))}</mark>')
        last = m.end()
    parts.append(html.escape(line[last:]))
    return "".join(parts)


def _inline_png(path: Path) -> str:
    if not path.is_file():
        return ""
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def resolve_commands(item: dict[str, Any]) -> list[tuple[str, str]]:
    """(reading, ready command) for every competing reading, so the sheet never favors a guess."""
    here = Path(__file__).resolve()
    if (here.parent / "coord.py").is_file():
        prefix = "python3 tools/coord.py uncertain"
    else:
        prefix = f"python3 {here.name}"  # this file used on its own

    def choice(reading: str, verdict: str) -> tuple[str, str]:
        quoted = re.sub(r'([\\"$`])', r"\\\1", reading)
        return reading, f'{prefix} resolve {item["id"]} --reading "{quoted}" --verdict {verdict} --by owner'

    readings = [r for r in (item.get("readings") or []) if r.lower() != "illegible"]
    return [choice(r, "confirmed") for r in readings] + [
        choice("SOMETHING ELSE", "alternate"),
        choice("[illegible]", "still-illegible"),
    ]


def render_verification_html(items: list[dict[str, Any]], cdir: Path) -> str:
    cards: list[str] = []
    for it in items:
        uid = html.escape(it["id"])
        src_id = html.escape(it["source_id"])
        rel = html.escape(it["path"])
        line_html = _highlight_line(it.get("line", ""))
        cands = "".join(f'<span class="cand">{html.escape(r)}</span>' for r in (it.get("readings") or []))
        note_html = f'<p class="note">{html.escape(it["note"])}</p>' if it.get("note") else ""
        changed = image_changed(it)
        if changed:
            note_html += f'<p class="note"><strong>{html.escape(changed[0].upper() + changed[1:])}. The pictures here can show the old file. Look at the file as it is now.</strong></p>'
        w_uri = _inline_png(cdir / it["word_crop"]) if it.get("word_crop") else ""
        l_uri = _inline_png(cdir / it["line_crop"]) if it.get("line_crop") else ""
        imgs = ""
        if w_uri or l_uri:
            imgs = '<div class="crops">'
            if w_uri:
                imgs += f'<figure class="word"><figcaption>Zoomed uncertain word</figcaption><img src="{w_uri}" alt="Zoomed uncertain word for {src_id}"></figure>'
            if l_uri:
                imgs += f'<figure><figcaption>Full line context (compare scribe letterforms)</figcaption><img src="{l_uri}" alt="Line strip for {src_id}"></figure>'
            imgs += "</div>"
        cmds = "".join(
            f"<dt>{html.escape(reading)}</dt><dd><code>{html.escape(command)}</code></dd>"
            for reading, command in resolve_commands(it)
        )
        cards.append(
            f'<article class="card">'
            f'<header><span class="uid">{uid}</span><strong>{src_id}</strong>'
            f'<span class="meta">{rel} · flagged by {html.escape(it.get("who", "agent"))}</span></header>'
            f'<div class="line">{line_html}</div>'
            f'<div class="cands"><span class="lbl">Competing readings:</span>{cands}</div>'
            f"{note_html}{imgs}"
            f'<div class="cmd"><span class="lbl">Record what you read (click a command to select it):</span><dl>{cmds}</dl></div>'
            f"</article>"
        )

    body = "\n".join(cards) if cards else '<p class="empty">Zero open uncertain-handwriting items. Every flagged word is verified.</p>'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Human Handwriting Verification Sheet</title>
<style>
  :root {{
    color-scheme: light dark;
    --bg: #f6f5ef; --card: #fffefb; --ink: #14342d; --muted: #52625a;
    --line: #dbdacd; --tok-bg: #faebd2; --tok-ink: #7a3e0d; --code: #ecebe2;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #111816; --card: #18221f; --ink: #eee9dc; --muted: #9aa8a0;
      --line: #2a3a35; --tok-bg: #3b2a17; --tok-ink: #f3c485; --code: #202d29;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 28px 18px 48px; background: var(--bg); color: var(--ink); font: 400 15px/1.5 system-ui, -apple-system, sans-serif; }}
  main {{ max-width: 920px; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }}
  main > *, .card > * {{ min-width: 0; }}
  h1 {{ margin: 0; font: 500 28px/1.15 "Iowan Old Style", Georgia, serif; }}
  .sub {{ margin: 4px 0 8px; color: var(--muted); font-size: 14px; }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; }}
  .card header {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; }}
  .uid {{ font: 600 12px/1 ui-monospace, monospace; padding: 4px 7px; border-radius: 6px; background: var(--code); }}
  .meta {{ color: var(--muted); font-size: 13px; }}
  .line {{ font: 400 18px/1.45 "Iowan Old Style", Georgia, serif; padding: 8px 12px; border-radius: 9px; background: var(--bg); border: 1px solid var(--line); }}
  mark.tok {{ background: var(--tok-bg); color: var(--tok-ink); padding: 1px 6px; border-radius: 5px; font-weight: 600; }}
  .cands {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 13px; }}
  .cands .lbl {{ color: var(--muted); }}
  .cand {{ padding: 3px 9px; border-radius: 99px; border: 1px solid var(--line); background: var(--bg); font-weight: 500; }}
  .note {{ margin: 0; font-size: 13.5px; color: var(--muted); }}
  .crops {{ display: flex; flex-direction: column; gap: 10px; }}
  figure {{ margin: 0; border: 1px solid var(--line); border-radius: 10px; padding: 10px; background: var(--bg); }}
  figcaption {{ font-size: 12px; color: var(--muted); margin-bottom: 6px; }}
  figure img {{ max-width: 100%; height: auto; display: block; border-radius: 4px; }}
  figure.word img {{ width: min(100%, 420px); }}
  .cmd {{ background: var(--code); padding: 10px 12px; border-radius: 8px; }}
  .cmd .lbl {{ font-size: 12px; color: var(--muted); }}
  .cmd dl {{ margin: 6px 0 0; display: grid; grid-template-columns: fit-content(30%) minmax(0, 1fr); gap: 7px 14px; align-items: baseline; }}
  .cmd dt {{ font-size: 13.5px; font-weight: 600; overflow-wrap: anywhere; }}
  .cmd dd {{ margin: 0; }}
  .cmd code {{ font: 12px/1.5 ui-monospace, monospace; overflow-wrap: anywhere; user-select: all; -webkit-user-select: all; cursor: pointer; }}
  .empty {{ padding: 28px; text-align: center; color: var(--muted); border: 1px dashed var(--line); border-radius: 12px; }}
</style>
</head>
<body>
<main>
  <div>
    <h1>Human Handwriting Verification Sheet</h1>
    <p class="sub">Inspect the raw ink strokes first before favoring any suggested place or surname. Compare uncertain letters against known words on the same handwritten line.</p>
  </div>
  {body}
</main>
</body>
</html>
"""


def cmd_sheet(args: argparse.Namespace) -> int:
    items = list_items(status=args.status)
    cdir = crops_dir()
    out_path = Path(args.out).expanduser().resolve() if args.out else (coord_dir() / "uncertain-review.html")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_verification_html(items, cdir), encoding="utf-8")
    print(f"Wrote verification sheet ({len(items)} items) -> {out_path}")
    return 0


def cmd_cite(args: argparse.Namespace) -> int:
    """Print where the word is on the archive's own image, and the reading as a W3C Web Annotation."""
    target = args.item_id.strip().lower()
    item = next((i for i in list_items("all") if i.get("id", "").lower() == target), None)
    if item is None:
        print(f"ERROR: Uncertain item '{args.item_id}' not found.", file=sys.stderr)
        return 2
    address = args.iiif or item.get("iiif") or ""
    if not address:
        print(
            f"ERROR: [{item['id']}] has no IIIF address. Add --iiif with the https:// base address of the IIIF "
            "image of this page (the address before /info.json).",
            file=sys.stderr,
        )
        return 2
    try:
        service = iiif_base(address)
        box = parse_box(args.box) if args.box else tuple(item.get("box") or ())
    except ValueError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    if len(box) != 4 or max(box) > 1.0 or box[0] >= 1 or box[1] >= 1:
        print(
            f"ERROR: [{item['id']}] needs its box as shares of the page (0..1), because the image of the archive "
            "can have another size than your file. Add --box x,y,w,h, for example --box 0.31,0.42,0.08,0.03.",
            file=sys.stderr,
        )
        return 2
    found = citation(item, service, box)
    if args.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
    else:
        print(f"The word of [{item['id']}] on the image of the archive (a link for a person; nothing was opened):")
        print(found["region"])
        print("\nThe reading as a W3C Web Annotation:")
        print(json.dumps(found["annotation"], indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)

    a = sub.add_parser("add", help="flag an uncertain handwritten word/place for human verification")
    a.add_argument("source_id", help="source/scan ID (e.g. VR12)")
    a.add_argument("path", help="repo-relative path to the scan image")
    a.add_argument("--line", required=True, help="transcribed line containing [?word], [a|b], or [illegible]")
    a.add_argument("--readings", help="pipe-separated competing readings, e.g. 'Kampen|Kemp'")
    a.add_argument("--box", help="optional crop box 'x,y,w,h' (normalized 0..1 or pixels) to auto-crop word + line")
    a.add_argument("--note", help="context on the ink ambiguity or local abbreviation")
    a.add_argument("--who", help="agent/thread identifier")
    a.add_argument("--iiif", help="https:// base address of the IIIF image of this page, so that `cite` can point at the word")

    a = sub.add_parser("page", help="give an item a better copy of the whole page, such as the full-size original")
    a.add_argument("item_id", help="queue ID (e.g. U001)")
    a.add_argument("path", help="the image file; JP2 and TIFF are fine")
    a.add_argument("--box", required=True, help="the word on this image: 'x,y,w,h' (normalized 0..1 or pixels)")

    a = sub.add_parser("list", help="list flagged uncertain-handwriting items")
    a.add_argument("--status", choices=["open", "resolved", "all"], default="open")
    a.add_argument("--json", action="store_true")

    a = sub.add_parser("resolve", help="record the human-verified reading for a flagged item")
    a.add_argument("item_id", help="queue ID (e.g. U001)")
    a.add_argument("--reading", required=True, help="verified reading (or '[illegible]' if unreadable)")
    a.add_argument("--verdict", choices=["confirmed", "alternate", "still-illegible"], default="confirmed")
    a.add_argument("--by", default="owner", help="human verifier label")
    a.add_argument("--note", help="paleographic notes")
    a.add_argument("--image-changed-ok", action="store_true", help="the file changed after the word was queued, and the reading holds for the file as it is now")

    a = sub.add_parser("sheet", help="generate a self-contained HTML review sheet with cropped word + line images")
    a.add_argument("--status", choices=["open", "resolved", "all"], default="open")
    a.add_argument("--out", help="output HTML path (defaults to <coord-dir>/uncertain-review.html)")

    a = sub.add_parser("cite", help="print the IIIF address of the word and a W3C Web Annotation with the reading (text only)")
    a.add_argument("item_id", help="queue ID (e.g. U001)")
    a.add_argument("--iiif", help="the IIIF base address, for an item that was queued without one")
    a.add_argument("--box", help="the word as shares of the page 'x,y,w,h' (0..1), when the item holds none or holds pixels")
    a.add_argument("--json", action="store_true")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "add": cmd_add,
        "page": cmd_page,
        "list": cmd_list,
        "resolve": cmd_resolve,
        "sheet": cmd_sheet,
        "cite": cmd_cite,
    }
    return handlers[args.action](args)


if __name__ == "__main__":
    sys.exit(main())
