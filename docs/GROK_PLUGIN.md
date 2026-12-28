# Grok Bot plugin

This repository is the source for the **Ethical Genealogy Agent Kit** plugin.

- Grok Build manifest: [`.cursor-plugin/plugin.json`](../.cursor-plugin/plugin.json)
- Agent Plugins manifest: [`plugin.json`](../plugin.json)
- Team-marketplace manifest: [`.cursor-plugin/marketplace.json`](../.cursor-plugin/marketplace.json)
- Listing form: [grok.com/marketplace/submit-a-plugin](https://grok.com/marketplace/submit-a-plugin)

The private family archive is not part of this plugin. Only the sanitized public kit is published here.

## Install locally

1. Copy this repository to `~/.cursor/plugins/local/ethical-genealogy-agent-kit`.
2. Restart Grok Build, or run **Developer: Reload Window**.
3. Open Customize and confirm the skills, rules, and commands.

Grok Build Terminal UI loads local plugins from `.grok/plugins/`.

## Keep Grok up to date

Grok does not treat every GitHub push the same way.

| Install path | What stays current | What you do |
| --- | --- | --- |
| Official marketplace listing | Clients refresh after Grok publishes a reviewed revision | Push to `main`. CI bumps the patch version when plugin files change. Request a marketplace re-index for that commit. |
| Team marketplace imported from this GitHub repo | Auto Refresh re-indexes `main` about every 10 minutes after the Grok GitHub App is installed | Dashboard → Plugins & MCPs → import `https://github.com/starl3xx/ethical-genealogy-agent-kit` → Enable Auto Refresh |
| Local copy in `~/.cursor/plugins/local/` | Only after you recopy and reload | Recopy the folder, then reload |

Official marketplace updates are reviewed by hand. After Grok publishes a revision, installed copies pick it up on the next restart or window focus.

## Test task

Say “Open my setup page”, or type `/setup`, to choose places and enter archive keys. Say “Open my human desk” to see the page for searches and handwriting that only a person may do. Or ask Grok:

```text
Use the Ethical Genealogy Agent Kit. Show coordinator status if tools/coord.py is present, otherwise explain how to install the kit into a family repository. Do not query FamilySearch.
```

Offline checks:

```bash
python3 tools/validate_plugin.py
python3 -m unittest discover -s tests -v
python3 tools/coord.py check
```
