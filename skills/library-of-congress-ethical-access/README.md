# Library of Congress Ethical Access — Agent Skill

An ethical, zero-dependency Agent Skill and Python 3.10+ CLI that lets AI research agents (Claude Code, Codex, Gemini/Antigravity, Grok Build, or standalone scripts) search and retrieve **Library of Congress** archives autonomously **without ever bypassing Cloudflare, CAPTCHAs, or rate limits**.

## Why This Exists

Since the 2025–2026 platform consolidation of *Chronicling America* into `www.loc.gov`, cold automated requests to `www.loc.gov/?fo=json` routinely receive `HTTP 403` Cloudflare Managed Challenges (`cf-mitigated: challenge`).

Instead of fighting bot defenses or scraping around gates, this skill gives humans and AI agents a **100% sanctioned, two-part architecture**:

1. **Immediate zero-Cloudflare official channels** that work out of the box with no API key:
   - **LoC Sanborn Fire Insurance Maps on AWS Open Data S3** (`s3://loc-sanborn-maps` — 50,600 maps & 440,048 JPEGs)
   - **LC Labs Open Data Packages** (`data.labs.loc.gov` — 90,414 digitized books, 3,511 telephone directory reels 1891–1988, U.S. city directory inventories, 39,526 stereographs, 2,610 free-to-use sets)
   - **LoC MARC21 SRU Catalog API** (`lx2.loc.gov/sru/lcdb`)
   - **LoC Linked Data Service** (`id.loc.gov`)
   - **LoC IIIF Image API** (`tile.loc.gov/image-services/iiif`)
   - **Internet Archive LoC Mirror** (`collection:library_of_congress`, 166k+ digitized items + full-text inside-book OCR)
   - **Harvard `AmericanStories`** on Hugging Face (`dell-research-harvard/AmericanStories`, ~20M Chronicling America pages 1770–1964, CC-BY-4.0)
2. **Sanctioned authenticated/allowlisted channels** loaded safely from a git-ignored `.env`:
   - **Digital Public Library of America (`api.dp.la`)** via a free 10-second `DPLA_API_KEY`
   - **Direct `www.loc.gov` JSON API & Chronicling America** via an official Library of Congress **`LOC_USER_AGENT`** allowlist exception requested by one email to `compdataservices@ask.loc.gov` (the [web form](https://ask.loc.gov/dataservices) was closed on 28 December 2026; strictly gated off until configured, paced at `>= 5s/request`, with an automatic 1-hour circuit breaker on `403`/`429`).

---

## Install as an Agent Skill

Clone or install this skill from the umbrella kit:

```bash
git clone https://github.com/starl3xx/ethical-genealogy-agent-kit.git
cd ethical-genealogy-agent-kit
python3 tools/bootstrap_skills.py install-local
```

No `pip install`, virtual environment, or external packages are required — `scripts/loc_archive_cli.py` uses only the Python 3.10+ standard library.

---

## Setup (Optional Keys & Official LoC Allowlist)

1. Copy `.env.example` to `.env` in your project root and lock its permissions:
   ```bash
   cp .env.example .env
   chmod 600 .env
   ```
2. **Optional — Free DPLA API Key (10 seconds):**
   ```bash
   curl -X POST https://api.dp.la/v2/api_key/you@example.com
   ```
   Paste the emailed 32-character key into `.env` as `DPLA_API_KEY=...`.
3. **Optional — Official LoC `User-Agent` Allowlist (unlocks `www.loc.gov` & Chronicling America):**
   Email `compdataservices@ask.loc.gov` once (its web form (`https://ask.loc.gov/dataservices`) was closed on 28 December 2026) with the template in [`references/ethical-access-guide.md`](references/ethical-access-guide.md). Once LoC emails your issued `User-Agent` (`you@example.com <token>`), treat it like a secret and add `LOC_USER_AGENT="..."` to `.env`.
4. **Verify your setup:**
   ```bash
   python3 scripts/loc_archive_cli.py doctor --probe
   ```

---

## Example Commands

```bash
# Search 50,600 Sanborn Fire Insurance Maps directly from LoC AWS S3 Open Data
python3 scripts/loc_archive_cli.py sanborn --state Iowa --city Dubuque --year-from 1880 --year-to 1910

# List & download verified sheet JPEGs for a Sanborn volume
python3 scripts/loc_archive_cli.py sanborn --list-sheets sanborn02552_004 --state Iowa --download-dir ./sheets --max-sheets 2

# Search LC Labs Open Data Packages (books, telephone/city directories, stereographs, free-to-use)
python3 scripts/loc_archive_cli.py labs digitized-books --query "county history" --limit 10
python3 scripts/loc_archive_cli.py labs telephone --state "New York" --year-from 1910 --year-to 1930

# Search the official LoC MARC21 SRU catalog
python3 scripts/loc_archive_cli.py sru --title "Sanborn" --place "Iowa" --limit 10

# Fetch a high-resolution image directly from LoC IIIF
python3 scripts/loc_archive_cli.py iiif "service:sgp:sgpbatches:batch_dlc_anacostia_ver01:data:sn84025948:0023728866A:1942081001:0202" \
  --size pct:25 --download ./sample.jpg

# Search DPLA (requires DPLA_API_KEY in .env)
python3 scripts/loc_archive_cli.py dpla --provider "Library of Congress" --query "Iowa" --limit 10

# Search Internet Archive's Library of Congress mirror (166k+ digitized items)
python3 scripts/loc_archive_cli.py ia-loc --query "city directory" --year-from 1880 --year-to 1920

# Browse Harvard AmericanStories Chronicling America yearly tarballs (1770-1964)
python3 scripts/loc_archive_cli.py american-stories --list-years --year-from 1880 --year-to 1890

# Query www.loc.gov Chronicling America directly (ONLY once LOC_USER_AGENT is approved)
python3 scripts/loc_archive_cli.py chronam --query "Dubuque" --state Iowa --date-from 1880 --date-to 1890
```

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

All tests run 100% offline with mocked HTTP responses.

## Ethical Guardrails Built Into the CLI

- **No anti-bot bypasses:** Never uses browser evasion, TLS fingerprinting workarounds, CAPTCHA solvers, or cookie replay.
- **Hard `www.loc.gov` gate:** Refuses direct `www.loc.gov` calls unless `LOC_USER_AGENT` is explicitly configured.
- **Per-host pacing & 1-hour circuit breaker:** Persists request timestamps and breaker cooldowns in `.cache/loc-archive/rate_state.json` (shared across Git worktrees).
- **Secret redaction & image validation:** Redacts `LOC_USER_AGENT` tokens and API keys completely in diagnostic output, and validates image magic bytes before saving downloads.

## License

MIT License — see [LICENSE](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/LICENSE). Archival materials remain subject to their respective Library of Congress / partner rights statements.
