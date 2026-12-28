---
name: desk
description: Open the human desk, where a person runs the searches and reads the handwriting that agents may not or cannot do.
---

# Human desk

1. Prefer `tools/desk.py` in the current repository when it exists. Otherwise run the copy bundled with this plugin, from inside the family repository. In Claude Code that is `${CLAUDE_PLUGIN_ROOT}/tools/desk.py`.
2. Run `python3 tools/desk.py open --background`. It opens the page in the person's browser. Give the person the address that it prints too.
3. Run `python3 tools/desk.py inbox --who <your name>`. If there are new answers, say in one or two sentences what the person found, and ask if you should go on with them.
4. If the desk is empty, say what it is for: searches on sites that programs may not use, and words that no agent could read. Offer `python3 tools/desk.py demo`, which shows the page with made-up work, and the setup page (`python3 tools/setup.py open --background`) if the kit is new here.
5. The page is for this computer only. For a phone, run `python3 tools/desk.py export` and give the person the file. It holds the names on the desk, so never upload it.
