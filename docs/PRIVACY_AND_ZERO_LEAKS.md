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
- The names of living people, when you have a list of them (section 5). Each name is hidden in the result.

---

## 5. Who Counts as Living, and a Check That You Can Test

`tools/living.py` holds the rule in one place, keeps a private list of the names to protect, and looks for these names in what goes out. It sends nothing anywhere.

### The rule

- A person counts as living unless a record proves the death, or the person was born more than 110 years ago.
- Nobody knows the birth year: the person counts as living.
- The birth year is only estimated: its latest possible value counts. "About 1915" can be 1925.
- Only a child is known: the birth year of the child minus 12 is the latest possible birth year of the parent.
- A death that somebody only claims, with no record, does not count.

In a tree file, a death counts as proved when it has an exact date that is not in the future. "About 1990", "before 1990" and a death with no date are claims.

### The four commands

```bash
python3 tools/living.py rule --born 1931 --died 1999      # 1. the answer for one person, and why
python3 tools/living.py add "Ingrid Solheim" "MacRae, Fiona"    # 2. put names on the private list
python3 tools/living.py from-tree family.ged --write      #    or propose the list from a tree file, by the rule
python3 tools/living.py scan site/                        # 3. where a name of the list stands in these files
python3 tools/living.py canary                            # 4. prove that the scan finds a made-up name
```

The first command explains itself. This is its answer in 2026:

```text
living
Born in 1931: 95 years before 2026, and that is not more than 110. The death in 1999 is only claimed, so it does not count. When a record proves it, say: --death-record yes
```

**The list** is the file `living-people.json` in the shared coordinator folder. Git never sees it, and on macOS and Linux only your account can read it. `list` says how many names it holds. `from-tree` without `--write` only counts. No command prints a name unless you add `--show`, and an agent adds `--show` only when you ask for it. `remove` takes a name off and keeps the list as it was before.

**The scan** reads text files and reports the file and the line. It finds a given name and the surname of one entry within a few words of each other, in either order. Capital letters, accents, "van der", "Surname, Given" and HTML tags make no difference. It also reads the name of each file. It hides each name, because a report gets shared:

```text
$ python3 tools/living.py scan site
  site/index.html:3                        I... S...
  site/people.csv:3                        F... M...
2 place(s) in 2 file(s) name a living person. Read each one: a hit can be a dead person of the same name.
2 file(s) read, for 2 name(s).
The scan passed its test on 2026-12-28 (canary).
```

**The test** is a control, as for a search that finds nothing: `canary` plants a made-up name in a temporary folder in three forms (plain, "Surname, Given", inside HTML) and proves that the scan finds all three, and nothing in a clean file. It does not read your list or your project. The scan says when it last passed. A test of an older version of the tool does not count.

### Where the kit uses it

- **`python3 tools/coord.py check`** scans the files that Git tracks. A hit is an error, with the name hidden. With no list it says so in one line, and how to make one.
- **A private archive** that keeps living people in Git on purpose, behind a password: say which paths may name them, with `python3 tools/living.py private data/family.json`. The check passes over these paths and says so each time. `scan` still reads them.
- **The guard** (`python3 tools/setup.py guard on`) refuses a web search, a web address or a command that fetches when its text holds a name of the list. A search for a dead ancestor with the same surname goes through. With no list the guard does nothing there. With a list that cannot be read, it refuses each such request until the file is repaired.
- **Codex is an exception:** its own web search runs at OpenAI, and [no hook on your computer sees it](https://learn.chatgpt.com/docs/hooks). There the guard checks only commands and MCP tools. To be sure, switch web search off in Codex when you work with living people.

### What the scan cannot do

1. **A nickname.** The list holds "Ingrid Solheim". The scan does not know that "Inga" or "Mrs. Erik Solheim" is the same person. Put each form on the list that a page could use.
2. **A photo.** The scan reads words. It does not see a face, and it does not read a name that is part of a picture or a PDF. It says which files it passed over.

It also finds words and not people: a dead person of the same name is a hit, and a clean result is no proof. A person reads a page before it goes out.

### Consent before a second AI provider reads anything

A blind review (`coord.py blind-prep`) gives a scan or a text to a model of a second AI provider. Before the first text goes there, the person decides once for each provider whether that provider may read the family's material, and the kit sends nothing by itself.
