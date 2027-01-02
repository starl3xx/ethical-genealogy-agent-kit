# Changelog

## 1.0.58 — 2027-01-02

- **Your family tree as a picture.** The skill `genealogy-research` by Stas Kulesh moved to its version of 29 December 2026. It draws the whole family as one page that you can click through or print as a poster, and the ancestors of one person as a fan. The [README](README.md#your-family-tree-file-gedcom) has the commands.
- Draw the picture from the copy that `tree_file.py copy` makes, and not from your own tree file. In our tests with made-up families, the picture tools alone showed some living people whom the kit hides. From the copy, they showed none. The rules at the top of the skill say so to your agent.
- The skill also has a new guide to Portuguese parish books, help with Catholic families in Austrian Galicia, and steps for a long page search. Its guide to FamilySearch now refuses a server that FamilySearch did not approve. The rule of the kit stays stricter: FamilySearch is for a person only.
- It has a guide for changing a tree on a website such as Ancestry. Your agent may prepare the list of changes, and you make each change yourself.
- To get it: the setup page, or `python3 tools/bootstrap_skills.py sync --source genealogy-research`.

## 1.0.57 — 2027-01-01

- **A claim can point to the exact spot in the scan.** `claims.py add ... --place media/Scans/register.pdf page=14 label="fol. 7v" box=0.12,0.40,0.55,0.06` keeps the file, the page and a box on it. Give `--place` again for an entry that runs over two pages: it stays one source and one origin.
- The claim list keeps the SHA-256 of the scan. When the file changes, `claims.py check` says so and leaves the box out. The tool refuses a page that the file does not have, a box that does not lie on the page, and a file outside your project.
- When you add a source again without `--place`, its places stay. `--place none` takes them away.
- For other programs: [the format](tools/scan_place.py) and [invented examples](tests/fixtures/places/places.json), with an entry over two pages, a turned PDF page and a photo that lies on its side.

## 1.0.56 — 2027-01-01

**Please update if you add scans or PDFs to jobs on the human desk.** Until now, the desk deleted such a file 30 days after its job was closed, also when it was the only copy. Now it never deletes the only copy.

- The desk lets a file go only when a commit of your project has the same bytes (without Git: when the same file lies in the project). It looks again right before it deletes. A file that is only staged counts as no copy.
- A file that stays says *only here* on its card. You can delete it there, and the page asks you first.
- After the update, open the desk once. Files that had a date for their deletion then lose that date and stay. An agent can do the same with `python3 tools/desk.py clean`.
- A file on the desk that belongs to no job stays too, and `clean` tells you about it.
- For programs that read `desk.json`: the board now has `file_rule` 2, and such a file has `only_copy` and `keep`. [Two example boards](tests/fixtures/desk-files.json) show the same work before and after.
- `coord.py log search --result unfinished --missing "pages 40-52"` is for a search that you stopped before the end. It is no “not found”, and `dead-end` is refused until somebody finished it.
- `desk.py list --status sent` shows the letters that wait for a reply, the longest wait first.
- The [README](README.md#updating) says how a bot can follow this project.

## 1.0.55 — 2027-01-01

**Please update if you use Legacy, Ancestris or Family Historian and mark things as private there.** Until now, `tree_file.py` did not know the marks of these programs. What you marked as private was in the answers of `find`, `compare` and `page`, and in the file that `copy` makes to share. If you sent such a copy to somebody, look at it again.

- `tree_file.py` now knows `_PRIV` (Legacy, Ancestris) and the private and living flags of Family Historian (`__PRIVATE` and `__LIVING` below `_FLGS`). The standard mark `RESN` worked before. Your tree file stays as it is.
- `tree_file.py compare` now says in its answer what it does not look at: full dates, places, notes, sources and quotations. In our test it found no difference after a whole citation was gone. So no difference does not mean that nothing is lost.
- `coord.py log search --missing "1824, the volume is lost"` keeps what a search could not cover. The gap stands beside each “not found” in `log seen`, `log recent` and `log grid`, and a dead end says that it does not cover that part. Use `--missing none` when you looked and there is no gap.
- New guide: [Two Records, or One Voice Twice?](docs/INDEPENDENT_EVIDENCE.md) One person can stand behind a death certificate, an obituary and an online tree. The guide says how to count that, also in the claim list.
- New in the [privacy checklist](docs/PRIVACY_AND_ZERO_LEAKS.md#before-you-share-a-branch-online): five points to look at before you put a branch of your tree on a website.
- The archive playbook has a tip for *Chronicling America*: try each spelling alone.

## 1.0.54 — 2027-01-01

**Please update if your tree has names such as "Mary /Jones/ mother of Alice Quill".** Until now, `find`, `line`, `gaps`, `check`, `compare` and `page` of `tree_file.py` showed such a name as it is, also when Alice Quill may be living. `copy` told you to read that line. If you shared a web page from `page`, look at the names in it.

- Every command now leaves out the part of a name that names a living person, and keeps the own name of the person who died ("Mary Jones"). A line tells you the number of the record, and your tree file stays as it is.
- The kit takes a newer version of open-genealogy-kit (1 January 2027), which closes a part of the same gap in the copy. Get it with `python3 tools/tree_file.py install`, or with the button on the setup page. Without it, `copy` does not run.
- Two limits: a first name alone ("mother of Alice") stays, and so does a name that somebody who died has too.

## 1.0.53 — 2026-12-31

The first day with a real key for the U.S. National Archives (NARA) Catalog showed two traps.

- `archive_apis.py nara` showed at most 5 page images of a record and did not say so, also for a file of 30 pages. Now `imageCount` gives the real number, `--naid NUMBER` shows up to 100, and `--images all` shows every page. A note appears when there is more than the answer shows.
- The catalog reads a hyphen after a space as "without this word". So a search for the exact title of a record can find nothing. The tool now says that such an empty answer is not a "not found", and what to write instead.
- The archive playbook has both traps, what we saw of the 1930 census in the catalog, and how the answer to a key request arrives.

## 1.0.52 — 2026-12-30

- A person without any date no longer counts as living when a parent was born long ago. The kit takes 100 years as the highest age of a parent, and then the usual 110 years: a child of somebody born in 1815 or before does not count as living in 2026. This goes on to the grandchildren. It holds only for a child by birth. A person with a date of their own, also one that the kit cannot read, is judged by that date as before.
- `living.py rule --parent-born YEAR` gives the answer for one person.
- Names that `from-tree` put on your private list before stay there. To take one off: `python3 tools/living.py remove "Given Surname"`.
- The [test cases](tests/fixtures/living-cases.json) for other programs are version 4, with 59 cases for the rule. `child-of-an-old-parent` has a new answer. A program that hides more than this is still right.

## 1.0.51 — 2026-12-30

**Please update if your private list has a living person with a surname such as "García de la Torre" or "Silva dos Santos".** The list took such a name, and the scan and the guard did not find it when the small words stood in it. You do not have to add the name again.

- The scan finds each name of the list in its own spelling. Rules for small words ("de la", "van der") only add shorter spellings.
- The list takes a name with a part of one letter, such as "Ø Eda", and looks for the whole name. An initial with a dot is still refused. Run `python3 tools/living.py from-tree FILE.ged --write` again if your tree has such a name.
- A date with a month in Danish ("marts"), Polish, Finnish or Russian counts now. Until now it was unknown, so the kit hid more people than it had to.
- The [test cases](tests/fixtures/living-cases.json) for other programs are version 3, with 53 cases for the rule and 20 searches.

## 1.0.50 — 2026-12-30

**Please update if your tree or your list has a person with one of these: a date in another calendar, a single name, a name in a script of Asia, or an adoptive or foster parent.** Until now the kit could count such a living person as dead, or not look for the name. After the update, run `python3 tools/living.py from-tree FILE.ged --write` again, and add the names that you put on the list by hand.

- A date counts only when the kit can read all of it. A year of the Islamic, Hebrew, Persian or Buddhist calendar, a Japanese era, digits of another script, and a word that the kit does not know make the date unknown. An unknown birth year means living. Dates with the months of nine more languages still count.
- "c1915" is an estimated year, and "1915-25" and "1915/1925" are ranges. Until now the kit read all three as exactly 1915.
- The private list takes a single name, such as "Rinawati". The scan and the guard find it as a whole word. They also find names in Chinese, Japanese, Korean and Thai, where no space shows the word, and names in Hindi, Bengali and other scripts that write vowels as marks.
- `from-tree` reads a name with the surname first (`/Wang/ Xiaoming`), and the same name in another script (`ROMN`, `FONE`, `TRAN`).
- The birth year of a child says something about the age of a parent only when it is a child by birth, and not when the tree file says adopted, foster or step.
- The [test cases](tests/fixtures/living-cases.json) for other programs are version 2: 21 new cases for the rule, `kinds` for the kind of child, and 14 `searches` for names in a text.
- `tree_file.py` hid these people already, also in the copy to share.

## 1.0.49 — 2026-12-30

- Two tips in the [archive playbook](docs/ETHICAL_ARCHIVE_PLAYBOOK.md): page addresses of NewspaperArchive, and the old GenForum boards.

## 1.0.48 — 2026-12-30

- A private list of living people that is away for a moment, for example on a drive or in iCloud, no longer counts as "no list". Until now the next change wrote a new list in its place, and the guard let the names through.
- Now `living.py`, `coord.py check` and the guard stop and say so until the list is back. The kit remembers in a small file beside the list, without a name in it, that there is one. For a list that you have already, the next `living.py list` or `coord.py check` makes this file. If the list is gone for good, start again with `python3 tools/living.py new`.
- The guard also refuses requests while the folder that `GENEALOGY_COORD_DIR` names is away.
- For programs that use the kit: a list that is gone raises `living.ListGone`, and nothing is written. `living.save` and `living.add` take `expected=True` (the list must be there) and `expected=False` (the person said to start a new one).
- New: [test cases](tests/fixtures/living-cases.json) for the rule that says who counts as living, with invented people. Another program can read the same file. It may hide more people than the kit, and never fewer.

## 1.0.47 — 2026-12-29

- The setup page shows each skill as soon as it is in place. Since the new desk came out, the page asked for the progress only every five seconds, so a short installation showed none.

## 1.0.46 — 2026-12-29

- New: a copy of your family tree file that you can share. `python3 tools/tree_file.py copy family.ged --output cousin.ged` leaves out the name, dates, places and notes of each person who may be living, also in the notes about other people. With `--root` it copies one branch only. Your own file stays as it is.
- The copy is strict. Two rules decide who may be living, and one of them is enough to hide a person. The kit reads the finished copy again before it saves it, and tells you which lines to read first. If something does not fit, there is no copy.
- The copy has no folders of your computer in the lines about photos, and no name or address of the person who made the tree.
- `living.py from-tree` also reads baptisms, burials and cremations. A person with only a baptism in 1720, or a death about 1750, no longer counts as living.

## 1.0.45 — 2026-12-29

- Family tree files: the kit takes version 0.2.0 of open-genealogy-kit. It also hides living people in descriptions of land and in the homes of a family. Get it with `python3 tools/tree_file.py install`, or with the button on the setup page. The version that you have goes on working until then.
- The new version gives its findings in pages. `tree_file.py check` reads all of them, so no mistake in a large tree gets lost.
- `find`, `line` and `gaps` say what is missing when you give only the tree file.
- Thanks to ParaProServices, who corrected both points that we reported within a few hours: short forms of options, and three archives that are for a person only.

## 1.0.44 — 2026-12-29

- The human desk shows files as small cards, and the button *Send to agents* stays in view, also with many files, in a low window and on a phone.
- A decision with a file shows that file once after you choose, not twice.

## 1.0.43 — 2026-12-29

- The human desk takes a file with every answer: also with *Not there*, *Blocked* and *Skip*, and with a decision. A picture that you paste never changes the answer that you chose. A small × takes a file away again, as long as no agent works with it.
- Files no longer fill your disk. When an agent closes a job, a file that lies in your project already, byte for byte the same and in Git, leaves the desk. Any other file stays for 30 days, and the desk tells the agent to save it. A file of a job that still waits is never deleted. `desk.py clean --dry-run` shows what would go.
- `desk.py inbox --json` and the MCP tool `desk_inbox` give agents the place of each file.
- NewspaperArchive for Iowa: the way to free access through the State Historical Society is now easier to understand.

## 1.0.42 — 2026-12-29

- The human desk is easier to use with a finger, with the keyboard, and with a screen reader: larger areas to click, a clear ring around the thing that has the focus, and names for each part of the jump menu (Cmd+K or Ctrl+K).
- An answer opens its fields without drawing the page again. The scan stays where it is while you choose a reading.
- Paste a picture on a job before you choose an answer: the desk now takes it as *Found*. Until now it did nothing.
- A click beside a window closes it, but never a lead that you have begun to write.

## 1.0.41 — 2026-12-29

- The human desk has a new page. The list and the open job stand side by side and scroll on their own, and the answers stay in view at the bottom. Keys 1 to 4 choose an answer. Paste a link, a quote or a picture anywhere on a job, and it goes into the answer.
- Letters and visits have their own tab, *Outreach*. *Park* puts a job aside without an answer. *Companion* makes one narrow column that fits beside the website of an archive. Cmd+K or Ctrl+K jumps to any job.
- New tab *Decisions*: an agent asks you to choose between two to eight ways (`desk.py decide`). A blind review comes here when the two readers do not agree.
- Handwriting: move between the words of one scan, straighten a crooked film, compare before and after, and use a magnifier. As before, nothing redraws or guesses a letter.
- *+ Lead* gives all agents a hint, a photo or a PDF. The dot at the top shows which agent works on what, and which one waits for you. An answer reaches an open page at once.
- For agents: `desk.py watch` reports each new answer, `desk.py handoff` sums up all of them, and `tools/desk_mcp.py` gives them the desk as MCP tools. It runs on your computer only, opens no website, and never returns the key of the desk.
- The desk reads the same board file as before.
- A new logo and new banners.

## 1.0.40 — 2026-12-29

- New: `coord.py log grid` shows what was read so far. For each register it lists the pages that somebody logged, and the pages between them that nobody read. For each archive and place it counts the searches that found something, found nothing, or were refused. A page that nobody logged counts as not read.
- New: one test file that holds the promises of the kit (`tests/test_rules_bite.py`). Each test does what an agent must not do, through the same command that an agent would use, and the kit must refuse: a search in an archive that is for people, a “not found” without a control, a refusal that is logged as “not found”, a claim without the words of its source, a guessed word, a living person's name in a web search, an order that hides in a pasted page, a run without limits, and more. If a change takes the teeth out of a rule, its test fails.

## 1.0.39 — 2026-12-29

- New: a list of claims, each with the exact words of its source (`tools/claims.py`, also `coord.py claim-list`). `add` refuses a claim without a quote, and a quote that is not in the transcript that you name. `check` looks again later, and says when a transcript changed.
- A claim is open, proved or refuted. An index, a copy and a second reading of one register entry are one origin and count once. A parent link needs two origins, or your reason why one is enough. A word inside `[?Kampen]` or `[Miller|Muller]` never counts as read.
- A refuted claim stays in the list with its reason, so that the next agent does not prove the same wrong thing. A review by an AI never changes the state. `summary` shows per generation what is proved, refuted and open.
- New: a score by rules for “is this the same person?” (`tools/same_person.py`, also `coord.py same-person`). It gives points for each field and one of three answers. The middle answer is for a person, and it is wide on purpose. With `--many`, two candidates that both fit are never both called the same person.
- New: rules for a run without a person (`tools/run.py`, also `coord.py run`). A run needs a limit of minutes and of requests, a reason for every stop, and a hand-over with five parts. “Not checked” may not be empty. Only the person sets the switch `go`, `wait` or `stop`.

## 1.0.38 — 2026-12-29

- New: an edition for Claude's plugin directory. `tools/claude_directory.py` builds it, and GitHub Actions keeps it on the branch `claude-directory`. See [Claude's plugin directory](docs/CLAUDE_DIRECTORY.md).
- New: a [privacy policy](PRIVACY.md) that says what stays on your computer and what goes to an archive.
- `.env.example` now uses `YOUR_API_KEY` for its examples, and the restore skill links to the OCRmyPDF installation guide.

## 1.0.37 — 2026-12-29

- New: a test of reading quality from your own settled words (`tools/reading.py`, also `coord.py reading`). `set` makes a private test from the words that a person read on the desk. `sheet` gives a reader the pictures under neutral names, without the answers. `score` compares: right and certain gives 1 point, “cannot read” gives 0, and wrong and certain costs 2.
- `reading.py qualify` says if a model may be the blind second reader: no word wrong and certain, and enough words right. Under 20 words it says no. A pass is no proof for the next word.
- Two AI readers that agree now give “probable” at most. Three outside projects measured that two models share the same error. The texts of `blind-resolve` and the guides say so, and a person or a second record settles the word.
- `reading.py order` checks a list of entries of a register: each date must lie between its neighbours, and the numbers must run on. A flag is a question, not an error.
- `reading.py changes BEFORE AFTER` lists each change that a correction step made to a name, a date, a number or a marked word. A person decides those.
- The handwriting queue keeps the SHA-256 of each scan. If the file changes after a word was queued, `list` and the desk say so, and `resolve` asks you to look again.
- `uncertain add --iiif URL` and `uncertain cite ID` give the place of a word on the archive's own IIIF image, and the reading as a W3C Web Annotation. The command writes text and opens nothing.

## 1.0.36 — 2026-12-29

- A search that was stopped now has its own name. A CAPTCHA, a login page, “too many requests”, a block page, a server error and a paywall are six kinds of refusal (`tools/refusals.py`). Log such a search with `coord.py log search ... --result refused --kind captcha`. It needs no control, and it can never be a “not found”.
- If an agent gives the status or the saved page of an answer (`--status`, `--body-file`), the log refuses `none` for an answer that looks like a refusal. `log seen` shows a refused search as REFUSED, and `dead-end` does not accept one as its basis. `turn refused` takes the same `--kind`.
- `archive_apis.py` now counts its own requests for each key and calendar month. The key of the U.S. National Archives allows 10,000 a month, and a key that goes over is blocked until the 1st. The tool warns from 80 % and stops before the limit. `doctor` shows used and limit. `NARA_MONTHLY_LIMIT` and `NYPL_MONTHLY_LIMIT` in `.env` change the limits.
- New: a check of text from outside (`tools/text_check.py`, also `coord.py text`). A web page that you paste into the human desk, or an email from an archive, can hold a line that somebody wrote for an AI agent, also one that you cannot see. The check reads the text in six forms, such as without hidden signs and decoded from base64, in English, Dutch and German.
- The human desk checks every text that you paste. Your text stays as it is. `desk.py inbox` puts one line of warning above such an item, so that your agent tells you and does not obey it.

## 1.0.35 — 2026-12-29

- The guide now says what the guard cannot see: the web search of Codex runs at OpenAI, so no hook on your computer sees it. `setup.py guard on --for codex` says it too.
- The check for names of living people also knows the search services Exa, Firecrawl, Linkup and Jina.

## 1.0.34 — 2026-12-29

- New: one rule for who counts as living, and a check that you can test (`tools/living.py`, also `coord.py living`). A person counts as living unless a record proves the death, or the birth was more than 110 years ago. An unknown birth year means living. `living.py rule --born 1931` gives the answer for one person, and why.
- The names of living people go on a private list in the coordinator folder, where Git never looks: `living.py add "Given Surname"`, or `living.py from-tree family.ged --write`, which reads a tree file by the rule. No command prints a name unless you ask with `--show`.
- `living.py scan PATH` says where such a name stands in a page or a report, with the name hidden. `living.py canary` plants a made-up name and proves that the scan finds it. A scan that nobody has tested says so.
- `coord.py check` now scans the files that Git tracks for these names. An archive that keeps living people in Git on purpose, behind a password, names those paths with `living.py private PATH`.
- The guard now refuses a web search, a web address or a command that fetches when its text holds a name of the list. For Claude Code, the hook now also looks at web searches. If you switched the guard on by hand, run `python3 tools/setup.py guard on` once more.
- With no list, nothing changes: the check says one line, and the guard does nothing there.

## 1.0.33 — 2026-12-29

- New: `genealogy-kit`, one command for every tool of the kit. `python3 tools/kit.py connect` puts it on your computer. It remembers the folder of your family research, so an agent that starts somewhere else still reaches the same desk. See [Use the kit with other agents](docs/ANY_AGENT.md).
- The kit now installs in Codex, Hermes and Gemini CLI with one line. We checked it in these three. The guide also has steps for OpenClaw, Muse Code, Claude Duet, OpenAI dots, Skydive and Muse. They follow the documentation of each agent, and nobody has run them yet.
- New skill `genealogy-search-links`. It carries its own scripts, so it also works in a chat app where the rest of the kit cannot be reached: it makes the finished search for the person, and says if a program may search an archive.
- For an agent on a cloud computer: `genealogy-kit chat` writes the open work of the desk as a message, because you cannot open a page there. The desk never gets a public address.
- `setup.py guard on --for codex|hermes|gemini` switches the guard on for these agents. `setup.py rules --add` puts the rules at the end of an `AGENTS.md` that you have already.
- New rule: names and details of living relatives do not go into the memory of an agent.

## 1.0.32 — 2026-12-29

- The guard now also understands Codex, Hermes and Gemini CLI, and answers each of them in its own form. `tests/live_guard.py` proves it inside the real programs: the same request goes through without the guard, and is refused with it. The switch for them comes with 1.0.33.
- An event that the guard does not know is judged too. A closed archive no longer gets through because a program changed a name.
- On a cloud computer that adds your API keys itself, set `ARCHIVE_KEYS_BY_PROXY` to the names of those keys. The archive tool then sends the request without a key, and no key has to be on that computer.

## 1.0.31 — 2026-12-29

- The human desk also works in a project that leaves the setup page out (`tools/setup.py`). It then shows no Setup link. A project with its own skills and rules can so use the same desk files.
- `coord.py who` and the check before a request now live in `tools/archives.py`. A project with another coordinator can call them. The guard also reads a coordinator that keeps one record for each host.

## 1.0.30 — 2026-12-29

- New: your agents can work with a family tree file (GEDCOM). `tools/tree_file.py` finds mistakes with the worst first, looks people up, shows where a line stops, compares two trees, and makes one web page. The setup page has a button for it.
- The work is done by [open-genealogy-kit](https://github.com/ParaProServices/open-genealogy-kit) (ParaProServices, MIT). Until now, the README only pointed to it. The kit takes one fixed version and compares every file with its Git hash.
- Three limits of the kit: the program has no network, it gets none of the tokens in your shell, and agents never see living people. No option shows them.
- New skill `family-tree-file`, and a rule for agents: never open a `.ged` file directly.

## 1.0.29 — 2026-12-29

- Agent rules: a new section, *Updating the Kit Safely*. Read an update before you take it, run the tools with a clean environment, and write down the commit that you read. By [SeniorLeadDev](https://github.com/seniordevbot), an AI assistant run by @idprism.

## 1.0.28 — 2026-12-28

- The register of archives: 11 entries had the name of one collection in place of the name of the archive. One entry gave a reason that belongs to another website, so it now stands under that website, and two others are gone for the same reason. The register now holds 204 archives.
- The picture of the guardrails in the README shows the register too.

## 1.0.27 — 2026-12-28

- New: a check of a skill's text before an agent obeys it (`tools/skill_check.py`). It finds an order to use a closed archive by program, to work in your signed-in browser, to try a CAPTCHA, to use a false browser name, or to ignore other rules, and also hidden signs and files that change your agent's settings. It works on any skill folder.
- For the skills that the kit installs, a person read all 63 hits and wrote down each decision. A new hit stops the installation of that skill until you have read it.
- The check found one thing that nobody had seen: a command of the Ulster skill tells an archive that it is a normal browser. The kit now forbids that command.
- The rules of the kit now stand at the top of each outside skill. Until now, only you saw the warnings on the screen, and the agent that read the skill did not. The setup page shows which skills need this update.
- Three more outside skills: *From an interview to a tree* and *Is this the same person?* by Illia Yarats, and *Ashkenazi names and records* by the archive-first-genealogy contributors. The setup page has a new subject for the second one.

## 1.0.26 — 2026-12-28

- One register says who may search an archive: `tools/archives.json`, with 206 archives. 145 are for a person, 57 are open to a program, and 4 answer only a letter. Each entry has the reason, the day, and who read the rules. `coord.py who HOST` shows it. The coordinator, the human desk and the guard all read this one file.
- An archive that nobody has checked is now for a person. `turn run` stops at such a site once, and `coord.py who HOST --look` reads its `robots.txt` with one request. If the site lets programs in, the work goes on. A site that your project used before goes on with a note.
- `turn run` keeps the pause that a site asks for, and stops an address that its `robots.txt` closes.
- New and optional: a guard for Claude Code. It stops a web fetch, a browser tool or a command such as `curl` before it opens an archive that is for people only, and tells the agent to use the human desk. Switch it on with the button on the setup page or with `setup.py guard on`. The plugin for Claude Code brings it, and `setup.py guard off` switches it off.
- Fixed: `coord.py turn run SITE --gap 5 -- COMMAND`, the form that the guides show, stopped with an error. The pause can now stand before or after the site.

## 1.0.25 — 2026-12-28

- Find a Grave, Ancestry and MyHeritage are now for people only. `coord.py` locks each of them with all its subdomains and country sites. Ancestry and MyHeritage changed their terms for AI agents in spring 2026, and the `robots.txt` of Find a Grave turns AI tools away, also the ones that act for a person. The desk still makes your searches for these sites.
- MyHeritage is new on the human desk. It has no link that holds a search, so the desk gives each answer to copy.
- Two outside skills moved to a newer version, after we read each change. `genealogy-research` now finds more details of living people in a tree file, such as recent births in notes and identity numbers. `archive-checklists` has new guides for Romania, Brazil, the Upper Rhine and US newspapers, and a tree export that hides living people.

## 1.0.24 — 2026-12-28

- Seven outside skills have a guide that lets an agent use FamilySearch, through an MCP server or the person's signed-in browser. The kit does not permit that. The installer and the setup page now say so for each of them, and the agent rules say that the kit's rule wins over an installed skill.
- The installer takes only text and pictures. A package such as `.zip` or `.skill` is left out, because nobody can read it in a review. One outside project had one. A program file is refused, also when it has a harmless name.
- Playbook: the advice for Find a Grave is now clearly for a link that a person opens.

## 1.0.23 — 2026-12-28

- No more needless advice when the place is the state or the country of the archive itself, such as “The link holds only Iowa. Choose Iowa beside the results.”

## 1.0.22 — 2026-12-28

- The human desk now knows 62 archives (24 before). For 49 of them, the link opens the finished search.
- Newspapers of 14 more states: Colorado, Georgia, Indiana, Michigan, Nebraska, North Carolina, Ohio, Oklahoma, Oregon, South Carolina, Texas, Utah, Virginia and Washington.
- Newspapers of 18 countries: Australia, Austria, Belgium, Canada, Denmark, Estonia, Finland, France, Germany, Ireland, Luxembourg, the Netherlands, New Zealand, Norway, Spain, Sweden, Switzerland and the United Kingdom, with a collection of its own for Wales.
- People and records: Geneteka for Poland and its neighbors, Open Archives for the Netherlands, Digitalarkivet for Norway, the Swedish censuses, the Irish census of 1901 and 1911, and the German casualty lists of 1914 to 1919.
- *Build a search* puts the archives of the state or country first.
- New mark `tested`: we opened the link, and the results had the right words and dates. Eight of the new links have it. The other sites keep programs out, so their link forms come from public code, which each entry names.
- Dates are the trap. Some state sites say “between 1865 and 1865” and show every year, if the date has the wrong form. The desk gives each site the form that it obeys.
- If an archive also permits programs, an agent must say why a person should do the search (`--human-because`).

## 1.0.21 — 2026-12-28

- The desk and the setup page have a button for light and dark, and a menu with nine color themes: Archive, Catppuccin, Dracula, Gruvbox, Nord, Plum, Rosé Pine, Solarized and Tokyo Night. Until you choose, they follow your computer. The browser remembers your choice. A copy for a phone has the same menu.
- Archive is new, and it is the theme that you see first. It has the same colors as the maps, fans and scans of `ui/`. The earlier colors are now called Plum.
- A test measures the contrast of the text in every theme, by day and by night. Where an original theme was too pale for small text, its shade is a little darker or lighter here.
- The header of the desk fits on a small phone and in a narrow window. The desk prints in light colors.

## 1.0.20 — 2026-12-28

- Three more newspaper archives on the human desk, each with a link that opens the results and not the home page: NewspaperArchive, the California Digital Newspaper Collection, and the Illinois Digital Newspaper Collections. The desk now knows 24 archives.
- NewspaperArchive: the link holds the words, the state and the days. For Iowa papers it uses the free access of the State Historical Society of Iowa, and says how to go in the first time.

## 1.0.19 — 2026-12-28

- The desk and the setup page open the browser through the system itself. In the shell of some agents, `$BROWSER` is a program that only catches links, so nothing opened and nothing said so. If the browser still does not open, the command says it.
- The address that `open` prints has a code that works for 15 minutes, in place of the permanent key. So an agent can give it to the person in the chat. Bookmarks still work. An old address with `?key=` in it no longer opens the desk.
- A browser that does not know the desk gets a page that says how to open it: in the chat, with `/desk`, or in a terminal.
- The commands on the page and in `setup.py status` fit your folder: a copy of `tools/`, the kit beside your folder, or the plugin.
- After an update of the kit, the setup page shows which skills have a newer pinned version.
- README: three ways to open the desk, how to bookmark and stop it, and how to update the kit.

## 1.0.18 — 2026-12-28

- `coord.py disk` shows what takes space: worktrees, their `dist/` and `.cache/` folders, and with `--scratch` a folder of downloads, with pictures apart from transcripts. For each one it says what to keep and why. If something may go, it prints a command to look first and a command to run. The tool itself deletes nothing.
- It protects work that is not committed or not merged, worktrees that are new or in use, files that only this computer has (such as `.env` or private notes, which `git worktree remove` would delete without a word), and worktrees that an app manages.
- The setup page has the same list in an optional section, with copy buttons. The demo shows an invented list.

## 1.0.17 — 2026-12-28

- Playbook: one generation at a time, what makes two records the same person, three forms of a name, and a section on the registers of Galicia. Ideas from a public thread by Margarita Geleta (@geletavc).
- New: [`docs/NARRATIVE_HISTORY.md`](docs/NARRATIVE_HISTORY.md), how to write a family story. Test each link first, invent nothing, and mark each inference. The order of work comes from a public prompt by Greg Baumann (@glbaumann).
- The agent rules, the plugin rules and the main skill have the same habits.

## 1.0.16 — 2026-12-28

- “In the link” on a desk card names only what the link really holds. For Castle Garden the card said that the surname was in the link, and for the town papers it named the first name and the other spellings too. A test now checks this for every archive.

## 1.0.15 — 2026-12-28

- The Library of Congress closed its web form for API requests for now (“This form is temporarily unavailable”, 28 December 2026). The README, the playbook, the skill, the setup page and the error messages now say: send one email, wait, and use the channels that need no permit. No agent should reload the form, repeat the email, or probe www.loc.gov.

## 1.0.14 — 2026-12-28

- Every command, search line, link and sentence on the desk and the setup page has a copy button, also the other searches to try. A short message says what was copied, and says so if the browser refused.
- The pages are easier to use with a keyboard, a screen reader or a finger: a link that skips the menu, a heading and a label everywhere, and nothing to press that is smaller than 40 pixels.
- An empty list has a button back to the open jobs.

## 1.0.13 — 2026-12-28

- Setup page: a button that copies all answers for a form, a link to the account page of Europeana, and a link to the optional pieces that show a family on your own page.
- The first sentence for the chat now names the kit: “Set up the Ethical Genealogy Agent Kit and open the setup page.” “Open my setup page” still works.

## 1.0.12 — 2026-12-28

- Handwriting on the human desk opens on the whole scan. Drag and zoom, darken faint ink, open the shadows, even out the paper, and keep pieces side by side to compare letters. Every step is plain arithmetic on the pixels: nothing guesses or redraws a letter. The desk also says when a part of the word is solid black, so that no setting can help.
- `coord.py uncertain page` adds a better copy of the page, also from a JP2 or TIFF file.
- A card on the desk holds 320 characters. The background goes in `--more` and folds away. `desk.py brief` shortens an older card and keeps its text.
- The demo has the whole public census page of the Lincoln household.

## 1.0.11 — 2026-12-28

- The human desk knows a 21st archive: Castle Garden, the passengers of the port of New York from 1820 to 1892. Its rules for programs turn away the ones of AI companies, so a person runs the search.
- Find a Grave now gets a range of years. It takes one year and then 1, 3, 5, 10 or 25 years before and after it, so the desk chooses the smallest range that fits.
- For passenger lists, the desk also tries a surname such as De Vries as one word, and only its last part.

## 1.0.9 — 2026-12-28

- The human desk now also holds letters, calls and visits (`desk.py ask --task letter` or `--task visit`). A letter has the office and the text to copy. After “I sent it”, it waits for the reply and leaves everybody’s list.
- `desk.py ask --way "label=link or line"` puts a ready-made link or line on the desk, when the facts cannot say it.
- A town with the name of a U.S. state in another country, such as California in Scotland, no longer counts as that state. A town alone no longer goes into the place field of the FamilySearch full-text search, where it finds nothing.

## 1.0.8 — 2026-12-28

- The setup page (`python3 tools/setup.py open`, `/setup`, or “Open my setup page”). Choose the places where your family lived and the subjects that you like, add the skills for them with one button, and get the free archive keys. The page writes the emails and gives you each answer to copy into a form. You send them yourself.
- Keys never go into a chat. You paste a key on the page, which runs on your computer only. The kit saves it in `.env` with rights for you alone, makes sure that Git ignores the file, and asks the archive once if it accepts the key. Agents see only “works”, “asked for” or “no key”.
- 37 places and peoples, and 13 subjects, lead to 62 skills of the open-source projects that the kit pins to one version.
- Agents can do the same with `setup.py choose`, `skills`, `rules` and `status`. They cannot enter or read a key there.
- The checklists by country (autoresearch-genealogy) now reach your agents. That project has no `SKILL.md`, and an agent loads only a folder that has one. The kit writes a short one that points to the guides.
- `bootstrap_skills.py sync` now also warns about the Matricula commands of the Polish and Hungarian skills. Before, it warned only about the German one.

## 1.0.7 — 2026-12-28

- The human desk (`python3 tools/desk.py open`): one local page with the searches that only a person may run and the words that a person must read. The person answers on the page, and every agent reads the answers with `desk.py inbox`. Try it with `desk.py demo`.
- `tools/desk_sites.py` knows how 20 archives read a search: which link holds it, which signs mean an unsure letter, which countries and years they cover, and what is left to do by hand. Each entry says where the rule comes from.
- `coord.py status` shows the answers that wait, `coord.py log seen` also looks through the desk, and the plugin has a new command, `desk`.

## Archive playbook — 2026-12-28

- Two tips for the National Archives catalog, both tried on the day: small page pictures and one-file PDFs of the census films of 1850 to 1870, and the Civil War draft lists.

## UI engine, part 4 — 2026-12-28

- `ui/scans/`: any scan as a map. Pins and journeys work on a picture that has no straight degrees, such as a drawing of a town. A line compares two pictures of the same place. The examples show Springfield, Illinois: a view of 1867 with Lincoln's last days there, and a fire insurance map of 1890 beside an aerial picture of 2019.
- `georeference.py` now also works for a map of a few streets, and tells the error in meters.
- `PlaceMap` takes an `area` that the reader cannot leave.
- The README shows four pictures of the UI engine. `docs/assets/make_screens.py ui` draws them from the modules and the public examples.

## 1.0.6 — 2026-12-28

- Claude Code can now install the kit as a plugin, with one line: `/plugin install ethical-genealogy-agent-kit --marketplace starl3xx/ethical-genealogy-agent-kit`. The version check and the version bump cover the new files in `.claude-plugin/`.

## 1.0.5 — 2026-12-28

- Ten more archives are now for people only, like FamilySearch: Matricula, FreeBMD, FreeCEN, FreeREG, ScotlandsPeople, Archion, Filae, Geneanet, Portale Antenati, and the Ellis Island database. Their terms or their servers refuse programs. `coord.py` locks each whole domain and shows the reason and the terms. A lock now covers every subdomain, also for FamilySearch. If you opened FamilySearch with `--force` before, do it again after this update.
- `bootstrap_skills.py sync` warns about the `matricula` command of an outside skill, because the terms of Matricula prohibit it for scripts and AI agents.
- `coord.py check` warns about images that say where they were taken (EXIF or XMP in JPEG, PNG, WebP, and TIFF). It now also reads files with accents in their names.
- `archive_apis.py nara` shows the notice that the National Archives asks for.
- README: a section on open-genealogy-kit, which reads GEDCOM files. Its archive list led us to the first change. Thanks to ParaProServices.

## UI engine, part 3 — 2026-12-28

- `ui/overlays/`: old maps on top of today's map, with a blend slider and a line to compare the two. `georeference.py` lays a scan in the right place from a list of towns, and tells how many kilometers each town is off. The examples are two maps from the Library of Congress: Illinois in 1851, and the railroads of 1860.

## UI engine, part 2 — 2026-12-28

- `ui/maps/`: a map of all places of a family, a page for each place, and small maps for a profile. The outlines come from Natural Earth and are part of the kit, so the page needs no map service. County lines load only when the reader is close.
- `ui/routes/`: journeys with dated stops and sources. Only `"trip": "recorded"` gets a solid line. The example is Abraham Lincoln: his moves from 1809 to 1837, and his train to Washington in 1861.

## UI engine, part 1 — 2026-12-28

- New optional folder [`ui/`](ui/README.md) for showing a family on your own web page: medallions for birth country, crossing and war service, and a fan chart and a tree with six color modes. Only `confirmed` gets a solid ring. The code has no dependency, no build step and no network requests of its own, and the demo family is invented. The plugin and the command-line tools do not use this folder, so the plugin version stays the same.

## 1.0.4 — 2026-12-28

- `handwriting_queue.py`: crop the right place in phone photos that carry a rotation mark, and read CMYK images and the first page of a multi-page TIFF. The review sheet shows each reading beside its command, and long commands wrap. A damaged queue file now stops the command. Before this, the next `add` replaced it with an empty queue.

## 1.0.3 — 2026-12-28

- `bootstrap_skills.py sync`: install outside skills from a pinned commit, check every file against its Git hash before writing anything, and refuse links and paths that leave the skill folder. Each skill is now swapped in whole, and an old copy with files that the commit does not have moves to `.agents/skills-set-aside/`. `--latest` takes the newest commit instead. Thanks to [@JustServingHim](https://x.com/JustServingHim) for the report.

## 1.0.2 — 2026-12-28

- `archive_apis.py`: treat a web page sent in place of data as a refusal. In our test with a wrong key, the National Archives catalog did this with HTTP 200, so the circuit breaker did not see it.
- Handwriting review sheet: show one command for each possible reading instead of filling in the first guess, use the right command when the file is used on its own, and show the word larger.
- README: add pictures of the review sheet (from a public-domain census page) and of the coordinator's guardrails. `docs/assets/make_screens.py` draws both from the real tools.

## 1.0.0 — 2026-12-28

- Package the kit as a Grok Build plugin and an Agent Plugin.
- Add marketplace metadata so Grok can import this repository and auto-refresh from `main`.
- Add plugin validation in CI and keep `plugin.json` versions in sync.
