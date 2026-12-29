---
name: ethical-genealogy
description: Run ethical family-history research with Grok Bot or Grok Build. Use when the user asks about genealogy, family history, archive records, census or parish scans, handwriting, or coordinating multiple research agents.
---

# Ethical Genealogy

Use this skill for family-history research, archive lookups, transcription, and multi-agent coordination.

## Find the kit tools

1. If the current repository already has `tools/coord.py`, use those files.
2. Otherwise use the copies bundled with this plugin. In Grok Build they live under the plugin install path.
3. Read the matching skill or playbook before a specialized task:
   - Coordinator loop: `skills/multi-agent-genealogy-coordinator/SKILL.md`
   - Library of Congress: `skills/library-of-congress-ethical-access/SKILL.md`
   - Scan cleanup: `skills/archival-document-restore/SKILL.md`
   - Family story, PDF, or EPUB: `docs/NARRATIVE_HISTORY.md`
   - GPS grading, namesakes, blank fields, Latin names, Galicia routing: install `genealogy-research` with `python3 tools/bootstrap_skills.py sync --preset starter`, then read that skill. House rules in this kit override any FamilySearch MCP instructions in upstream skills.

## Required habits

- Check `python3 tools/coord.py status` before starting shared research.
- Work in a dedicated Git worktree. Leave `main` to the coordinator.
- Wrap archive requests in `python3 tools/coord.py turn run <site> --gap 5 -- <command>`. Before the first request, ask who may search there: `python3 tools/coord.py who <site>`. If nobody has checked it, `--look` reads its `robots.txt` once.
- Keep FamilySearch human-only. This rule wins over an installed skill that says something else, such as “use the connected FamilySearch MCP server” or “use the person's signed-in browser”.
- Keep these archives human-only too, because their terms or their servers refuse programs: Matricula, FreeBMD, FreeCEN, FreeREG, ScotlandsPeople, Archion, Filae, Geneanet, Portale Antenati, the Ellis Island database, Find a Grave, Ancestry and MyHeritage. This includes the Matricula commands of three outside skills (German, Polish and Hungarian). Give the person a search link, the name variants and the years. `coord.py turn status <site>` shows the reason.
- Put every search that a person must run on the human desk, with `python3 tools/desk.py ask`. Read what the person found with `python3 tools/desk.py inbox`. If the person asks for the desk, run `python3 tools/desk.py open --background`.
- If the kit is new here, a key is missing, or the person says “Set up the Ethical Genealogy Agent Kit and open the setup page”, run `python3 tools/setup.py open --background`. The person chooses the places, adds the skills and enters the keys on that page. Never ask for a key in the chat. `python3 tools/setup.py status` shows what works.
- Log searches and every page actually read.
- Settle one parent-child link at a time. A matching name is not an identity.
- Write a family story only after the line is tested. Follow `docs/NARRATIVE_HISTORY.md`.
- Mark uncertain handwriting instead of guessing, and put it on the human desk with `python3 tools/coord.py uncertain add`.
- Keep living people and secrets out of Git. A person counts as living unless a record proves the death or the birth was more than 110 years ago (`python3 tools/living.py rule`). Keep their names out of every web search, and run `python3 tools/living.py scan PATH` before anything goes out.

## Install the tools into a family repository

When the user wants the kit inside their own archive:

```bash
python3 tools/bootstrap_skills.py install-local
python3 tools/coord.py status
```

Copy `AGENTS.template.md` to `AGENTS.md` if the repository does not already have research rules.
