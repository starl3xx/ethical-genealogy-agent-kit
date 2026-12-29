# Use the kit with other agents

Every agent gets the same skills and the same tools. Only the way in differs.

We checked the kit with Claude Code, Codex, Hermes and Gemini CLI. The steps for OpenClaw, Muse Code, Claude Duet, OpenAI dots, Skydive and Muse follow their documentation, and we have not run the kit in them yet.

## One command for all tools

Clone the kit, go to the folder of your family research, and run:

```bash
python3 ../ethical-genealogy-agent-kit/tools/kit.py connect --project .
```

This puts `genealogy-kit` in `~/.local/bin`, remembers this folder, and shows the install line for each agent on your computer. From then on, every agent calls the tools the same way:

| Before | Now |
| --- | --- |
| `python3 tools/coord.py status` | `genealogy-kit coord status` |
| `python3 tools/desk.py inbox` | `genealogy-kit desk inbox` |
| `python3 tools/setup.py status` | `genealogy-kit setup status` |
| `python3 tools/tree_file.py check family.ged` | `genealogy-kit tree check family.ged` |
| `python3 tools/archive_apis.py doctor` | `genealogy-kit apis doctor` |
| `python3 tools/loc_bridge.py doctor` | `genealogy-kit loc doctor` |
| `python3 tools/bootstrap_skills.py sync --preset starter` | `genealogy-kit skills sync --preset starter` |

`genealogy-kit` works in the remembered folder, so an agent that starts somewhere else still reaches the same desk. If you are inside another folder that already uses the kit, that folder wins. `genealogy-kit --project FOLDER ...` chooses a folder for one call. `genealogy-kit project` shows the remembered folder, and `--forget` clears it.

## Agents on your computer

| Agent | Install |
| --- | --- |
| Claude Code | `/plugin install ethical-genealogy-agent-kit --marketplace starl3xx/ethical-genealogy-agent-kit` |
| Codex | `codex plugin marketplace add starl3xx/ethical-genealogy-agent-kit` and `codex plugin add ethical-genealogy-agent-kit@ethical-genealogy` |
| Hermes | `hermes plugins install starl3xx/ethical-genealogy-agent-kit --enable` |
| OpenClaw (not tested yet) | `openclaw plugins install git:github.com/starl3xx/ethical-genealogy-agent-kit` |
| Gemini CLI | `gemini extensions install https://github.com/starl3xx/ethical-genealogy-agent-kit` |
| Muse Code (not tested yet) | `muse plugins install ./ethical-genealogy-agent-kit` |
| Grok Build | See [the Grok plugin guide](GROK_PLUGIN.md). |
| Any other agent | `genealogy-kit connect --skills` copies the skills to `~/.agents/skills`. |

- **Gemini CLI:** use version 0.74.1 or later. Version 0.71.1 stops with “Failed to clone Git repository … GIT_CONFIG_SYSTEM”, which is a fault in that version. If you cannot update, clone the kit and run `gemini extensions install ./ethical-genealogy-agent-kit`.
- **Hermes** reads the skills in a project's `.agents/skills` after you run `hermes skills trust` there.
- **OpenClaw** workspaces already have an `AGENTS.md`. `genealogy-kit setup rules --add` adds the kit's rules at its end and leaves your text alone.
- **The guard** stops web requests to archives for people only. It works in Claude Code (`genealogy-kit setup guard on`), Codex (`--for codex`), Hermes (`--for hermes`) and Gemini CLI (`--for gemini`). `python3 tests/live_guard.py` checks it in the real programs. In Codex, the guard sees commands and MCP tools, but not the web search of Codex itself, because that runs at OpenAI. Other agents have the same rules and no guard, so nothing stops them there.

## Cloud agents

These agents run on their own computer in the cloud. They have no guard. `genealogy-kit cloud` prints a message for each one.

### Claude Duet

On Claude's Plugins page, choose **Add**, then **Add marketplace**, and enter `starl3xx/ethical-genealogy-agent-kit`. Add the kit. Claude Duet uses the plugins on your Claude account. Ask it to use the `genealogy-search-links` skill. For the full desk, ask Duet to start a Claude Code session in your family folder.

### OpenAI dots

Connect your computer to your dot in the ChatGPT desktop app, and install the kit in Codex on that computer. Then ask your dot to work in your family folder there. Without a connected computer, ask your dot to clone the kit on its cloud computer and run `python3 tools/kit.py cloud here`.

### Skydive

Send your Skydive agent the message from `genealogy-kit cloud`. It clones the kit and runs:

```bash
python3 tools/kit.py cloud skydive --repo ~/.self
```

That copies the kit into the agent's repository, adds the skills to `skills/`, adds the rules to `soul.md`, and adds the `genealogy-kit` command to the `Dockerfile`. Commit and push the repository.

Other agents in a Skydive organization can read an agent's repository, so keep your research in a private repository of its own. Clone that repository on the agent's computer and run `genealogy-kit project FOLDER --keep-log`. Commit and push the research when you finish. For archive keys, store them as Skydive secrets and run `platform secrets run -- genealogy-kit apis nara --query Lincoln`.

### Muse

Meta documents no way to upload skill files to Muse. Send Muse the message from `genealogy-kit cloud`. It asks Muse to set up the kit as a custom connector and to save how to use it. Muse then runs `python3 tools/kit.py cloud muse`.

## What changes on a cloud computer

- **The desk comes to you in the chat.** `genealogy-kit chat` writes the open work as a message with the links. `genealogy-kit desk export` writes the whole desk as one file, and `genealogy-kit desk import` takes the answers back. In cloud mode, `genealogy-kit` refuses to open the desk page, because a page on a cloud computer can become public.
- **The research needs a lasting home.** `genealogy-kit project FOLDER --keep-log` keeps the log and the desk in `genealogy-log/` inside that folder. Use a private repository for it.
- **Keys stay with the platform.** If the platform adds a key to each request, set `ARCHIVE_KEYS_BY_PROXY=NARA_API_KEY,EUROPEANA_API_KEY` with the names of those keys.
- **Search links work alone.** The `genealogy-search-links` skill carries its own scripts, so it works where the rest of the kit cannot be reached.

## Packages for directories

```bash
python3 tools/kit.py package openai   # a ZIP without hooks for OpenAI's plugin directory
python3 tools/kit.py package claude   # a ZIP for Claude's plugin upload
python3 tools/kit.py package skill    # only the genealogy-search-links skill
python3 tools/kit.py package refresh  # after a change to desk_sites.py, archives.py, archives.json or search_links.py
```
