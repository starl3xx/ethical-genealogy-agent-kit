# Privacy policy

This policy covers the Ethical Genealogy Agent Kit and its plugins. Last updated 29 December 2026.

## What we collect

Nothing. The kit has no account, no analytics and no server of ours. We never receive your research, your files or your keys.

## What stays on your computer

The kit keeps your work in your own research folder:

- The research log, the human desk and the handwriting queue are in the coordinator folder. In a Git repository that is `genealogy-coord` inside the `.git` folder. Elsewhere it is `.genealogy-coord`.
- The private list of living people and the monthly count of requests for each key are in that same folder.
- Archive keys that you enter on the setup page are saved in a `.env` file that only your user account can read.
- Downloaded archive data can be cached in `.cache`.
- If you use the `genealogy-kit` command, it remembers the folder of your research in `~/.config/genealogy-kit/config.json`.

These files stay until you delete them.

## What goes to other services

The kit contacts another service only when you or your agent run one of these actions:

| Action | Service | What it receives |
| --- | --- | --- |
| Search an archive | The archive you chose, such as the Library of Congress, the U.S. National Archives, GovInfo, the New York Public Library, Europeana, DPLA, the Internet Archive or Hugging Face | The words of the search, and your key for that archive if you added one |
| Open the website of the Library of Congress with its key | `www.loc.gov` | That key holds the email address that you gave to the Library, and it goes with each request to this site |
| Test a key on the setup page | The archive that issued the key | That key, once |
| Check whether a program may search a site | That site | One request for its `robots.txt` |
| Add outside skills or the family tree program | GitHub | A request for those public files |

Each service handles what it receives under its own privacy policy.

A search link for an archive that only a person may use is made on your computer. The archive sees that search only when you open the link yourself.

## The guard

In Claude Code and Cowork, the guard looks at each web request, web search and shell command before it runs, but only in a folder where the kit is in use. It refuses requests to archives that are for people only, and requests that contain a name from your private list of living people. It sends nothing and writes nothing.

## Living people

The kit treats a person as living unless a record proves the death or the birth was more than 110 years ago. Its tools hide living people in family tree files and check for their names before you share something.

## Your AI assistant

What you type or upload in Claude or another assistant is handled by that provider under its own privacy policy.

## Children

The kit collects nothing from anybody, so it also collects nothing from children.

## Contact

Questions about privacy go to [GitHub issues](https://github.com/starl3xx/ethical-genealogy-agent-kit/issues). Do not put private family details in a public issue.
