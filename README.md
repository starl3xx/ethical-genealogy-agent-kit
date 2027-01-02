<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img alt="Ethical Genealogy Agent Kit: a pedigree chart with one dashed, unproven link, and the uncertainty marks [?Kampen], [Miller|Muller] and [illegible]" src="docs/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="#star-history"><img alt="GitHub stars" src="https://img.shields.io/github/stars/starl3xx/ethical-genealogy-agent-kit?style=social"></a>
  <a href="https://github.com/starl3xx/ethical-genealogy-agent-kit/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/starl3xx/ethical-genealogy-agent-kit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/starl3xx/ethical-genealogy-agent-kit?color=blue"></a>
  <a href="https://github.com/starl3xx/ethical-genealogy-agent-kit/releases"><img alt="Latest version" src="https://img.shields.io/github/v/release/starl3xx/ethical-genealogy-agent-kit?label=version&amp;color=2ea44f"></a>
  <a href="https://github.com/starl3xx/ethical-genealogy-agent-kit/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/starl3xx/ethical-genealogy-agent-kit?color=informational"></a>
  <br>
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&amp;logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-2ea44f">
  <img alt="Works with Claude Code, Codex, Gemini, Grok Build and Hermes" src="https://img.shields.io/badge/agents-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Gemini%20%C2%B7%20Grok%20Build%20%C2%B7%20Hermes-8250df">
  <a href="#claude-code-plugin"><img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?logo=claude&amp;logoColor=white"></a>
  <a href="docs/GROK_PLUGIN.md"><img alt="Grok Bot plugin" src="https://img.shields.io/badge/Grok%20Bot-plugin-111111"></a>
</p>

<p align="center">
  <a href="#start-here"><b>Start here</b></a> ·
  <a href="#the-human-desk"><b>Human desk</b></a> ·
  <a href="#claude-code-plugin"><b>Claude Code plugin</b></a> ·
  <a href="#grok-bot-plugin"><b>Grok Bot plugin</b></a> ·
  <a href="#use-one-piece-without-installing"><b>Use one piece</b></a> ·
  <a href="#show-the-family-you-found"><b>UI engine</b></a> ·
  <a href="#updating"><b>Updating</b></a> ·
  <a href="docs/ETHICAL_ARCHIVE_PLAYBOOK.md"><b>Archive playbook</b></a> ·
  <a href="CITATIONS.md"><b>Citations</b></a> ·
  <a href="https://starl3xx.fun/genealogy"><b>Lab page</b></a>
</p>

An open-source, zero-dependency starter kit, multi-agent coordination harness, ethical archive playbook, skill bundle, and **plugin for Claude Code and Grok Bot** for running **Claude Code, Codex, Gemini, Grok Bot, Grok Build, Hermes, and other AI research agents** on family history without hallucinating ancestors, colliding across branches, leaking living relatives' data, or violating archive terms of service.

