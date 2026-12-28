# Ethical Access Guide: Library of Congress Archives for AI Agents

This guide explains **why** standard scripts hit `HTTP 403` Cloudflare challenges on `www.loc.gov`, how to obtain **official, sanctioned allowlist access**, and how to use zero-Cloudflare official Library of Congress data channels responsibly.

---

## 1. Why `www.loc.gov` Blocks Cold Automated Requests

In 2025–2026, the Library of Congress folded the standalone *Chronicling America* website into `www.loc.gov/collections/chronicling-america/` and tightened Cloudflare bot protection in front of `www.loc.gov` and `tile.loc.gov/storage-services/`.

As documented in [`LibraryOfCongress/data-exploration#88`](https://github.com/LibraryOfCongress/data-exploration/issues/88):
- Even polite, first-request scripts using `?fo=json` receive `HTTP 403` with `cf-mitigated: challenge` (`"Just a moment..."`).
- `www.loc.gov` has **no** self-service API key or user login tier (unlike `api.congress.gov`).
- **Do not** attempt to evade Cloudflare with headless stealth browsers, TLS fingerprint spoofing, proxy pools, or cookie extraction. That violates site security controls and puts public cultural-heritage infrastructure at risk.

---

## 2. How to Request an Official LoC `User-Agent` Allowlist Exception

The Library of Congress **Computational Data Services** team issues official `User-Agent` allowlist exceptions for legitimate non-commercial and scholarly research (confirmed on `LibraryOfCongress/data-exploration#88` and in live responses from the team):

> **Status on 28 December 2026:** the web form says “This form is temporarily unavailable. Please check back later.” That is only the request form, not the Library’s collections. Send **one** email (option A) and wait for the answer. Do not reload the form, send the email again, or probe `www.loc.gov` to see if something changed. The channels in section 1 that need no permit work in the meantime. If you have a `LOC_USER_AGENT` already, nothing changes: stay at 1 request in 5 seconds or slower.

### Option A: Email Computational Data Services directly
Send an email to **`compdataservices@ask.loc.gov`** from your real email address:

- **Subject:** `Request for loc.gov JSON API User-Agent allowlist exception (non-commercial research)`
- **Body:**
  > Hello Computational Data Services team,
  >
  > I am conducting private, non-commercial historical research using the documented `www.loc.gov` JSON API (`?fo=json`, including Chronicling America). Cold requests currently receive HTTP 403 (`cf-mitigated: challenge`).
  >
  > Could you please issue an allowlisted User-Agent value for my research script? My client enforces <= 1 request per 5 seconds (well within LoC's documented rate limits) and trips a 1-hour circuit breaker on any HTTP 403 or 429 response.
  >
  > Thank you!

### Option B: Submit via the Ask a Librarian web form, when it is open again
1. Open **`https://ask.loc.gov/dataservices`** and start a new question.
2. Under **"I have a question about"**, select **`loc.gov JSON/YAML API`**.
3. Paste a concise version of the request above (the web form enforces a character limit) and include your email address.

### After LoC Replies
1. LoC's Computational Data Services team replies with a **custom per-user `User-Agent` value** (typically formatted as `you@example.com <issued-token>`), sample `curl`/Python snippets, and a link to LoC's rate limits ([`https://www.loc.gov/apis/json-and-yaml/working-within-limits/`](https://www.loc.gov/apis/json-and-yaml/working-within-limits/)).
2. **Treat the issued string as a secret credential.** Save it only in your local, git-ignored `.env` file (`chmod 600 .env`) and never commit it or echo it in logs:
   ```bash
   LOC_USER_AGENT="you@example.com <issued-token-from-loc>"
   ```
3. If your local `coord.py` previously locked `www.loc.gov` after an earlier challenge, clear the lock first:
   ```bash
   python3 tools/coord.py turn clear www.loc.gov
   python3 tools/coord.py turn clear loc.gov
   ```
4. Verify live access (`doctor` always redacts `LOC_USER_AGENT` completely):
   ```bash
   python3 scripts/loc_archive_cli.py doctor --probe --probe-loc-api
   python3 scripts/loc_archive_cli.py loc-api --item-id sanborn08131_011
   python3 scripts/loc_archive_cli.py chronam --query "Dubuque" --state Iowa --date-from 1880 --date-to 1885 --limit 3
   ```
5. **Tip on heavy traffic:** `www.loc.gov` may occasionally return a transient, non-Cloudflare `HTTP 503` under heavy load. `loc_archive_cli.py` sends `Accept: application/json`, uses a 45-second timeout, and performs one polite 6-second retry on non-Cloudflare `503` responses while still tripping the 1-hour breaker immediately on any Cloudflare challenge or `429`.

---

## 3. Free 10-Second Unlock: DPLA API Key (`api.dp.la`)

The **Digital Public Library of America** aggregates millions of records from the Library of Congress alongside U.S. state libraries, universities, and historical societies with **zero Cloudflare challenges**.

1. Request a free API key directly from your terminal:
   ```bash
   curl -X POST https://api.dp.la/v2/api_key/you@example.com
   ```
2. Copy the 32-character key from the email into your git-ignored `.env`:
   ```bash
   DPLA_API_KEY="your_32_character_key_here"
   ```
3. Verify:
   ```bash
   python3 scripts/loc_archive_cli.py dpla --provider "Library of Congress" --query "Sanborn" --limit 5
   ```

---

## 4. Official Zero-Cloudflare LoC Channels (Work Immediately, No Key Required)

| Service | Endpoint | Coverage | Notes |
| --- | --- | --- | --- |
| **Sanborn Maps AWS Open Data S3** | `https://loc-sanborn-maps.s3.us-west-2.amazonaws.com/` | 50,600 maps, 440,048 JPEGs | Managed by `LC-Labs@loc.gov` on AWS Registry of Open Data (`us-west-2`). Organized in `maps-by-state/<State>/data/<sanborn_id>_<sheet>.jpg`. |
| **LC Labs Data Packages** | `https://data.labs.loc.gov/packages/` | 90,414 digitized books, 3,511 phone directory reels (1891–1988), city directory inventories, 39,526 stereographs (1850s–1924), 2,610 free-to-use sets | Direct HTTPS CSV/JSON/ZIP packages. Cache `metadata.csv` locally to search offline. |
| **LoC IIIF Image API** | `https://tile.loc.gov/image-services/iiif/` | High-resolution page, map, and photo JPEGs | Open without Cloudflare even when `tile.loc.gov/storage-services/` PDFs are challenged. |
| **LoC SRU Bibliographic Catalog** | `https://lx2.loc.gov/sru/lcdb` | Full MARC21 catalog | Standard SRU 1.1 XML search (`dc.title`, `dc.creator`, `dc.subject`, `dc.anywhere`). |
| **LoC Linked Data Service** | `https://id.loc.gov/authorities/` | Names, Subjects, Geographic Areas | Fast JSON `suggest2` endpoint for canonical authority URIs. |
| **Internet Archive LoC Mirror** | `collection:library_of_congress` | 166,479+ digitized LoC items | Open search API + full-text inside-book OCR (`inside.php`). |
| **Harvard `AmericanStories`** | Hugging Face `dell-research-harvard/AmericanStories` | ~20M Chronicling America newspaper pages (1770–1964) | CC-BY-4.0 layout-parsed article OCR in per-year `.tar.gz` archives (~1–5 GiB per year). |

---

## 5. Rate-Limit & Multi-Agent Etiquette

- **Pace every host:** Keep `www.loc.gov` requests at **>= 5 seconds apart** (`<= 12 req/min`, safely under LoC's 20 req/min limit) and `tile.loc.gov` IIIF requests at **>= 2 seconds apart**.
- **Cache bulk metadata once:** Download `sanborn_metadata.csv` (~68 MB) or LC Labs `metadata.csv` files once into `.cache/loc-archive/` and query them locally instead of re-fetching.
- **Coordinate across concurrent agents:** If multiple AI agents run in parallel (e.g., across Git worktrees), share one `.cache/loc-archive/` directory so `rate_state.json` enforces per-host turn-taking and circuit breakers across all agents.
- **Honor `403` and `429` immediately:** Stop for 1 hour (`BREAKER_COOLDOWN_SECONDS = 3600`) rather than retrying in a tight loop.

---

## 6. Provenance, Rights & Citations

Always preserve primary provenance when saving any LoC item:
- Record the canonical permalink (`https://www.loc.gov/item/<id>/` or `https://lccn.loc.gov/<lccn>`), collection name, date, and rights advisory from the metadata record.
- Check the `Rights` / `access_restricted` fields before republishing images; most pre-1929 U.S. Sanborn maps, stereographs, and Chronicling America pages are in the public domain, while some post-1928 items carry restrictions.
- Never treat an OCR snippet or metadata index entry as final proof without inspecting the original scan image (via `sanborn --download-dir` or `iiif --download`).
