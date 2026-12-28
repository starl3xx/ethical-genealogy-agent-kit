# Ethical Genealogy Agent Kit

An open-source, zero-dependency starter kit, multi-agent coordination harness, ethical archive playbook, and skill bundle for running **Claude Code, Codex, Gemini, and other AI research agents** on family history without hallucinating ancestors, colliding across branches, leaking living relatives' data, or violating archive terms of service.

Built from real-world multi-agent genealogical research and standing on the shoulders of the open-source AI genealogy community (see [`CITATIONS.md`](CITATIONS.md)). Overview page under Lab at [starl3xx.fun/genealogy](https://starl3xx.fun/genealogy).

---

## What Is Inside

| Component | Path | Purpose |
| --- | --- | --- |
| **Multi-Agent Coordinator CLI** | [`tools/coord.py`](tools/coord.py) & [`tools/handwriting_queue.py`](tools/handwriting_queue.py) | Zero-dependency Python 3.10+ coordinator shared across all Git worktrees via `<git-common-dir>/genealogy-coord/`: line claims, atomic source/scan ID reservations, per-site turn-taking & circuit breakers (with `familysearch.org` human-only lock out of the box), positive-control search/page logs, verified dead ends, cross-provider blind review (`blind-prep` strips PNG/JPEG metadata), **word-level uncertain-handwriting human verification queue** (`coord.py uncertain add|list|sheet|resolve` with cropped word + line HTML review sheets), and pre-merge magic-byte & secret/PII leak checks. |
| **Official Archive APIs CLI** | [`tools/archive_apis.py`](tools/archive_apis.py) | Unified zero-dependency CLI & `.env` key auditor (`doctor`) for official free archive API keys that avoid anonymous throttling: **National Archives Catalog API v2** (`NARA_API_KEY`, 10k req/mo), **GovInfo / `api.data.gov`** (`GOVINFO_API_KEY` for Private Relief Laws `PLAW` & Congressional Serial Set `SERIALSET`), **NYPL Digital Collections** (`NYPL_API_TOKEN`), and **Europeana** (`EUROPEANA_API_KEY`). |
| **Library of Congress Ethical Bridge** | [`tools/loc_bridge.py`](tools/loc_bridge.py) & [`skills/library-of-congress-ethical-access/`](skills/library-of-congress-ethical-access/SKILL.md) | Zero-Cloudflare Library of Congress access across **Sanborn Maps AWS Open Data S3** (50,600 maps / 440k JPEGs), **LC Labs Open Data Packages** (90k books, 3.5k phone directory reels, city directory holdings, 39k stereographs, free-to-use sets), **LoC MARC21 SRU** (`lx2.loc.gov`), **LoC Linked Data** (`id.loc.gov`), **LoC IIIF Images** (`tile.loc.gov/image-services/iiif`), **DPLA API v2**, **Internet Archive LoC mirror** (166k+ items), **Harvard `AmericanStories`** (Chronicling America OCR 1770–1964), and **official User-Agent allowlisted `www.loc.gov` access** (`ask.loc.gov/dataservices`). |
| **Upstream Skills Bootstrapper** | [`tools/bootstrap_skills.py`](tools/bootstrap_skills.py) | Installs this kit's bundled MIT skills into `.agents/skills/` (symlinked to `.claude/skills/` so Claude, Codex, and Gemini share one toolset) and cleanly syncs upstream open-source genealogy skills from `ItIsCuthNotCup/genealogy-agent-skills` (Apache-2.0), `nachoiacovino/skills` (`paper-trail`, MIT), `sliday/genealogy-research` (MIT), and `mattprusak/autoresearch-genealogy` (MIT) with full `LICENSE`/`NOTICE` preservation. |
| **Bundled Original Skills** | [`skills/`](skills/) | 1. [`library-of-congress-ethical-access`](skills/library-of-congress-ethical-access/SKILL.md)<br>2. [`multi-agent-genealogy-coordinator`](skills/multi-agent-genealogy-coordinator/SKILL.md)<br>3. [`archival-document-restore`](skills/archival-document-restore/SKILL.md) (non-destructive local scan cleanup & searchable PDF OCR without generative AI on handwriting/text) |
| **Playbooks & Templates** | [`docs/`](docs/) & [`AGENTS.template.md`](AGENTS.template.md) | • [`docs/ETHICAL_ARCHIVE_PLAYBOOK.md`](docs/ETHICAL_ARCHIVE_PLAYBOOK.md) — field-tested archive tactics (US, Netherlands, Ireland/Ulster, UK), open JSON APIs, OCR quirks, and evidence rigor.<br>• [`docs/MULTI_AGENT_WORKFLOW.md`](docs/MULTI_AGENT_WORKFLOW.md) — parallel worktree isolation, Coordinator sequential merges, and cross-provider blind verification.<br>• [`docs/PRIVACY_AND_ZERO_LEAKS.md`](docs/PRIVACY_AND_ZERO_LEAKS.md) — protecting living people, secrets, and private archives.<br>• [`AGENTS.template.md`](AGENTS.template.md) — drop-in rules file for your own genealogy repo (`CLAUDE.md` can import it). |

---

## Core Design Principles

1. **Zero Anti-Bot or License Bypasses:** Never evade Cloudflare Turnstile, CAPTCHAs, login walls, or paywalls. Never scrape FamilySearch (its general-use license prohibits bulk/automated harvesting — keep it strictly human-only via a structured *"Searches to run"* queue). Use official open data packages, public APIs, and official `User-Agent` allowlists (`ask.loc.gov/dataservices`).
2. **Evidence Over Plausibility:** Follow the **Genealogical Proof Standard (GPS)** and Elizabeth Shown Mills' *Evidence Explained*. The original page always beats an index or search snippet. Unread search snippets are strictly capped as leads (`B-`). Negative searches and dead ends require a **verified positive control** proving the archive and filter actually work.
3. **Cross-Provider Blind Review & Word-Level Human Handwriting Verification:** Before locking a high-impact parent link resting on a single faint scan, strip metadata and filenames (`coord.py blind-prep`) for a zero-hint transcription from a *different* AI provider. For ambiguous 19th-century cursive surnames, village names, or local abbreviations, never let a model silently fill in a plausible guess: mark words inline (`[?Kampen]`, `[Miller|Muller]`, `[illegible]`) and queue cropped word + line strips for 5-second human verification (`coord.py uncertain add` → `coord.py uncertain sheet`).
4. **Worktree Isolation & One Shared Runtime Log:** Multiple agents work in parallel Git worktrees without editing `main` directly, sharing a single conflict-free coordination folder under `<git-common-dir>/genealogy-coord/`.
5. **Zero Leaks & Living-Person Privacy:** Keep living relatives, interview notes, `.env` keys, personal emails, and local paths strictly out of Git. Every downloaded image is verified by magic bytes so HTML block pages never silently land in your archive.

---

## 5-Minute Quick Start

Requires **Python 3.10+** and Git. Zero `pip install` required for the core toolkit.

### 1. Clone and install skills into your project
```bash
git clone https://github.com/starl3xx/ethical-genealogy-agent-kit.git
cd ethical-genealogy-agent-kit

# Install bundled MIT skills into .agents/skills/ and symlink .claude/skills/
python3 tools/bootstrap_skills.py install-local

# Optional: inspect & install upstream open-source genealogy skills
# (ItIsCuthNotCup Apache-2.0, paper-trail MIT, genealogy-research MIT, autoresearch-genealogy MIT)
python3 tools/bootstrap_skills.py list-sources
python3 tools/bootstrap_skills.py sync --preset starter
```

### 2. Configure optional keys & LoC allowlist (local `.env`, never committed)
```bash
cp .env.example .env
chmod 600 .env
```
- **Free DPLA API key (10 seconds):** `curl -X POST https://api.dp.la/v2/api_key/you@example.com` → add `DPLA_API_KEY=...` to `.env`.
- **Official Library of Congress `www.loc.gov` allowlist (2 minutes):** Email `compdataservices@ask.loc.gov` or submit at `https://ask.loc.gov/dataservices` (template below) → once LoC emails your issued `User-Agent`, add `LOC_USER_AGENT="..."` to `.env`.
- **Other free official archive API keys (avoids anonymous limits & bot blocks):**
  - **GovInfo / `api.data.gov` (instant):** Sign up at [`https://api.data.gov/signup/`](https://api.data.gov/signup/) → set `GOVINFO_API_KEY` (or `DATA_GOV_API_KEY`) for Private Relief Laws (`PLAW`) and Congressional Serial Set (`SERIALSET`) back to 1817.
  - **National Archives Catalog API v2:** Email **`Catalog_API@nara.gov`** requesting a free read key (10,000 queries/month) → set `NARA_API_KEY`.
  - **NYPL Digital Collections:** Register free at [`https://api.repo.nypl.org/sign_up`](https://api.repo.nypl.org/sign_up) (asks for a username, password, email, optional application name & short description such as *"Personal non-commercial genealogical research"*, and accepting the NYPL Repository API Terms & Conditions; default limit is 10,000 requests) → set `NYPL_API_TOKEN` for NYC/Brooklyn directories, maps, and historic photos.
  - **Europeana (2 steps):** First create a free account at [`https://www.europeana.eu/`](https://www.europeana.eu/), then separately register for an API key at [`https://www.europeana.eu/en/account/api-keys`](https://www.europeana.eu/en/account/api-keys) → set `EUROPEANA_API_KEY`.
  - Audit all six credentials cleanly (redacted) anytime with `python3 tools/archive_apis.py doctor`.
- **Optional archive-email label/folder:** If you want agents (or your own mail filter) to keep archive inquiries, replies, FOIA/order receipts, and API-access emails grouped together, set `GENEALOGY_EMAIL_LABEL="..."` in `.env` to whatever label or folder name you prefer (or leave it unset — see [`docs/ETHICAL_ARCHIVE_PLAYBOOK.md`](docs/ETHICAL_ARCHIVE_PLAYBOOK.md#2-ethical-archive-access--clean-human-escalation)).

### How to Request Direct Library of Congress API Access (Email or Web Form)

Cold automated requests to `www.loc.gov/?fo=json` (including *Chronicling America*) currently hit an `HTTP 403` Cloudflare challenge (`cf-mitigated: challenge`) due to high site traffic. The Library of Congress **Computational Data Services** team issues free, official `User-Agent` allowlist exceptions for legitimate non-commercial research.

**Option A — Email directly:** Send a short note to **`compdataservices@ask.loc.gov`**  
**Option B — Web form:** Open [`https://ask.loc.gov/dataservices`](https://ask.loc.gov/dataservices) and choose **`loc.gov JSON/YAML API`** under *"I have a question about"*.

**Copy-paste template (replace `you@example.com` and your tool name):**

```text
Subject: Request for loc.gov JSON API User-Agent allowlist exception (non-commercial research)

Hello Computational Data Services team,

I am conducting private, non-commercial historical and genealogical research using
the www.loc.gov JSON API (?fo=json, including Chronicling America). Cold requests
currently receive HTTP 403 (cf-mitigated: challenge).

Could you please issue an allowlisted User-Agent value for my research script?
My client enforces <= 1 request per 5 seconds (well within LoC's documented rate
limits) and trips a 1-hour circuit breaker on any HTTP 403 or 429 response.

Thank you!
```

**What happens next:**
1. LoC Computational Data Services replies with a **custom per-user `User-Agent` value** (typically formatted as `you@example.com <issued-token>`) and a link to LoC's rate limits ([`working-within-limits`](https://www.loc.gov/apis/json-and-yaml/working-within-limits/)).
2. **Treat the issued string like a secret API key.** Save it only inside your local, git-ignored `.env` (`chmod 600 .env`) and never commit it or paste it in public logs:
   ```bash
   LOC_USER_AGENT="you@example.com <issued-token-from-loc>"
   ```
3. Verify live access (`doctor` redacts `LOC_USER_AGENT` automatically):
   ```bash
   python3 tools/loc_bridge.py doctor --probe --probe-loc-api
   python3 tools/loc_bridge.py chronam --query "Dubuque" --state Iowa --date-from 1880 --date-to 1885 --limit 3
   ```

For all nine sanctioned channels (including seven zero-Cloudflare channels that work immediately with no email or key), see [`skills/library-of-congress-ethical-access/references/ethical-access-guide.md`](skills/library-of-congress-ethical-access/references/ethical-access-guide.md).

### 3. Verify everything works
```bash
# Run offline test suite (including automated zero-leak & hygiene audit)
python3 -m unittest discover -s tests -v

# Run the bundled Library of Congress skill's own offline tests
python3 -m unittest discover -s skills/library-of-congress-ethical-access/tests -v

# Check coordination board & live zero-Cloudflare Library of Congress endpoints
python3 tools/coord.py status
python3 tools/loc_bridge.py doctor --probe
```

### 4. Start researching cleanly
```bash
# Claim a line in a dedicated worktree & reserve collision-free source IDs
python3 tools/coord.py claim "1880 Dubuque County Census" --people 14,15 --who agent-a
python3 tools/coord.py reserve US 5 --note "1880 federal census scans"

# Search 50,600 Sanborn Fire Insurance Maps directly from LoC AWS Open Data S3
python3 tools/loc_bridge.py sanborn --state Iowa --city Dubuque --year-from 1880 --year-to 1910

# Log every search (with a positive control if negative) and every page actually read
python3 tools/coord.py log search "1880 US Census" "Dubuque, IA" "Smith" --result found --note "Sheet 12A"
python3 tools/coord.py log read "1880 US Census Dubuque" "12A" "Household 84: John Smith age 42, carpenter"

# Flag ambiguous cursive words for human eyeball review instead of letting an AI guess
python3 tools/coord.py uncertain add VR10 scans/parish-1829.png \
  --line "born at [?Kampen] on 13 Sept" --readings "Kampen|Kemp" --box 0.2,0.3,0.3,0.08
python3 tools/coord.py uncertain sheet

# Run pre-merge safety & leak checks before handing off your branch
python3 tools/coord.py check
```

---

## Using This Kit Inside Your Own Family Archive Repo

1. Copy [`AGENTS.template.md`](AGENTS.template.md) into your family repository as `AGENTS.md` (and import it from `CLAUDE.md` via `@AGENTS.md` so Claude, Codex, and Gemini share one set of rules).
2. Copy `tools/coord.py`, `tools/loc_bridge.py`, `tools/bootstrap_skills.py`, and `skills/` into your repository (or keep this repo cloned alongside it).
3. Run `python3 tools/bootstrap_skills.py install-local` and `python3 tools/bootstrap_skills.py sync` to wire `.agents/skills/` and `.claude/skills/`.

---

## Credits, Citations & Licenses

This kit is licensed under the **MIT License** ([`LICENSE`](LICENSE)). Upstream skills fetched by `tools/bootstrap_skills.py` retain their original licenses (**Apache-2.0** or **MIT**) and `NOTICE` files verbatim.

See [`CITATIONS.md`](CITATIONS.md) for full academic, community, open-source, and archival citations.