Built from real-world multi-agent genealogical research and standing on the shoulders of the open-source AI genealogy community (see [`CITATIONS.md`](CITATIONS.md)). Overview page under Lab at [starl3xx.fun/genealogy](https://starl3xx.fun/genealogy).

**Kinmark**, a genealogy app for Mac and iPhone built on this kit, is coming soon. [Join the list](https://kinmark.family/?s=github) to hear first and test early builds.

---

## Start here

**1. Get the kit.** In Claude Code, this line is enough. ([Grok Build](#grok-bot-plugin) · [older Claude Code](#claude-code-plugin))

```text
/plugin install ethical-genealogy-agent-kit --marketplace starl3xx/ethical-genealogy-agent-kit
```

For every other agent, get the files. Do this beside the folder of your family research, not inside it:

```bash
git clone https://github.com/starl3xx/ethical-genealogy-agent-kit.git
```

**2. Open the setup page.** Go to the folder of your own family research, and choose one way.

In the chat with your agent, say this (later, “Open my setup page” is enough):

```text
Set up the Ethical Genealogy Agent Kit and open the setup page.
```

In Claude Code or Grok Build:

```text
/setup
```

In a terminal:

```bash
python3 ../ethical-genealogy-agent-kit/tools/setup.py open
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/setup-places-dark.webp">
    <img alt="The setup page: six steps on the left, and the question “Where did your family live?” with places and subjects to choose. United States, Netherlands and Belgium, and old newspapers are chosen" src="docs/assets/setup-places-light.webp" width="100%">
  </picture>
</p>

**3. Choose where your family lived.** The page adds the skills for those places, shows what works at once, and helps you to get [free keys](#free-archive-keys) for more archives. Then it gives you a first sentence for the chat.

To look around first, take the [tour with pictures](https://starl3xx.fun/genealogy), or open the page with made-up work from the same folder:

```bash
python3 ../ethical-genealogy-agent-kit/tools/desk.py demo
```

### Free archive keys

Much works without a key: Sanborn maps, the text of old American newspapers, the catalog of the Library of Congress, Open Archives, Delpher and more. With a key, an archive lets your agents search more. The setup page writes the email, or gives you each answer to copy into the form. You send it yourself.

| Archive | What you get | Get the key |
| --- | --- | --- |
| Digital Public Library of America | Libraries and archives in every U.S. state | One button on the setup page ([about the API](https://pro.dp.la/developers)) |
| U.S. National Archives | Pensions, immigration files, censuses | [Email Catalog_API@nara.gov](mailto:Catalog_API@nara.gov?subject=Request%20for%20a%20Catalog%20API%20key%20(read-only)) ([terms](https://www.archives.gov/research/catalog/help/api)) |
| Library of Congress website | Newspaper pages and photos on www.loc.gov | [Email compdataservices@ask.loc.gov](mailto:compdataservices@ask.loc.gov?subject=Request%20for%20a%20loc.gov%20JSON%20API%20User-Agent%20exception) (the [web form](https://ask.loc.gov/dataservices) was closed on 28 December 2026) |
| Laws and papers of Congress | Private pension and land laws, reports since 1817 | [api.data.gov/signup](https://api.data.gov/signup/) |
| New York Public Library | Directories, maps and photos of New York | [api.repo.nypl.org/sign_up](https://api.repo.nypl.org/sign_up) |
| Europeana | Archives and museums all over Europe | [europeana.eu/en/account/api-keys](https://www.europeana.eu/en/account/api-keys) |

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/setup-keys-dark.webp">
    <img alt="The keys on the setup page: the key of the Digital Public Library of America works, the National Archives have not answered for 3 days, and the email to the Library of Congress is ready to open" src="docs/assets/setup-keys-light.webp" width="760">
  </picture>
  <br>
  <sub>A key never goes into a chat. You paste it on this page, which runs on your computer only. The kit keeps it in <code>.env</code>, where only you can read it, and makes sure that Git ignores the file. Your agents see “works” or “no key”, and nothing else.</sub>
</p>

---

## What Is Inside

| Component | Path | Purpose |
| --- | --- | --- |
| **Multi-Agent Coordinator CLI** | [`tools/coord.py`](tools/coord.py) & [`tools/handwriting_queue.py`](tools/handwriting_queue.py) | Zero-dependency Python 3.10+ coordinator shared across all Git worktrees via `<git-common-dir>/genealogy-coord/`: line claims, atomic source/scan ID reservations, per-site turn-taking & circuit breakers (with `familysearch.org` human-only lock out of the box), positive-control search/page logs, verified dead ends, cross-provider blind review (`blind-prep` strips PNG/JPEG metadata), **word-level uncertain-handwriting human verification queue** (`coord.py uncertain add\|list\|sheet\|resolve` with cropped word + line HTML review sheets), pre-merge magic-byte & secret/PII leak checks, and a read-only [disk and worktree audit](docs/MULTI_AGENT_WORKFLOW.md#9-keep-the-disk-clean) (`coord.py disk`). |
| **Human desk & local MCP** | [`tools/desk.py`](tools/desk.py), [`tools/desk_sites.py`](tools/desk_sites.py) & [`tools/desk_mcp.py`](tools/desk_mcp.py) | One quiet local studio for the work only a person may do: web searches on 63 archives, promoted **Outreach** (letters & visits) and **Decisions** (agent forks & blind-review tie-breakers), a multi-word handwriting studio (deskew, split wipe, loupe), Companion sidecar mode, live Agent Pulse, SSE instant sync, `desk.py watch`, and a zero-dependency local MCP server (`tools/desk_mcp.py`). See [The Human Desk](#the-human-desk). |
| **Who may search here?** | [`tools/archives.json`](tools/archives.json), [`tools/archives.py`](tools/archives.py) & [`tools/guard.py`](tools/guard.py) | One register of more than 200 archives: may a program search it, or only a person? Each entry has the reason, and who read it and when. An archive that nobody has checked is for a person, until your agent reads its `robots.txt` (`coord.py who HOST --look`). The guard is an optional hook for Claude Code, Codex, Hermes and Gemini CLI. It stops a web request to an archive that is for people only. See [the workflow](docs/MULTI_AGENT_WORKFLOW.md#4-take-turns-on-archive-websites-shared-circuit-breaker). |
| **Family tree file** | [`tools/tree_file.py`](tools/tree_file.py) | Reads, checks and compares a GEDCOM file with [open-genealogy-kit](https://github.com/ParaProServices/open-genealogy-kit), without network and with living people hidden. It also makes a copy without living people that you can share. See [Your Family Tree File](#your-family-tree-file-gedcom). |
| **Living people** | [`tools/living.py`](tools/living.py) | One rule for who counts as living (110 years, and an unknown birth year means living), a private list of their names outside Git, a scan of what goes out, and a test that proves the scan works. `coord.py check` uses it, and the guard keeps these names out of a web search. See [privacy](docs/PRIVACY_AND_ZERO_LEAKS.md#5-who-counts-as-living-and-a-check-that-you-can-test). |
| **Setup page** | [`tools/setup.py`](tools/setup.py) | One local page to begin with: choose from 37 places and 14 subjects, add the matching skills, get the free archive keys, and add the rules for your agents. Agents can do the same with `choose`, `skills`, `rules` and `status`, but only a person can enter a key. See [Start here](#start-here). |
| **Official Archive APIs CLI** | [`tools/archive_apis.py`](tools/archive_apis.py) | Unified zero-dependency CLI & `.env` key auditor (`doctor`) for official free archive API keys that avoid anonymous throttling: **National Archives Catalog API v2** (`NARA_API_KEY`, 10k req/mo), **GovInfo / `api.data.gov`** (`GOVINFO_API_KEY` for Private Relief Laws `PLAW` & Congressional Serial Set `SERIALSET`), **NYPL Digital Collections** (`NYPL_API_TOKEN`), and **Europeana** (`EUROPEANA_API_KEY`). It counts its own requests for each key and month, warns at 80 %, and stops before the limit of the National Archives key (10,000 a month). |
| **Library of Congress Ethical Bridge** | [`tools/loc_bridge.py`](tools/loc_bridge.py) & [`skills/library-of-congress-ethical-access/`](skills/library-of-congress-ethical-access/SKILL.md) | Zero-Cloudflare Library of Congress access across **Sanborn Maps AWS Open Data S3** (50,600 maps / 440k JPEGs), **LC Labs Open Data Packages** (90k books, 3.5k phone directory reels, city directory holdings, 39k stereographs, free-to-use sets), **LoC MARC21 SRU** (`lx2.loc.gov`), **LoC Linked Data** (`id.loc.gov`), **LoC IIIF Images** (`tile.loc.gov/image-services/iiif`), **DPLA API v2**, **Internet Archive LoC mirror** (166k+ items), **Harvard `AmericanStories`** (Chronicling America OCR 1770–1964), and **official User-Agent allowlisted `www.loc.gov` access** (a permit that you ask for by email). |
| **Upstream Skills Bootstrapper** | [`tools/bootstrap_skills.py`](tools/bootstrap_skills.py) | Installs this kit's bundled MIT skills into `.agents/skills/` (symlinked to `.claude/skills/` so Claude, Codex, Gemini, and Grok Build share one toolset; Grok Build reads `.claude/skills/` through its Claude Code compatibility) and cleanly syncs upstream open-source genealogy skills from `ItIsCuthNotCup/genealogy-agent-skills` (Apache-2.0), `nachoiacovino/skills` (`paper-trail`, MIT), `sliday/genealogy-research` (MIT), `mattprusak/autoresearch-genealogy` (MIT), `ilya-yarats/genealogy-skills` (MIT), and `Mathias5/ashkenazi-genealogy` (MIT) with full `LICENSE`/`NOTICE` preservation. The rules of the kit go to the top of each skill. |
| **Check a skill first** | [`tools/skill_check.py`](tools/skill_check.py) | Looks at the text of a skill before your agent obeys it: orders to ignore other rules, hidden signs, a try at a CAPTCHA, use of your signed-in browser, a program for an archive that is for people only, and more. `python3 tools/skill_check.py FOLDER` checks any skill that you found. For the skills that the kit installs, a person read every hit, and a new one stops the installation. |
| **Text from outside** | [`tools/text_check.py`](tools/text_check.py) & [`tools/refusals.py`](tools/refusals.py) | A web page that you paste into the desk, or an email from an archive, can hold a line that somebody wrote for an AI agent. The check reads such a text in six forms (also hidden signs and base64), in English, Dutch and German, and the desk warns your agents. `refusals.py` gives a CAPTCHA, a login page or a block its own name, so that no agent logs it as “not found”. |
| **Reading old handwriting** | [`tools/reading.py`](tools/reading.py) & [`tools/handwriting_queue.py`](tools/handwriting_queue.py) | A test of reading quality from the words that you settled on the desk: a reader gets the pictures without the answers, and a wrong reading that it calls certain costs most. Two checks: is each date of a register between its neighbours, and did a correction step change a name, a date or a number? A decision on a word is bound to the hash of its scan, and `uncertain cite` gives the word on a IIIF image as a standard annotation. See [the workflow](docs/MULTI_AGENT_WORKFLOW.md). |
| **Claims, people and runs** | [`tools/claims.py`](tools/claims.py), [`tools/same_person.py`](tools/same_person.py) & [`tools/run.py`](tools/run.py) | A list of claims, each with the exact words of its source: a check proves that the words are in the transcript, copies of one record count once, and a refuted claim stays. A claim can also point to the exact spot in the scan, and it says when the scan changed. A score by rules for “is this the same person?”, with a wide middle answer for a person. Rules for a run without a person: limits, a reason for every stop, a switch that only the person sets, and a hand-over that says what was not checked. See [the playbook](docs/ETHICAL_ARCHIVE_PLAYBOOK.md) and [the workflow](docs/MULTI_AGENT_WORKFLOW.md). |
| **Bundled Original Skills** | [`skills/`](skills/) | 1. [`library-of-congress-ethical-access`](skills/library-of-congress-ethical-access/SKILL.md)<br>2. [`multi-agent-genealogy-coordinator`](skills/multi-agent-genealogy-coordinator/SKILL.md)<br>3. [`archival-document-restore`](skills/archival-document-restore/SKILL.md) (non-destructive local scan cleanup & searchable PDF OCR without generative AI on handwriting/text)<br>4. [`family-tree-file`](skills/family-tree-file/SKILL.md) (check and compare a GEDCOM file)<br>5. [`genealogy-search-links`](skills/genealogy-search-links/SKILL.md) (finished searches for a person, also in a chat app without the rest of the kit)<br>6. [`ethical-genealogy`](skills/ethical-genealogy/SKILL.md) (the rules in short) |
| **Playbooks & Templates** | [`docs/`](docs/) & [`AGENTS.template.md`](AGENTS.template.md) | • [`docs/ETHICAL_ARCHIVE_PLAYBOOK.md`](docs/ETHICAL_ARCHIVE_PLAYBOOK.md) — field-tested archive tactics (US, Netherlands, Ireland/Ulster, UK, Galicia), open JSON APIs, OCR quirks, and evidence rigor.<br>• [`docs/INDEPENDENT_EVIDENCE.md`](docs/INDEPENDENT_EVIDENCE.md) — two records, or one voice twice? How to count proof.<br>• [`docs/NARRATIVE_HISTORY.md`](docs/NARRATIVE_HISTORY.md) — how to write a family story: test each link first, and invent nothing.<br>• [`docs/MULTI_AGENT_WORKFLOW.md`](docs/MULTI_AGENT_WORKFLOW.md) — parallel worktree isolation, Coordinator sequential merges, and cross-provider blind verification.<br>• [`docs/PRIVACY_AND_ZERO_LEAKS.md`](docs/PRIVACY_AND_ZERO_LEAKS.md) — protecting living people, secrets, and private archives.<br>• [`docs/GROK_PLUGIN.md`](docs/GROK_PLUGIN.md) — Grok Bot / Grok Build plugin install, local test, and update path.<br>• [`AGENTS.template.md`](AGENTS.template.md) — drop-in rules file for your own genealogy repo (`CLAUDE.md` can import it). |
| **UI engine (optional)** | [`ui/`](ui/README.md) | Small pieces for showing a family on your own web page: medallions for birth country, ocean crossing, and war service (solid ring = confirmed, dashed = not proved), a fan chart and tree with six color modes, a map of the family's places that needs no map service, journeys with dated stops, old maps to blend with the map of today, and any scan with pins or a then/now line. Plain JavaScript modules, no build step, and demo pages with an invented family and Abraham Lincoln. |
| **Claude Code plugin** | [`.claude-plugin/`](.claude-plugin/) | Installs the six skills and the four commands with one line in Claude Code. |
| **Grok Bot plugin** | [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) & [`plugin.json`](plugin.json) | Installable Grok Build / Agent Plugin with skills, rules, and coordinator commands. Import this GitHub repo as a team marketplace and enable Auto Refresh to keep Grok on `main`. |

---

## The Human Desk

Some work belongs to a person. FamilySearch and many other archives do not permit programs, other sites need your login, and some words only a human eye can settle. Your agents put that work on one page. You do it there, and they read what you found.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/desk-searches-dark.webp">
    <img alt="The human desk with seven jobs. The open one is for Thomas Lincoln in the FamilySearch full-text search: what the link holds already, a button that opens it, what is left to do on the page, and three other searches to try" src="docs/assets/desk-searches-light.webp" width="100%">
  </picture>
</p>

**To open it**, go to the folder of your family research and choose one way.

In the chat with your agent:

```text
Open my human desk.
```

In Claude Code or Grok Build:

```text
/desk
```

In a terminal (if you copied `tools/` into your folder, leave out `../ethical-genealogy-agent-kit/`):

```bash
python3 ../ethical-genealogy-agent-kit/tools/desk.py open
```

**To come back,** bookmark the page: it is at `http://127.0.0.1:8865/` (or the port that the command prints), and this browser remembers it for a year. It runs until you restart the computer or close it with `desk.py stop`. Then open it again in one of the ways above. The address stays the same, and nothing gets lost.

**To try it first** with made-up work about the Lincoln family:

```bash
git clone https://github.com/starl3xx/ethical-genealogy-agent-kit.git
python3 ethical-genealogy-agent-kit/tools/desk.py demo
```

- **Each archive gets the search in its own form.** ProQuest reads `NEAR/3` and `?`. The FamilySearch full-text search wants `+` before a word. Chronicling America has no signs for unsure letters. The desk knows this for 63 archives, and says where it learned it. It fills in the link where the archive has one, gives a line to copy where it has none, and tells you what is left to do by hand.
- **One person, every archive.** Write a name, a place and a year under *Build a search*, and get the search for every archive that can hold the record. The archives of that state or country come first.
- **Click, and you are there.** For 49 archives the link opens the finished search, not the home page: words, dates and often the place.

  <details>
  <summary>States and countries with archives of their own on the desk</summary>

  | Where | Archives |
  | --- | --- |
  | **Every U.S. state** | FamilySearch, Find a Grave, Ancestry, MyHeritage, Chronicling America, NewspaperArchive, Newspapers.com, GenealogyBank, ProQuest and more |
  | **Newspapers of one state** | California, Colorado, Georgia, Illinois, Indiana, Michigan, Nebraska, North Carolina, Ohio, Oklahoma, Oregon, South Carolina, Texas, Utah, Virginia, Washington |
  | **Newspapers of other countries** | Australia, Austria, Belgium, Canada, Denmark, Estonia, Finland, France, Germany, Ireland, Luxembourg, the Netherlands, New Zealand, Norway, Spain, Sweden, Switzerland, the United Kingdom |
  | **People and records** | Geneteka (Poland, Ukraine, Belarus, Lithuania), Open Archives (the Netherlands, Belgium), Digitalarkivet (Norway), the Swedish censuses, the Irish census of 1901 and 1911, the German casualty lists of the First World War, FreeBMD, FreeCEN, FreeREG, ScotlandsPeople, Matricula, Archion, Filae, Geneanet, Portale Antenati |

  Many of these sites do not let programs in, so nobody could test every link with a program. `desk.py sites --json` says for each one if we tested it (`tested`), or if people and public code use it (`in use`). If a link opens without your search, please [tell us](https://github.com/starl3xx/ethical-genealogy-agent-kit/issues).
  </details>
- **Crisp studio & Companion sidecar mode.** The desktop studio locks the queue and workbench into independent panes with a **pinned Verdict Dock**, one-click archive batch chips, interactive on-page filter checklists, and **Universal Smart Paste (`⌘V`)** (paste a URL, quote, or screenshot anywhere on a job). Toggle **Companion sidecar mode** to put the desk in a narrow column beside FamilySearch or Newspapers.com.
- **Promoted Outreach & Decisions tabs.** Letters, forms, and courthouse visits live on **Outreach** (with *Mark as sent* tracking and *Park/Later* snoozing). Research forks (`desk.py decide`) and cross-provider blind-review tie-breakers live on **Decisions** as 1-keystroke choice cards.
- **Live Agent Pulse, `watch`, and local MCP server.** See active agent claims, jobs where an agent is paused in `desk.py wait`, and recent closed outcomes in real time over Server-Sent Events (`/events`). Drop a photo, PDF, or oral-history tip directly to all agents with **`+ Lead`**, copy a single **Batch handoff**, run `python3 tools/desk.py watch --notify`, or connect Claude Code, Codex, or any other agent that can use MCP to the zero-dependency local server (`python3 tools/desk_mcp.py --print-config`).
- **“Not there” needs a control:** one name that the same search does find. So a broken search never becomes a false dead end.
- **Your colors.** One button switches between light and dark. A menu has nine themes, such as Nord, Catppuccin, Gruvbox and Solarized. This browser remembers your choice.
- **It stays with you.** The page runs on your computer only, asks no other site for anything, and never gets into Git. For a phone, save a copy and bring the answers back later.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/desk-handwriting-dark.webp">
    <img alt="The handwriting page of the human desk: the 1860 census page, enlarged, with a frame around one surname. Below it are buttons for faint ink and dark pages, sliders to darken the ink and open the shadows, and a button to keep a piece to compare" src="docs/assets/desk-handwriting-light.webp" width="760">
  </picture>
  <br>
  <sub>Handwriting: drag across the whole page, jump across multiple words on the same scan, deskew crooked microfilm, compare before/after with a split wipe or loupe, and pin letter samples side by side. Nothing redraws or guesses a letter. Every reading has equal weight, and you can hide the guesses until you have read it yourself. Scan: <a href="https://www.archives.gov/research/census/presidents/lincoln">U.S. National Archives</a>, public domain.</sub>
</p>

<p align="center">
  <img alt="The human desk in its nine color themes, each half light and half dark: Archive, Catppuccin, Dracula, Gruvbox, Nord, Plum, Rosé Pine, Solarized and Tokyo Night" src="docs/assets/desk-colors.webp" width="760">
  <br>
  <sub>Nine color themes, each for day and night. A few shades differ from the original themes, so that small text stays easy to read.</sub>
</p>

For agents, the commands are `ask`, `inbox`, `take`, `reply` and `close`: see the [workflow](docs/MULTI_AGENT_WORKFLOW.md#5-give-a-person-what-only-a-person-may-do).

---

## Core Design Principles

1. **Zero Anti-Bot or License Bypasses:** Never evade Cloudflare Turnstile, CAPTCHAs, login walls, or paywalls. Never scrape FamilySearch (its general-use license prohibits bulk/automated harvesting — keep it strictly human-only, on the [human desk](#the-human-desk)). Use official open data packages, public APIs, and official `User-Agent` allowlists.
2. **Evidence Over Plausibility:** Follow the **Genealogical Proof Standard (GPS)** and Elizabeth Shown Mills' *Evidence Explained*. The original page always beats an index or search snippet. Unread search snippets are strictly capped as leads (`B-`). Negative searches and dead ends require a **verified positive control** proving the archive and filter actually work.
3. **Cross-Provider Blind Review & Word-Level Human Handwriting Verification:** Before locking a high-impact parent link resting on a single faint scan, strip metadata and filenames (`coord.py blind-prep`) for a zero-hint transcription from a *different* AI provider. For ambiguous 19th-century cursive surnames, village names, or local abbreviations, never let a model silently fill in a plausible guess: mark words inline (`[?Kampen]`, `[Miller|Muller]`, `[illegible]`) and queue cropped word + line strips for 5-second human verification (`coord.py uncertain add` → [human desk](#the-human-desk)). Two models that agree can share the same error, so their agreement gives “probable” at most. [`tools/reading.py`](tools/reading.py) tests a reader on the words that you settled before it may be the second reader.
4. **Worktree Isolation & One Shared Runtime Log:** Multiple agents work in parallel Git worktrees without editing `main` directly, sharing a single conflict-free coordination folder under `<git-common-dir>/genealogy-coord/`.
5. **Zero Leaks & Living-Person Privacy:** Keep living relatives, interview notes, `.env` keys, personal emails, and local paths strictly out of Git. Every downloaded image is verified by magic bytes so HTML block pages never silently land in your archive.

---

## Use One Piece Without Installing

You do not need the whole kit to use its habits. Pick what you need.

**The rules alone.** Paste this block into your `AGENTS.md` (read by Codex and Grok Build), `CLAUDE.md`, or `GEMINI.md`. It needs no tools.

```markdown
## Transcription and archive habits
- Never guess a hard-to-read word. Mark it inline: `[?Kampen]` for one uncertain reading,
  `[Miller|Muller]` for competing readings, `[illegible]` when the ink cannot be read.
  Keep the mark until a person has checked the scan.
- FamilySearch is human-only. Never query it by script, browser automation, or MCP tool.
  Add the lookup to one list of searches, with a pre-filled search link, for a person to run.
- So are Matricula, FreeBMD, FreeCEN, FreeREG, ScotlandsPeople, Archion, Filae, Geneanet,
  Portale Antenati, the Ellis Island database, Find a Grave, Ancestry, and MyHeritage.
  Their terms or servers refuse programs, also in your own account.
- Log every search, including searches a person ran by hand: archive, collection, exact terms,
  date, and result. A "not found" counts only with a control: a known name found in the same
  collection with the same filters.
- The original page beats the index. Record what the page says, not what the index says.
- Settle one parent-child link at a time. A matching name is not an identity.
- A family story waits until the line is tested. Never invent dialogue, scenes, or weather.
```

**The handwriting review queue alone.** [`tools/handwriting_queue.py`](tools/handwriting_queue.py) is one file that needs only Python 3.10+. Run it inside any Git repository:

```bash
curl -fsSLO \
  https://raw.githubusercontent.com/starl3xx/ethical-genealogy-agent-kit/main/tools/handwriting_queue.py

# Queue a word for a person to check. A line without [?word], [a|b], or [illegible] is refused.
python3 handwriting_queue.py add VR10 scans/parish-1829.png \
  --line "born at [?Kampen] on 13 Sept" --readings "Kampen|Kemp" --box 0.2,0.3,0.3,0.08

python3 handwriting_queue.py sheet    # one self-contained HTML review page
python3 handwriting_queue.py resolve U001 --reading Kampen --verdict confirmed --by human
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/review-sheet-dark.webp">
    <img alt="The handwriting review sheet. It shows the line “Phillip [Dinkel|Dinkell], 14, male, born Ills”, a zoomed picture of the surname, the full census line, and one command for each possible reading" src="docs/assets/review-sheet-light.webp" width="760">
  </picture>
  <br>
  <sub>A real example: the boy who lived with the Lincoln family in the 1860 census. Historians write his surname both ways. Scan: <a href="https://www.archives.gov/research/census/presidents/lincoln">U.S. National Archives</a>, public domain.</sub>
</p>

The queue and review page live in `.git/genealogy-coord/`, so they never get committed. The `--box` crops of the word and its full line use Pillow or ImageMagick if either is installed. Without them, the item is still queued without crops.

---

## Show the Family You Found

The optional [UI engine](ui/README.md) is a set of small pieces for your own web page. Copy the folders you need. They are plain JavaScript modules, with no build step and no request to other sites. What is not proved always looks different: a dashed ring, a dashed pin, or a dashed line.

<table>
  <tr>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/ui-fan-dark.webp"><img alt="A fan chart of an invented family. Each family line has its color, and small round flags, ships and stars mark the birth country, an ocean crossing and war service" src="docs/assets/ui-fan-light.webp" width="100%"></picture><br><sub><b><a href="ui/README.md#use-your-own-family">Fan and tree</a></b>, with medallions for birth country, crossing and war service. This family is invented.</sub></td>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/ui-old-map-dark.webp"><img alt="Abraham Lincoln’s train journey of 1861 with 16 numbered stops. Left of a movable line lies a railroad map of 1860, and right of it the map of today" src="docs/assets/ui-old-map-light.webp" width="100%"></picture><br><sub><b><a href="ui/README.md#places-and-journeys">Journeys</a></b> on <b><a href="ui/README.md#old-maps">old maps</a></b>: Lincoln’s train of 1861 on a map of 1860. Drag the line to compare it with today.</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/ui-scan-dark.webp"><img alt="A drawing of Springfield, Illinois, in 1867 with three numbered pins: the Lincoln home, the Chenery House hotel and the Great Western Depot" src="docs/assets/ui-scan-light.webp" width="100%"></picture><br><sub><b><a href="ui/README.md#scans">Pins on any scan</a></b>: Lincoln’s last days in Springfield, on a drawing of the town from 1867.</sub></td>
    <td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/ui-then-now-dark.webp"><img alt="The street block of the Lincoln home in Springfield. Left of a movable line is a fire insurance map of 1890, and right of it an aerial picture of 2019" src="docs/assets/ui-then-now-light.webp" width="100%"></picture><br><sub><b><a href="ui/README.md#scans">Then and now</a></b>: the blocks around the Lincoln home in 1890 and in 2019.</sub></td>
  </tr>
</table>

<sub>Old maps: Library of Congress. Aerial picture: U.S. Department of Agriculture, through the U.S. Geological Survey. Outlines: Natural Earth. All are in the public domain.</sub>

---

## Claude Code plugin

In Claude Code 2.1.275 or later, this one line installs the six skills and the commands `setup`, `desk`, `coord-status` and `coord-check`:

```text
/plugin install ethical-genealogy-agent-kit --marketplace starl3xx/ethical-genealogy-agent-kit
```

With an older version, use two lines:

```text
/plugin marketplace add starl3xx/ethical-genealogy-agent-kit
/plugin install ethical-genealogy-agent-kit@ethical-genealogy
```

The plugin gives Claude the skills and the tools. Then type `/setup` in your own family repository. It adds the skills for your places and the shared rules.

The edition for Claude's plugin directory is on the branch `claude-directory`. [Claude's plugin directory](docs/CLAUDE_DIRECTORY.md) says how it is built, and the [privacy policy](PRIVACY.md) says what the kit sends.

---

## Grok Bot plugin

This repository is the public Grok Bot plugin for the kit. The manifests are [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) for Grok Build and [`plugin.json`](plugin.json) for the Agent Plugins standard.

1. **Local test:** copy the repo to `~/.cursor/plugins/local/ethical-genealogy-agent-kit`, reload Grok Build, and confirm the skills in Customize.
2. **Stay current in Grok:** import `https://github.com/starl3xx/ethical-genealogy-agent-kit` as a team marketplace and turn on **Enable Auto Refresh**. Grok re-indexes `main` after pushes. Official marketplace listings still need a reviewed re-index; after Grok publishes that revision, clients update on restart or window focus.
3. **Validate:** `python3 tools/validate_plugin.py`

Full install, update, and review notes: [`docs/GROK_PLUGIN.md`](docs/GROK_PLUGIN.md). Submit or track the listing at [grok.com/marketplace/submit-a-plugin](https://grok.com/marketplace/submit-a-plugin).

---

## Other agents

The kit also installs in **Codex**, **Hermes** and **Gemini CLI** with one line each. We checked these three (Gemini CLI needs version 0.74.1 or later). [Use the kit with other agents](docs/ANY_AGENT.md) has the lines, and the steps for OpenClaw, Muse Code, Claude Duet, OpenAI dots, Skydive and Muse, which nobody has tested yet.

In every agent, `genealogy-kit` is one command for all tools:

```bash
python3 tools/kit.py connect        # once: puts genealogy-kit on your computer
genealogy-kit project ~/family      # once: remembers the folder of your family research
genealogy-kit desk inbox            # from any folder, in any agent
```

---

## Updating

**Get an email for each new version:** at the top of this page on GitHub, click **Watch**, then **Custom**, tick **Releases**, and click **Apply**. If the subject says “please update”, the version closes a gap.

Every version is on the [releases page](https://github.com/starl3xx/ethical-genealogy-agent-kit/releases) and in the [changelog](CHANGELOG.md). How you update depends on how you got the kit:

- **Claude Code plugin:** update it in `/plugin`, and start a new session. Then type `/desk` or `/setup`.
- **Files beside your folder (`git clone`):** run `git -C ../ethical-genealogy-agent-kit pull`, and open the desk again.
- **A copy of `tools/` in your own folder:** pull the kit as above, and copy its `tools/` over yours. If you changed those files, let your agent compare them first.
- **Grok:** see [the plugin guide](docs/GROK_PLUGIN.md#keep-grok-up-to-date).
- **A bot or an agent that follows this project:** let it read the [changelog](https://raw.githubusercontent.com/starl3xx/ethical-genealogy-agent-kit/main/CHANGELOG.md), or the [feed of the releases](https://github.com/starl3xx/ethical-genealogy-agent-kit/releases.atom). An entry that starts with **“Please update”** closes a gap: an older copy can show something private, or lose something. If you took single files or skills from the kit, compare them again after such an entry.

**A desk that is open** still runs the old version. When you open it again, it sees the new files and restarts itself, at the same address and with everything on it.

**Skills from other projects** are pinned to one version by the kit. After an update, the setup page shows which ones have a newer version, and `setup.py skills` brings them.

---

## Your Family Tree File (GEDCOM)

Ancestry, MyHeritage, and most genealogy programs can export your tree as one `.ged` file. Your agents can check it for mistakes, look people up, see where a line stops, compare it with the tree of a cousin, make one web page of it, and make a copy without living people that you can send to a cousin.

```bash
python3 tools/tree_file.py install             # once, or the button on the setup page
python3 tools/tree_file.py check family.ged
```

```text
lincoln.ged: 6 people, 3 families, 1 source. 4 errors, 5 warnings.

ERROR: Born after they died (1)
  @I5@ Robert Todd Lincoln (1843–1826): Birth year (1843) is after death year (1826)

ERROR: A parent was too old (1)
  @I6@ Living: Father @I5@ was over 90 at child birth (dates redacted)
```

- **Living people stay hidden from your agents.** A person counts as living for 110 years, unless the file says that they died. No option shows them.
- **Your private marks count.** What you marked as private in your genealogy program stays hidden too: the standard mark (`RESN`), and the marks of Legacy, Ancestris and Family Historian.
- **It never changes your file.** An agent gives you a list of changes, and you make them in your own program.
- **Comparing two trees has a limit.** It looks at names, years and parents, and not at notes, sources or quotations. So keep your old file when you move to another program.
- **It has no network and gets none of your tokens.** The kit takes both away before it starts the program.

**A copy to share:**

```bash
python3 tools/tree_file.py copy family.ged --output cousin.ged
python3 tools/tree_file.py copy family.ged --output cousin.ged --root @P9@ --direction ancestors   # one branch only
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/tree-copy-dark.webp">
    <img alt="Two small family trees of a made-up family, side by side. In “Your own file” all four people have names and dates. In “The copy to share” the grandparents are the same, the granddaughter is an empty place with the word Living, and her father, who died about 1995, is an empty place with the word Private. Below is what the command said." src="docs/assets/tree-copy-light.webp" width="820">
  </picture>
</p>

Each person who may be living becomes an empty place, “Living” or “Private”, so that the lines stay connected. The copy has no name, date, place or note of them, and a note about somebody else that names them is taken out too. Your own name and address as the maker of the tree are out, and a line about a photo keeps only the name of its file. Every record gets a new number.

Two rules decide who may be living, and one of them is enough to hide a person. A death counts here only with an exact date. The kit reads the finished copy again before it saves it, and tells you which lines you should read first. **Read the notes before you send it.** “My niece moved to Oslo” has no name that a program can find.

**A picture of your tree:** the skill [`genealogy-research`](https://github.com/sliday/genealogy-research) by Stas Kulesh draws the whole family as one page that you can click through or print as a poster, and the ancestors of one person as a fan. Draw it from the copy and not from your own file, because the copy has no living people in it. The setup page installs the skill.

```bash
python3 tools/tree_file.py copy family.ged --output share.ged
python3 .agents/skills/genealogy-research/scripts/family_tree.py share.ged -o family-tree.html
python3 tools/tree_file.py find share.ged "Lincoln"     # the number of a person in the copy
python3 .agents/skills/genealogy-research/scripts/ancestor_fan.py share.ged --person @P9@ -o ancestors.html
```

<p align="center">
  <img alt="The page of an invented family, opened at Clara Solheim. Lines go up to her parents and grandparents and down to her two children, and each box says who the person is to her. Her two grandchildren are boxes with a lock and the word Private. A list beside the tree has her dates and her relatives." src="docs/assets/tree-person.webp" width="820">
</p>
<p align="center">
  <img alt="The same invented family as a poster with eight generations in a thin gold frame. The three people who may be living have a lock and the word Private." src="docs/assets/tree-poster.webp" width="405">
  <img alt="The ancestors of Clara Solheim as a round fan with five rings, one color for each grandparent. A small question mark shows where a parent is not known." src="docs/assets/tree-fan.webp" width="405">
</p>

An invented family, drawn with these commands. Nobody in it ever lived.

The work is done by **[open-genealogy-kit](https://github.com/ParaProServices/open-genealogy-kit)** (ParaProServices, MIT). The kit takes one fixed version. We read the code that these commands run, test it with made-up living people, and compare every file with its Git hash. It needs Python 3.11. The project also has an MCP server, for example for Claude Desktop, and tools for DNA matches and citations.

---

## 5-Minute Quick Start

The [setup page](#start-here) does steps 1 and 2 for you. This is the same by hand.

Requires **Python 3.10+** and Git. Zero `pip install` required for the core toolkit.

### 1. Clone and install skills into your project
```bash
git clone https://github.com/starl3xx/ethical-genealogy-agent-kit.git
cd ethical-genealogy-agent-kit

# Install bundled MIT skills into .agents/skills/ and symlink .claude/skills/
python3 tools/bootstrap_skills.py install-local

# Optional: inspect & install upstream open-source genealogy skills
# (Apache-2.0 and MIT, see "Credits" below)
python3 tools/bootstrap_skills.py list-sources
python3 tools/bootstrap_skills.py sync --preset starter
```

A skill is code and instructions that your agent will follow, so `sync` does not take whatever is newest. Each outside repository is pinned to one commit, every file must match its Git hash in that commit, and a path that leaves the skill folder is refused. Only text and pictures go in: a package such as `.zip` or `.skill` is left out, because nobody can read it in a review. If your installed copy holds files that the commit does not have, that copy is moved to `.agents/skills-set-aside/`, not deleted. `--latest` takes the newest commit instead and prints a link to what changed. Read that first.

The hash proves that it is the file that somebody read. It does not say what the file asks for. So two more things happen:

- **A check of the text.** [`tools/skill_check.py`](tools/skill_check.py) looks at every line for things that the kit does not permit: a program for an archive that is for people only, use of your signed-in browser, a try at a CAPTCHA, a false browser name, an order to ignore other rules, hidden signs, and more. A person read each hit of the pinned versions and wrote down the decision ([`skill_reviewed.json`](tools/skill_reviewed.json)). A new hit stops the installation until you have read it. You can also check a skill that you found somewhere: `python3 tools/skill_check.py FOLDER`. A clean result is no proof.
- **The rules of the kit at the top.** Each installed `SKILL.md` starts with a short block from the kit: which archives are for people only, and what an agent may not use in this skill. So the agent that reads the skill also reads the limits. The rest of the file stays as its author wrote it.

### 2. Configure optional keys & LoC allowlist (local `.env`, never committed)
```bash
cp .env.example .env
chmod 600 .env
```
- **Free DPLA API key (10 seconds):** `curl -X POST https://api.dp.la/v2/api_key/you@example.com` → add `DPLA_API_KEY=...` to `.env`.
- **Official Library of Congress `www.loc.gov` allowlist (2 minutes):** Email `compdataservices@ask.loc.gov` once (template below; its web form (`https://ask.loc.gov/dataservices`) was closed on 28 December 2026) → once LoC emails your issued `User-Agent`, add `LOC_USER_AGENT="..."` to `.env`.
- **Other free official archive API keys (avoids anonymous limits & bot blocks):**
  - **GovInfo / `api.data.gov` (instant):** Sign up at [`https://api.data.gov/signup/`](https://api.data.gov/signup/) → set `GOVINFO_API_KEY` (or `DATA_GOV_API_KEY`) for Private Relief Laws (`PLAW`) and Congressional Serial Set (`SERIALSET`) back to 1817.
  - **National Archives Catalog API v2:** Email **`Catalog_API@nara.gov`** requesting a free read key (10,000 queries/month) → set `NARA_API_KEY`. A large project, such as a whole set of enrollment rolls or a county's census years, can ask the same address for the **Higher** tier (**150,000 queries/month**): send your use case and why the default is not enough. NARA decides based on Catalog API performance. A key that goes over its limit is blocked until the 1st of the next month. For bulk work, use NARA's full catalog copy on the [AWS Registry of Open Data](https://registry.opendata.aws/nara-national-archives-catalog/) instead of the API ([NARA API terms and limits](https://www.archives.gov/research/catalog/help/api)).
  - **NYPL Digital Collections:** Register free at [`https://api.repo.nypl.org/sign_up`](https://api.repo.nypl.org/sign_up) (asks for a username, password, email, optional application name & short description such as *"Personal non-commercial genealogical research"*, and accepting the NYPL Repository API Terms & Conditions; default limit is 10,000 requests) → set `NYPL_API_TOKEN` for NYC/Brooklyn directories, maps, and historic photos.
  - **Europeana (2 steps):** First create a free account at [`https://www.europeana.eu/`](https://www.europeana.eu/), then separately register for an API key at [`https://www.europeana.eu/en/account/api-keys`](https://www.europeana.eu/en/account/api-keys) → set `EUROPEANA_API_KEY`.
  - Audit all six credentials cleanly (redacted) anytime with `python3 tools/archive_apis.py doctor`.
- **Optional archive-email label/folder:** If you want agents (or your own mail filter) to keep archive inquiries, replies, FOIA/order receipts, and API-access emails grouped together, set `GENEALOGY_EMAIL_LABEL="..."` in `.env` to whatever label or folder name you prefer (or leave it unset — see [`docs/ETHICAL_ARCHIVE_PLAYBOOK.md`](docs/ETHICAL_ARCHIVE_PLAYBOOK.md#2-ethical-archive-access--clean-human-escalation)).

### How to Request Direct Library of Congress API Access

Cold automated requests to `www.loc.gov/?fo=json` (including *Chronicling America*) currently hit an `HTTP 403` Cloudflare challenge (`cf-mitigated: challenge`) due to high site traffic. The Library of Congress **Computational Data Services** team issues free, official `User-Agent` allowlist exceptions for legitimate non-commercial research.

> [!NOTE]
> **The web form is closed for now.** On 28 December 2026, `ask.loc.gov/dataservices` said: “This form is temporarily unavailable. Please check back later.” That is only the request form, not the Library’s collections. Send **one** email and wait for the answer. Do not reload the form or send the email again, and do not let an agent do so. Until you have an answer, use the channels that need no permit: `sanborn`, `labs`, `sru`, `id-suggest`, `iiif`, `dpla`, `ia-loc` and `american-stories`.

**By email:** Send a short note to **`compdataservices@ask.loc.gov`**.  
**By web form, when it is open again:** Open [`https://ask.loc.gov/dataservices`](https://ask.loc.gov/dataservices) and choose **`loc.gov JSON/YAML API`** under *"I have a question about"*.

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

# Only the rules: each test breaks one "never" of the kit on purpose, and the kit must refuse
python3 -m unittest tests.test_rules_bite -v

# Run the bundled Library of Congress skill's own offline tests
python3 -m unittest discover -s skills/library-of-congress-ethical-access/tests -v

# Check coordination board & live zero-Cloudflare Library of Congress endpoints
python3 tools/coord.py status
python3 tools/loc_bridge.py doctor --probe
```

### 4. Start researching cleanly

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/guardrails-dark.webp">
    <img alt="Real output from tools/coord.py: a second agent is warned that another agent already claimed the same person, two agents receive different source numbers, a “not found” result without a control search is refused, a FamilySearch request is blocked, and the register says that Digitalarkivet is for a person and the Internet Archive is open to a program" src="docs/assets/guardrails-light.webp" width="760">
  </picture>
  <br>
  <sub>A demo run: one script gives the commands under four agent names. Every line is real output from <code>tools/coord.py</code>.</sub>
</p>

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

# Put a search that only a person may run on the human desk, and read the answers
python3 tools/desk.py ask --site familysearch --given John --surname Smith --from 1880 \
  --place "Dubuque, Iowa" --title "John Smith in the 1880 census" --why "Who lived with him?"
python3 tools/desk.py inbox
python3 tools/desk.py open --background    # and close it with: python3 tools/desk.py stop

# See what takes space: old worktrees, build folders, downloads (it only looks, and deletes nothing)
python3 tools/coord.py disk --scratch /tmp/census-downloads

# Run pre-merge safety & leak checks before handing off your branch
python3 tools/coord.py check
```

---

## Using This Kit Inside Your Own Family Archive Repo

The [setup page](#start-here) does all of this from the kit’s own folder or from the plugin, without a copy of `tools/`. By hand:

1. Copy [`AGENTS.template.md`](AGENTS.template.md) into your family repository as `AGENTS.md` (and import it from `CLAUDE.md` via `@AGENTS.md` so Claude, Codex, Gemini, and Grok Build share one set of rules; Codex and Grok Build read `AGENTS.md` directly).
2. Copy the `tools/` and `skills/` folders into your repository (or keep this repo cloned alongside it).
3. Run `python3 tools/bootstrap_skills.py install-local` and `python3 tools/bootstrap_skills.py sync` to wire `.agents/skills/` and `.claude/skills/`.

---

## Credits, Citations & Licenses

This kit is licensed under the **MIT License** ([`LICENSE`](LICENSE)). Upstream skills fetched by `tools/bootstrap_skills.py` keep their original licenses (**Apache-2.0** or **MIT**) and `NOTICE` files verbatim. They are synced on request, not bundled.

| Project | Author | License | How this kit uses it |
| --- | --- | --- | --- |
| [**Ethical Genealogy Agent Kit**](https://github.com/starl3xx/ethical-genealogy-agent-kit) | starl3xx | [![MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) | This repository |
| [`genealogy-agent-skills`](https://github.com/ItIsCuthNotCup/genealogy-agent-skills) | ItIsCuthNotCup | [![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-D22128)](https://github.com/ItIsCuthNotCup/genealogy-agent-skills/blob/main/LICENSE) | Optional sync: regional and forensic genealogy skills |
| [`paper-trail`](https://github.com/nachoiacovino/skills/tree/main/skills/paper-trail) | Nacho Iacovino | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/nachoiacovino/skills) | Optional sync: shared research log, site turns, blind review |
| [`genealogy-research`](https://github.com/sliday/genealogy-research) | Stas Kulesh | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/sliday/genealogy-research) | Optional sync: GPS discipline, paleography rules, scan montages, family tree pictures |
| [`autoresearch-genealogy`](https://github.com/mattprusak/autoresearch-genealogy) | Matt Prusak | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/mattprusak/autoresearch-genealogy) | Optional sync: regional archive and verification checklists |
| [`genealogy-skills`](https://github.com/ilya-yarats/genealogy-skills) | Illia Yarats | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/ilya-yarats/genealogy-skills) | Optional sync: from an interview to a tree, and a review of evidence |
| [`ashkenazi-genealogy`](https://github.com/Mathias5/ashkenazi-genealogy) | archive-first-genealogy contributors | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/Mathias5/ashkenazi-genealogy) | Optional sync: Ashkenazi names and records |
| [`open-genealogy-kit`](https://github.com/ParaProServices/open-genealogy-kit) | ParaProServices | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/ParaProServices/open-genealogy-kit) | Optional sync: the program that reads family tree files |
| [`flip-genealogy`](https://github.com/lavallee/flip-genealogy) | Marc Lavallee | [![MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/lavallee/flip-genealogy) | Data: the rules of 114 archives in the register |

See [`CITATIONS.md`](CITATIONS.md) for full academic, community, open-source, and archival citations.

---

## Star History

If this kit saves you from one guessed ancestor, a star helps other researchers find it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/starl3xx/ethical-genealogy-agent-kit/stars/stars-dark.svg">
  <img alt="Star history chart for starl3xx/ethical-genealogy-agent-kit" src="https://raw.githubusercontent.com/starl3xx/ethical-genealogy-agent-kit/stars/stars-light.svg" width="100%">
</picture>

---

made with 🌠 by [@starl3xx](https://x.com/starl3xx)
