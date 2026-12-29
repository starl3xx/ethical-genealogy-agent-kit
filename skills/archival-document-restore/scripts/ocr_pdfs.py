#!/usr/bin/env python3
"""Batch-add invisible searchable OCR text layers to historical newspaper PDFs.

Wraps `ocrmypdf` cleanly without altering original scanned pixels. Optionally
archives untouched copies before `--deskew` and enforces a configurable
file-size cap (default 25 MiB for edge-hosted archives).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def collect_pdfs(inputs: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser().resolve()
        if p.is_dir():
            found.extend(sorted(p.glob("*.pdf")))
        elif p.is_file() and p.suffix.lower() == ".pdf":
            found.append(p)
    return sorted(set(found))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="PDF file(s) or directory(ies) containing PDFs.")
    parser.add_argument("--lang", default="eng", help="Tesseract language code(s), e.g., eng or eng+nld (default: eng).")
    parser.add_argument("--deskew", action="store_true", help="Deskew tilted pages (backs up originals first).")
    parser.add_argument(
        "--backup-dir",
        default="./originals/pdf-backups",
        help="Directory for untouched originals when --deskew is enabled.",
    )
    parser.add_argument(
        "--max-mb",
        type=float,
        default=25.0,
        help="Skip replacing a PDF if OCR output exceeds this size in MiB (0 disables cap; default: 25).",
    )
    parser.add_argument("--dry-run", action="store_true", help="List PDFs that would be processed without modifying files.")
    args = parser.parse_args(argv)

    if not args.dry_run and shutil.which("ocrmypdf") is None:
        print("ocrmypdf not found. Install it with the guide at https://ocrmypdf.readthedocs.io/en/latest/installation.html", file=sys.stderr)
        return 1

    pdfs = collect_pdfs(args.paths)
    if not pdfs:
        print("No PDF files found.")
        return 0

    max_bytes = int(args.max_mb * 1024 * 1024) if args.max_mb > 0 else 0
    backup_dir = Path(args.backup_dir).expanduser().resolve()

    for pdf in pdfs:
        if args.dry_run:
            print(f"[dry-run] Would OCR: {pdf.name}")
            continue

        if args.deskew:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup = backup_dir / pdf.name
            if not backup.exists():
                shutil.copy2(pdf, backup)

        with tempfile.TemporaryDirectory() as tmp:
            out_pdf = Path(tmp) / pdf.name
            cmd = [
                "ocrmypdf",
                "--skip-text",
                "--language",
                args.lang,
                "--optimize",
                "1",
                "--output-type",
                "pdf",
            ]
            if args.deskew:
                cmd.append("--deskew")
            cmd.extend([str(pdf), str(out_pdf)])
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 and out_pdf.is_file():
                if max_bytes and out_pdf.stat().st_size >= max_bytes:
                    print(f"SKIP {pdf.name}: OCR output exceeded {args.max_mb:g} MiB limit", file=sys.stderr)
                    continue
                shutil.move(str(out_pdf), str(pdf))
                print(f"OCR complete: {pdf.name}")
            elif proc.returncode == 6:
                print(f"Already has text layer: {pdf.name}")
            else:
                print(f"FAILED ({proc.returncode}) {pdf.name}: {proc.stderr.strip()}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
