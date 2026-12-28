---
name: ethical-genealogy
description: Run ethical family-history research with Grok Bot or Grok Build. Use when the user asks about genealogy, family history, archive records, census or parish scans, handwriting, or coordinating multiple research agents.
---

# Ethical Genealogy

Use this skill for family-history research, archive lookups, transcription, and multi-agent coordination.

## Find the kit tools

1. If the current repository already has `tools/coord.py`, use those files.
2. Otherwise use the copies bundled with this plugin. In Grok Build they live under the plugin install path.
3. Read the matching skill before a specialized task:
   - Coordinator loop: `skills/multi-agent-genealogy-coordinator/SKILL.md`
   - Library of Congress: `skills/library-of-congress-ethical-access/SKILL.md`
   - Scan cleanup: `skills/archival-document-restore/SKILL.md`

## Required habits

- Check `python3 tools/coord.py status` before starting shared research.
- Work in a dedicated Git worktree. Leave `main` to the coordinator.
- Wrap archive requests in `python3 tools/coord.py turn run <site> --gap 5 -- <command>`.
- Keep FamilySearch human-only.
- Log searches and every page actually read.
- Mark uncertain handwriting instead of guessing.
- Keep living people and secrets out of Git.

## Install the tools into a family repository

When the user wants the kit inside their own archive:

```bash
python3 tools/bootstrap_skills.py install-local
python3 tools/coord.py status
```

Copy `AGENTS.template.md` to `AGENTS.md` if the repository does not already have research rules.
