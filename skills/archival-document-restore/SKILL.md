---
name: archival-document-restore
description: Clean up, upscale and OCR historical scans, photos and newspapers locally. Never use generative AI on handwriting, dates or print.
---

# Archival Document Restore Skill

Use this skill when cleaning, deskewing, enhancing, upscaling, or adding searchable OCR text layers to historical scans, portraits, manuscripts, and newspaper PDFs. Everything runs **100% locally** so private family records never leave the researcher's machine.

## Non-Negotiable Archival Rules

1. **Never overwrite untouched originals.** Store raw archival scans in an immutable folder (e.g., `media/Scans/` or `originals/`) and place enhanced derivatives in a separate directory (e.g., `media/Enhanced/`) alongside an **Original / Enhanced** comparison view.
2. **Never use generative AI on handwriting, dates, or printed text.** Local neural super-resolution (`SwinIR` / `RealESRGAN`) is strictly for photographs, postcards, and paintings. Handwritten civil registers, census sheets, ship manifests, and microfilm newspaper clippings MUST use **deterministic optical cleanup only** so zero letters, numbers, or diacritics are ever hallucinated.
3. **Preserve aspect ratios for annotated documents.** If your archive stores normalized bounding boxes or "find the entry" coordinates (`[x, y, w, h]`), allow uniform scaling (`2×`, `4×`) only — block cropping or rotation unless coordinates are explicitly updated.
4. **Always stage and visually inspect 100% crops before promoting.** Never batch-promote enhanced scans without inspecting both the full frame and zoomed detail crops side by side against the untouched original.
5. **Respect 1-bit microfilm portraits.** Heavily thresholded 1-bit newspaper halftones have already discarded facial tone at capture time. Check the source archive for a grayscale TIFF/JP2 first; never overwrite a primary portrait with an AI-invented face.
6. **A correction step may not change a name, a date or a number by itself.** When a model or a spelling tool corrects OCR text, keep the raw text and compare the two: `python3 tools/reading.py changes raw.txt corrected.txt`. Every changed name, date, number or marked word (`[?x]`, `[a|b]`, `[illegible]`) goes to a person, who looks at the scan. The other changes are counted only.

---

## Preset Selection Matrix

See [`references/presets.md`](references/presets.md) for pipeline parameters and local model notes:

| Preset | Record Type | Generative AI? | Core Pipeline |
| --- | --- | --- | --- |
| **`manuscript`** | Handwritten church/civil registers, census pages, ship manifests | **No (deterministic only)** | Border-masked illumination leveling, iron-gall-weighted contrast (blue channel blend for brown ink on warm paper), gentle background denoise, warm-paper preservation. |
| **`clipping`** | Low-res 1-bit / microfilm newspaper clippings | **No (deterministic only)** | Microfilm uneven-background leveling, JPEG ringing suppression, punctuation-safe isolated speck removal (`<= 4px` isolated dust only), 2× Lanczos supersampling. |
| **`newspaper-ocr`** | Full-page historical newspaper PDFs | **No (invisible text layer)** | `ocrmypdf --skip-text --optimize 1 --output-type pdf` via [`scripts/ocr_pdfs.py`](scripts/ocr_pdfs.py) — makes pages searchable without altering scanned pixels. |
| **`photo-upscale`** | Low-res historical photographs, postcards, paintings | Local SR only (`SwinIR-M` / `RealESRGAN_x2plus`) | Auto-detect monochrome so RGB models never introduce rainbow chroma; tiled 512px inference; blend with Lanczos to prevent waxy/plastic skin. |
| **`print-photo`** | Phone photos of physical prints & Polaroids | Light grain-preserving 2× blend (`0.28–0.30`) | Perspective rectification, robust color-fade recovery or open-shadow B&W lift, and luminance grain preservation (no heavy spatial denoising). |

---

## Searchable OCR for Newspaper PDFs (Included Stdlib Wrapper)

Requires `ocrmypdf` and `tesseract` on this computer. The person installs them with the [OCRmyPDF installation guide](https://ocrmypdf.readthedocs.io/en/latest/installation.html):

`SKILL_FOLDER` is the folder that holds this `SKILL.md`. In Claude Code that is `${CLAUDE_SKILL_DIR}`. This needs the person's own computer.

```bash
# Preview which PDFs would be processed
python3 SKILL_FOLDER/scripts/ocr_pdfs.py --dry-run media/Newspapers/

# Add invisible searchable text layer (automatically skips PDFs that already have text)
python3 SKILL_FOLDER/scripts/ocr_pdfs.py media/Newspapers/1895-06-12-p1.pdf

# Deskew pages safely (copies untouched originals into ./originals/ before deskewing)
python3 SKILL_FOLDER/scripts/ocr_pdfs.py --deskew --backup-dir ./originals media/Newspapers/
```

---

## Visual QA Checklist (Mandatory Before Promoting)

- **Manuscripts:** Faded iron-gall strokes are cleaner, zero ink strokes disappeared or appeared, and dark scanner margins have no white halo artifacts.
- **Clippings:** Every surname, numeral, and punctuation mark matches the untouched original character-for-character.
- **Photos:** JPEG blocks are gone, faces and textiles retain authentic analog texture (not airbrushed/plastic), and printed captions remain legible and faithful.
