# Ethical Genealogy Agent Kit

Research your family history with Claude while respecting the rules of each archive and the privacy of living relatives. Claude makes ready-made search links for more than 60 archives, checks whether a program may search more than 200 archives, and tests each parent-child link before it goes further back.

## Try it

- "Make a FamilySearch link for Anna Keller, born in 1880 in Dubuque, Iowa."
- "May a program search this archive: https://www.familysearch.org?"
- "Help me prove who the parents of Thomas Lincoln were, one generation at a time."
- "Open my human desk."

## What works where

In a Claude chat, the `genealogy-search-links` skill makes search links and checks archive rules. The research rules in the other skills apply there too.

In Claude Code and in Cowork on your computer, the full kit works. It needs Python 3.10 or newer and no other packages.

- **setup** opens a page on your computer where you choose the places your family lived and add free archive keys.
- **desk** opens the human desk, where you run the searches that only a person may run and read handwriting that Claude could not.
- **coord-status** and **coord-check** show the shared research log and check your research folder for mistakes and private details.

## What the plugin runs

The skills tell Claude which of the plugin's Python tools to run. The tools are in the `tools` folder of this plugin and in the `scripts` folder of some skills.

In Claude Code and Cowork, a guard runs before each web request, web search and shell command. It acts only in a folder where the kit is in use. It refuses requests to archives that are for people only, such as FamilySearch, and requests that contain a name from your private list of living people. It never approves a request. You can switch it off on the setup page.

The desk and the setup page are small web pages that only your own computer can open.

## Data and services

The kit sends nothing to its makers. Your research stays in your own folder. When you ask for a search, the words of that search go to the archive you chose:

- Library of Congress: `loc-sanborn-maps.s3.us-west-2.amazonaws.com`, `data.labs.loc.gov`, `lx2.loc.gov`, `id.loc.gov`, `tile.loc.gov`, and `www.loc.gov` after the Library approves your access
- Other archives: `catalog.archives.gov`, `api.govinfo.gov`, `api.repo.nypl.org`, `api.europeana.eu`, `api.dp.la`, `archive.org`, `huggingface.co`
- GitHub, only when you choose to add outside skills or the family tree program: `api.github.com`, `raw.githubusercontent.com`
- Any archive site whose rules you ask the kit to check, for one request to its `robots.txt`

Archive keys are optional. You enter them on the setup page, which saves them in a `.env` file on your computer. Each key goes only to the archive that issued it.

Read the [privacy policy](https://github.com/starl3xx/ethical-genealogy-agent-kit/blob/main/PRIVACY.md) for the details.

## If something does not work

- If a command says that Python is missing, install Python 3.10 or newer from [python.org](https://www.python.org/downloads/).
- If the desk does not open, click the link that Claude gives you. It works for 15 minutes on that computer.
- If a search is refused, Claude explains why and offers a link that you can open yourself.

## More

The [full guide](https://github.com/starl3xx/ethical-genealogy-agent-kit#readme) covers every tool. Report problems in [GitHub issues](https://github.com/starl3xx/ethical-genealogy-agent-kit/issues).

MIT license.
