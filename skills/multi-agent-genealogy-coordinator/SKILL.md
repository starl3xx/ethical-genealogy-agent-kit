---
name: multi-agent-genealogy-coordinator
description: Coordinate genealogy agents in one repository, with claims, archive turns, search logs, blind reviews, the human desk and privacy checks.
---

# Multi-Agent Genealogy Coordinator Skill

Use this skill whenever one or more AI agents research, transcribe, or edit a shared genealogy repository. All state lives in `<git-common-dir>/genealogy-coord/` so linked Git worktrees share live locks and search logs in real time with **zero Git merge conflicts**.

If `genealogy-kit` is on the PATH, run `genealogy-kit coord ...` and `genealogy-kit desk ...` in place of `python3 tools/coord.py ...` and `python3 tools/desk.py ...`. Otherwise, if the current repository has no `tools/coord.py`, run the coordinator from the kit two folders above this skill's folder, which in Claude Code is `${CLAUDE_PLUGIN_ROOT}/tools/`. If you cannot reach the tools, as in a Claude chat, say so in one sentence and use the `genealogy-search-links` skill. The tools need Claude Code or Cowork on the person's own computer.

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
     python3 tools/coord.py turn refused <host> --kind captcha|login|too-many|blocked|error|paywall --why "<what you saw>"
     python3 tools/coord.py log search "<archive>" "<place>" "<query>" --result refused --kind <kind>   # never --result none
     ```
5. **Log searches, inspected pages, and verified dead ends:**
   - **Opened is not read:** log every inspected image or register page immediately:
     ```bash
     python3 tools/coord.py log read "<register>" <page> "<what the image actually says>"
     ```
   - **"Not found" requires a verified positive control:**
     ```bash
     python3 tools/coord.py log search "<archive>" "<place>" "<query>" --result none --control "<known match found>" --missing "<years or pages that the archive does not have, or none>"
     python3 tools/coord.py log search "<archive>" "<place>" "<query>" --result unfinished --missing "<what is left to search>"   # you stopped before the end
     python3 tools/coord.py dead-end "<surname>" "<candidate>" --archive "<archive>" --control "<known match>" --summary "<why ruled out>"
     ```
   - Share newly discovered archive tricks:
     ```bash
     python3 tools/coord.py tactic "<topic>" "<actionable tip>"
     ```
6. **Queue hard-to-read scans for a blind second reading by another provider:**
   Before you upgrade a load-bearing link resting on one faint or cursive scan, strip filenames and image metadata for a model from a *different* AI provider:
   ```bash
   python3 tools/coord.py blind-request <SOURCE_ID> <repo-relative-image> --question "<specific reading question>"
   python3 tools/coord.py blind-prep B001 /tmp/blind-B001 --key /tmp/blind-B001-key.json
   python3 tools/coord.py blind-resolve B001 --reviewer <other-provider> --verdict agreed|disagreed|inconclusive --notes "<transcription>"
   ```
   Two readers that agree lower the risk. They give "probable" at most, because two models can share one error. Only a person or a second record settles the word.
   Put a word that you cannot read on the human desk with `python3 tools/coord.py uncertain add ...`. Never guess it.
7. **Run pre-merge checks and release your claim:**
   ```bash
   python3 tools/coord.py check --strict-branch
   python3 tools/coord.py release <CLAIM_ID> --status done --note "<summary>"
   ```

## Full Workflow Reference

See [MULTI_AGENT_WORKFLOW.md](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/docs/MULTI_AGENT_WORKFLOW.md) and [ETHICAL_ARCHIVE_PLAYBOOK.md](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/docs/ETHICAL_ARCHIVE_PLAYBOOK.md).
