---
name: coord-check
description: Run the genealogy pre-merge integrity, image, and privacy leak checks.
---

# Coordinator check

1. Prefer `tools/coord.py` in the current repository when it exists.
2. Otherwise run the copy bundled with this plugin. In Claude Code that is `${CLAUDE_PLUGIN_ROOT}/tools/coord.py`.
3. Run `python3 tools/coord.py check`.
4. Report every error. Do not treat a dirty check as ready to merge.
