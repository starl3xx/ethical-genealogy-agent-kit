---
name: coord-status
description: Show the shared genealogy coordinator board, active claims, and archive locks.
---

# Coordinator status

1. Prefer `tools/coord.py` in the current repository when it exists.
2. Otherwise run the copy bundled with this plugin. In Claude Code that is `${CLAUDE_PLUGIN_ROOT}/tools/coord.py`.
3. Run `python3 tools/coord.py status`.
4. Summarize active claims, reservations, locked archive sites, and pending handwriting checks.
