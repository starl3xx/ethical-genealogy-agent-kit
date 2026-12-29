# Archival Restoration Presets & Pipeline Reference

All enhancement runs **locally** (Apple Silicon MPS, CUDA, or CPU) so private family photographs and primary records are never uploaded to third-party cloud enhancers.

## Deterministic Presets (Zero Generative AI — Safe for Primary Text Records)

### `manuscript` (Civil Registers, Parish Books, Census Sheets, Ship Manifests)
1. **Dark scanner border protection:** Flood-fill dark outer scanner margins (`L < 45` connected to image edges) and mask them so illumination leveling never produces glowing halos around book bindings.
2. **Iron-gall luminance extraction:** Weight the blue channel higher when separating faded brown/sepia iron-gall ink from yellowed paper.
3. **Smooth local illumination leveling:** Estimate background lighting via border-filled morphological closing plus a large Gaussian kernel, then divide out page shadows and fold creases.
4. **Controlled ink deepening:** Apply subtle local contrast (CLAHE) and background-only denoising so pen hairlines remain sharp.
5. **Paper tone reconstruction:** Offer `warm` (archival parchment default), `neutral`, or `bright` paper tones while restoring masked border pixels verbatim.

### `clipping` (1-Bit & Grayscale Microfilm Newspaper Clippings)
1. **Background leveling & halo suppression:** Normalize uneven microfilm illumination and suppress bright JPEG ringing halos around letters.
2. **Punctuation-safe despeckling:** Remove isolated connected components (`<= 4px` area and spatially distant from neighboring text strokes) while preserving periods, commas, hyphens, and dots over `i`/`j`.
3. **Typography-safe supersampling:** Upsample 2× via Lanczos, apply edge-preserving smoothing to soften 1-bit staircase edges, and finish with crisp ink curves.

### `newspaper-ocr` (Full-Page Archival PDFs)
- Wraps `ocrmypdf --skip-text --optimize 1 --output-type pdf`.
- Leaves original scanned pixels untouched while embedding an invisible, copyable, searchable text layer.
- Enforce a maximum file-size guardrail (e.g., `< 25 MB`) if hosting static assets on edge platforms such as Cloudflare Workers.

---

## Local Photographic Presets (Strictly for Photographs, Postcards & Paintings)

Never run these models on handwritten manuscripts, typed indices, vital certificates, or newspaper columns.

| Model Key | Typical Weights | Native Scale | Best Use |
| :--- | :--- | :---: | :--- |
| `swinir` | `SwinIR-M` (4× real-SR) | 4× | Clean JPEG deblocking with faithful structure; downsample to 2× to avoid painterly oversharpening. |
| `realesrgan-x2` | `RealESRGAN_x2plus` | 2× | Gentle 2× upscale retaining photographic grain. |
| `nmkd-siax` | `4x_NMKD-Siax_200k` | 4× | Very soft prints or historical engravings/paintings needing stronger edge definition. |

### Monochrome & Grain Safeguards
- **Auto-detect B&W / sepia photographs** before running RGB models so they never introduce phantom color tinting or rainbow chroma fringes.
- **Preserve analog film grain on physical prints (`print-photo`):** Avoid aggressive spatial denoising; blend a clean Lanczos4 base with a light (`0.25–0.30`) 2× super-resolution pass and retain high-frequency luminance grain so faces, hair, and fabric never look plastic.
- **Open-shadow B&W grading:** Lift crushed shadows gently around eyes and dark clothing (`floor ~28`, `ceiling ~244`) rather than applying harsh histogram clipping.
