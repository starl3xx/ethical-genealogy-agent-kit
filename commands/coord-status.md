---
name: coord-status
description: Show the shared genealogy coordinator board, active claims, and archive locks.
---

# Coordinator status

If you cannot reach the tools, as in a Claude chat, say so in one sentence and use the `genealogy-search-links` skill. The tools need Claude Code or Cowork on the person's own computer.

1. If `genealogy-kit` is on the PATH, use `genealogy-kit coord` in place of `python3 tools/coord.py`. Otherwise prefer `tools/coord.py` in the current repository when it exists.
2. Otherwise run the copy bundled with this plugin. In Claude Code that is `${CLAUDE_PLUGIN_ROOT}/tools/coord.py`.
3. Run `python3 tools/coord.py status`.
4. Summarize active claims, reservations, locked archive sites, and pending handwriting checks.
