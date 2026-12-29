---
name: library-of-congress-ethical-access
description: Ethical, zero-dependency workflow and Python CLI for autonomous AI agent access to Library of Congress archives (Sanborn Maps AWS S3, LC Labs Open Data Packages, SRU MARC21 Catalog, Linked Data, IIIF Images, DPLA, Internet Archive LoC mirror, Harvard AmericanStories Chronicling America OCR, and official User-Agent allowlisted www.loc.gov JSON API access) without ever bypassing Cloudflare, CAPTCHAs, or rate limits.
---

# Library of Congress Ethical Access Skill

Use this skill whenever an AI agent needs to search, verify, or download materials from the **Library of Congress (LoC)** — including **Chronicling America** historic newspapers, **Sanborn Fire Insurance Maps**, **Selected Digitized Books**, **Telephone & City Directories**, **Stereograph Cards**, **Prints & Photographs**, and **MARC21 catalog records** — cleanly and ethically.

## Hard Ethical & Anti-Bypass Firewall (NEVER Violate)

1. **Never bypass Cloudflare, WAF challenges, or CAPTCHAs.** Do not use TLS impersonation (`curl_cffi`), stealth headless browsers, CAPTCHA solvers, proxy rotation, or `cf_clearance` cookie extraction/replay to evade `HTTP 403` / `cf-mitigated: challenge` responses on `www.loc.gov` or `tile.loc.gov/storage-services/`.
2. **Use official, zero-Cloudflare channels first.** Most genealogical and historical tasks can be answered completely via LoC's official AWS Open Data S3 bucket, LC Labs Open Data packages, SRU Catalog API, IIIF Image API, DPLA, Internet Archive, and Harvard `AmericanStories` — with zero bot friction.
3. **Request an official User-Agent allowlist before hitting `www.loc.gov`.** LoC's Computational Data Services team issues official Cloudflare `User-Agent` exceptions by email (`compdataservices@ask.loc.gov`). Its web form (`https://ask.loc.gov/dataservices`) was closed on 28 December 2026, so a person sends **one** email and waits. Never reload the form, repeat the email, or probe `www.loc.gov` to see if something changed: use the zero-Cloudflare channels in the meantime. Until `LOC_USER_AGENT` is issued and saved in a git-ignored `.env` file (`chmod 600`), the CLI refuses direct `www.loc.gov` requests.
4. **Respect pacing and circuit breakers.** Enforce at least **5 seconds** between requests to `www.loc.gov` (well under LoC's documented 20 req/min JSON cap). Any `HTTP 403` challenge or `HTTP 429` immediately trips a **1-hour per-host circuit breaker** and stops without retrying.
5. **Protect secrets and personal identity.** Keep `LOC_USER_AGENT` (which includes a contact email) and `DPLA_API_KEY` strictly inside a git-ignored `.env` file (`chmod 600`). Never commit `.env`, API keys, or contact emails to Git, logs, or PRs.
6. **Verify downloaded media.** Always check image magic bytes (built into `--download` / `--download-dir`) so HTML error pages are never saved as `.jpg`/`.png`.

---

## Decision Router: Pick the Right Sanctioned Channel

| What you need | Subcommand | Host / Source | Key or Allowlist? |
| --- | --- | --- | --- |
| **Sanborn Fire Insurance Maps** (50,600 maps, 440,048 JPEGs) | `sanborn` | `loc-sanborn-maps.s3.us-west-2.amazonaws.com` (official LoC AWS Open Data) | None |
| **Digitized Books** (90k books + 84k full texts), **Telephone/City Directories**, **Stereographs** (39k views), **Free to Use Sets** | `labs` | `data.labs.loc.gov` (official LC Labs Data Packages) | None |
| **Full LoC Bibliographic Catalog** (books, maps, newspapers, manuscripts) | `sru` | `lx2.loc.gov/sru/lcdb` (official MARC21 SRU API) | None |
| **Standardized Subject / Name / Place Headings** | `id-suggest` | `id.loc.gov` (official LoC Linked Data Service) | None |
| **High-Res LoC Page / Map / Photo Images** | `iiif` | `tile.loc.gov/image-services/iiif` (official IIIF Image API) | None |
| **LoC + U.S. State Library & Historical Society Collections** | `dpla` | `api.dp.la/v2/items` (DPLA API v2) | Free `DPLA_API_KEY` |
| **Digitized LoC Books & Inside-Book Full-Text OCR** (166k+ items) | `ia-loc` | `archive.org` (`collection:library_of_congress`) | None |
| **Chronicling America Newspaper OCR** (1770–1964, ~20M pages) without `www.loc.gov` | `american-stories` | Hugging Face `dell-research-harvard/AmericanStories` (CC-BY-4.0) | None (optional `HF_TOKEN`) |
| **Live `www.loc.gov` JSON API & Chronicling America Search** | `loc-api`, `chronam` | `www.loc.gov` (`?fo=json`) | Approved `LOC_USER_AGENT` |

---

## Quick Start Commands

All commands run with standard Python 3.10+ (`python3 scripts/loc_archive_cli.py ...`) — no `pip install` needed.

### 1. Check configuration, cache, and live open endpoints
```bash
python3 scripts/loc_archive_cli.py doctor --probe
```

### 2. Search & download Sanborn Fire Insurance Maps (AWS S3 Open Data)
```bash
# First run caches the 68 MB metadata.csv locally; subsequent queries finish in <0.5s
python3 scripts/loc_archive_cli.py sanborn --state Iowa --city Dubuque --year-from 1880 --year-to 1910

# List every JPEG sheet in a map volume directly from S3
python3 scripts/loc_archive_cli.py sanborn --list-sheets sanborn02552_004 --state Iowa

# Download verified JPEGs (sheet 1 is usually the Key/Index Map)
python3 scripts/loc_archive_cli.py sanborn --list-sheets sanborn02552_004 --state Iowa \
  --download-dir ./sanborn_sheets --max-sheets 3
```

### 3. Search LC Labs Open Data Packages
```bash
python3 scripts/loc_archive_cli.py labs list
python3 scripts/loc_archive_cli.py labs digitized-books --query "county history Iowa" --limit 15
python3 scripts/loc_archive_cli.py labs telephone --state "New York" --city Brooklyn --year-from 1910 --year-to 1930
python3 scripts/loc_archive_cli.py labs stereographs --query "Philadelphia street" --limit 10
```

### 4. Search the official LoC SRU Catalog & fetch IIIF Images
```bash
python3 scripts/loc_archive_cli.py sru --title "History of Jasper County" --limit 10
python3 scripts/loc_archive_cli.py id-suggest --scheme geographicAreas --query "Iowa"
python3 scripts/loc_archive_cli.py iiif "service:sgp:sgpbatches:batch_dlc_anacostia_ver01:data:sn84025948:0023728866A:1942081001:0202" \
  --size pct:25 --download ./page_preview.jpg
```

### 5. Search DPLA & Internet Archive LoC Mirror
```bash
# Uses DPLA_API_KEY from .env
python3 scripts/loc_archive_cli.py dpla --provider "Library of Congress" --query "Iowa map" --limit 10

# Search 166k+ digitized LoC items on Internet Archive + inside-book full-text OCR
python3 scripts/loc_archive_cli.py ia-loc --query "county history" --year-from 1870 --year-to 1920 --limit 10
python3 scripts/loc_archive_cli.py ia-loc --fulltext-item 5centcityrailroa01newy --query "Brooklyn"
```

### 6. Chronicling America via Harvard `AmericanStories` (zero Cloudflare) or Allowlisted `www.loc.gov`
```bash
# List available yearly tarballs (1770-1964) and check exact file sizes before downloading
python3 scripts/loc_archive_cli.py american-stories --list-years --year-from 1880 --year-to 1900

# Download one specific year tarball to local cache and search articles locally
python3 scripts/loc_archive_cli.py american-stories --year 1885 --download-year --query "Des Moines" --limit 20

# Direct live Chronicling America / www.loc.gov JSON API (ONLY after LOC_USER_AGENT is approved)
python3 scripts/loc_archive_cli.py chronam --query "Dubuque" --state Iowa --date-from 1880 --date-to 1890
python3 scripts/loc_archive_cli.py loc-api --collection civil-war-maps --query "Virginia" --limit 10
```

---

## Setting Up Official Allowlisted Access & DPLA

Read [`references/ethical-access-guide.md`](references/ethical-access-guide.md) for:
- The exact **Library of Congress Computational Data Services** email (`compdataservices@ask.loc.gov`) request template (the web form at `ask.loc.gov/dataservices` was closed on 28 December 2026),
- The 1-command **DPLA free API key** registration flow,
- Open **state NDNP partner newspaper portals** (verified status),
- Provenance, rights, and citation standards when recording LoC sources.
