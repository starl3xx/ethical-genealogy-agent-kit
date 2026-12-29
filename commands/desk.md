---
name: desk
description: Open the human desk, where a person runs the searches and reads the handwriting that agents may not or cannot do.
---

# Human desk

If you cannot reach the tools, as in a Claude chat, say so in one sentence and use the `genealogy-search-links` skill. The tools need Claude Code or Cowork on the person's own computer.

1. If `genealogy-kit` is on the PATH, use `genealogy-kit desk` in place of `python3 tools/desk.py`. Otherwise prefer `tools/desk.py` in the current repository when it exists. Otherwise run the copy bundled with this plugin, from inside the family repository. In Claude Code that is `${CLAUDE_PLUGIN_ROOT}/tools/desk.py`.
2. Run `python3 tools/desk.py open --background`. It opens the page in the person's browser. The address that it prints has a code that works for 15 minutes, and only on this computer. It is made for the chat and is no secret, so give it to the person in full, as a link that they can click, even if the browser opened by itself. If the command says that the browser may not have opened, that link is the only way. After that, the browser remembers the desk, and the person can bookmark it.
3. Run `python3 tools/desk.py inbox --who <your name>`. If there are new answers, say in one or two sentences what the person found, and ask if you should go on with them.
4. If the desk is empty, say what it is for: searches on sites that programs may not use, and words that no agent could read. Offer `python3 tools/desk.py demo`, which shows the page with made-up work, and the setup page (`python3 tools/setup.py open --background`) if the kit is new here.
5. The page is for this computer only. For a phone, run `python3 tools/desk.py export` and give the person the file. It holds the names on the desk, so never upload it.
6. On a cloud computer, the person cannot open that page. Send them the text of `genealogy-kit chat` or the exported file.
