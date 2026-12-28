# Privacy, Living Relatives & Zero-Leaks Checklist

Family history repositories routinely combine **public historical records** (1700s–1920s) with **sensitive private information** (living relatives, modern interview transcripts, API keys, and local machine paths). Never let private data leak into Git, public sites, or AI-generated commit messages.

---

## 1. Living Relatives & Modern Personal Data

- **Never publish living people in a public repo or unauthenticated webpage:** Keep names, exact birth dates, addresses, phone numbers, email addresses, modern photos, and oral-history transcripts (`family-notes/`) strictly git-ignored or stored only behind authentication.
- **Respect statutory privacy windows:** Most civil archives close births for 100 years, marriages for 75 years, and deaths for 50 years (e.g., Netherlands 100/75/50; Germany PStG 110/80/30; U.S. federal census 72-year rule). Follow equally conservative cutoffs when sharing exports or GEDCOMs.
- **Scrub GEDCOM exports before sharing:** Always run a living-person filter before handing a `.ged` file to any external tool or relative outside your immediate circle.

---

## 2. Secrets, Credentials & Local Environment Hygiene

- **Enter keys on the setup page (`python3 tools/setup.py open`), never in a chat.** The page writes them to `.env` for you, so that only you can read the file. It also makes sure that Git ignores it. Agents see only whether a key works.
- **Store every key and contact email in `.env` (`chmod 600 .env`):**
  - `LOC_USER_AGENT` (contains your contact email for LoC's allowlist)
  - `DPLA_API_KEY`
  - `HF_TOKEN`
- **Verify `.gitignore` covers `.env*`, `.cache/`, `family-notes/`, `*.key`, `*password*`, `*secrets*`.**
- **Never echo secrets into shell command lines or chat logs:** Load keys from `.env` in code rather than passing `--api-key=...` flags that persist in shell history or agent tool logs.
- **Never commit local filesystem paths or machine identity:** Use repo-relative paths (`tools/coord.py`, `docs/...`) in commits, code comments, documentation, and PR descriptions — never absolute `/Users/<name>/...`, `C:\Users\...`, or `file://` URIs.

---

## 3. Private Family Website Guardrails (If You Self-Host an Archive)

If you publish a private family history site (for example behind Cloudflare Workers or Access):
- **Keep search engines out:** Send `X-Robots-Tag: noindex, nofollow, noarchive` and `<meta name="robots" content="noindex, nofollow, noarchive">` on every response.
- **Return `401 Unauthorized` on every private asset when signed out:** Data files, JavaScript bundles containing family data, portraits, scans, audio clips, and API endpoints must never leak unauthenticated.
- **Keep link-preview (`og:image` / `og:title`) completely anonymous:** The single unauthenticated preview image and Open Graph tags should never contain a family surname, a living person's name, or a recognizable family face.

---

## 4. Automated Pre-Commit & CI Leak Scanning

Run `python3 tools/coord.py check` before every commit or merge. It scans tracked and modified text files for:
- Unresolved Git merge conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`),
- Corrupt or HTML-spoofed image files (magic-byte validation),
- Absolute local filesystem paths (`/Users/`, `/home/`, `C:\Users\`, `file://`),
- Accidental credential/token patterns (`gho_`, `ghp_`, `sk-`, `AKIA`, raw `DPLA_API_KEY=` values outside `.env.example`),
- Non-example email addresses in public repositories (with `tests/test_public_hygiene.py` enforcing the same gate in CI).
