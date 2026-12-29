---
name: multi-agent-genealogy-coordinator
description: >-
  Coordinate multiple AI agents (Claude, Codex, Gemini, Grok Bot, Grok Build) researching a family
  history repository in parallel Git worktrees with zero file collisions,
  collision-free source/scan ID reservations, per-site rate-limit turn-taking,
  positive-control negative searches, cross-provider blind handwriting
  verification, a human desk for searches and handwriting that only a person may do,
  and pre-merge privacy/integrity checks via tools/coord.py.
---

# Multi-Agent Genealogy Coordinator Skill

Use this skill whenever one or more AI agents research, transcribe, or edit a shared genealogy repository. All state lives in `<git-common-dir>/genealogy-coord/` so linked Git worktrees share live locks and search logs in real time with **zero Git merge conflicts**.

If this skill is loaded from the Claude Code or Grok plugin and the current repository has no `tools/coord.py`, run the coordinator from the plugin install path, or install the kit into the repository first.

## Core Operating Loop

1. **Work in an isolated branch/worktree — never edit `main` directly.**
   ```bash
   git worktree add -b research/<topic> ../<repo>-<topic> origin/main
   ```
2. **Check live board & prior searches before querying any archive:**
   ```bash
   python3 tools/coord.py status
   python3 tools/coord.py log seen "<Place>" [year]
   ```
3. **Claim your ancestral line and reserve source/scan IDs atomically:**
   ```bash
   python3 tools/coord.py claim "<line or task>" --people 14,15 --who <agent-name>
   python3 tools/coord.py reserve US 5 --note "1880 federal census sheets"
   ```
4. **Take turns on every archive website (shared circuit breaker):**
   ```bash
   python3 tools/coord.py turn run archive.org --gap 5 -- <command>
   ```
   - `familysearch.org` and `www.familysearch.org` are **hard-LOCKED** by default (human-only). Never run scripts against FamilySearch.
   - Thirteen more archives are **hard-LOCKED** because their terms or their servers refuse programs, such as Matricula, FreeBMD, ScotlandsPeople, and Archion. `python3 tools/coord.py who HOST` gives the reason for any archive, and `python3 tools/coord.py turn list` shows them all with the reason and the terms.
   - Put every search that a person must run on the **human desk**. It makes the link or the search line that the archive understands. When you start work, read the answers:
     ```bash
     python3 tools/desk.py sites
     python3 tools/desk.py ask --site familysearch --given Anna --surname Keller --from 1880 --place "Dubuque, Iowa" \
       --title "Anna Keller in the 1880 census" --why "Who lived with her?" --branch "Keller" --who <agent-name>
     python3 tools/desk.py inbox --who <agent-name>      # then: take ID, and close ID "what you did"
     python3 tools/desk.py open --background             # opens the page for the person
     ```
   - If any archive serves a Cloudflare challenge, CAPTCHA, or `HTTP 429`, stop immediately and trip the shared breaker:
     ```bash
     python3 tools/coord.py turn refused <host> --why "<reason>"
     ```
5. **Log searches, inspected pages, and verified dead ends:**
   - **Opened is not read:** log every inspected image or register page immediately:
     ```bash
     python3 tools/coord.py log read "<register>" <page> "<what the image actually says>"
     ```
   - **"Not found" requires a verified positive control:**
     ```bash
     python3 tools/coord.py log search "<archive>" "<place>" "<query>" --result none --control "<known match found>"
     python3 tools/coord.py dead-end "<surname>" "<candidate>" --archive "<archive>" --control "<known match>" --summary "<why ruled out>"
     ```
   - Share newly discovered archive tricks:
     ```bash
     python3 tools/coord.py tactic "<topic>" "<actionable tip>"
     ```
6. **Queue hard-to-read scans for cross-provider blind verification:**
   Before confirming a load-bearing link resting on one faint or cursive scan, strip filenames and image metadata for an independent model from a *different* AI provider:
   ```bash
   python3 tools/coord.py blind-request <SOURCE_ID> <repo-relative-image> --question "<specific reading question>"
   python3 tools/coord.py blind-prep B001 /tmp/blind-B001 --key /tmp/blind-B001-key.json
   python3 tools/coord.py blind-resolve B001 --reviewer <other-provider> --verdict agreed|disagreed|inconclusive --notes "<transcription>"
   ```
   Put a word that you cannot read on the human desk with `python3 tools/coord.py uncertain add ...`. Never guess it.
7. **Run pre-merge checks and release your claim:**
   ```bash
   python3 tools/coord.py check --strict-branch
   python3 tools/coord.py release <CLAIM_ID> --status done --note "<summary>"
   ```

## Full Workflow Reference

See [`../../docs/MULTI_AGENT_WORKFLOW.md`](../../docs/MULTI_AGENT_WORKFLOW.md) and [`../../docs/ETHICAL_ARCHIVE_PLAYBOOK.md`](../../docs/ETHICAL_ARCHIVE_PLAYBOOK.md).
