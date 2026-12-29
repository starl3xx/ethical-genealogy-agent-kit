---
name: setup
description: Set up the kit for this family. Choose places, add the skills for them, get free archive keys on a local page, and add the rules.
---

# Setup

If you cannot reach the tools, as in a Claude chat, say so in one sentence and use the `genealogy-search-links` skill. The tools need Claude Code or Cowork on the person's own computer.

The person may say “Set up the Ethical Genealogy Agent Kit and open the setup page.” or “Open my setup page.”

1. If `genealogy-kit` is on the PATH, use `genealogy-kit setup` in place of `python3 tools/setup.py`. Otherwise prefer `tools/setup.py` in the current repository when it exists. Otherwise run the copy bundled with this plugin, from inside the family repository. In Claude Code that is `${CLAUDE_PLUGIN_ROOT}/tools/setup.py`.
2. Run `python3 tools/setup.py status`. It says what works and what is missing.
3. Run `python3 tools/setup.py open --background`. It opens the setup page in the person's browser. The address that it prints has a code that works for 15 minutes, and only on this computer. It is made for the chat and is no secret, so give it to the person in full, as a link that they can click, even if the browser opened by itself. If the command says that the browser may not have opened, that link is the only way. The person can do everything there.
4. If the person wants you to do it, ask one question: where did the family live, and which subjects matter most? Then run `python3 tools/setup.py areas` to see the names, and `python3 tools/setup.py choose us nl news` with the ones that fit. Several are fine, but choose only what they work on now.
5. When they agree, run `python3 tools/setup.py skills`, and `python3 tools/setup.py rules` if there is no AGENTS.md.
6. Keys are for the person only. Never ask for a key in the chat, never read `.env`, and never send an email or a form for them. Open the page at the right place with `python3 tools/setup.py open --background --step keys`. If somebody pastes a key in the chat, do not repeat it. Say that it is now in the chat log, and that they should ask the archive for a new one and enter it on the page.
7. Run `python3 tools/setup.py status` again, and say in two sentences what works now and what still waits for an answer.
