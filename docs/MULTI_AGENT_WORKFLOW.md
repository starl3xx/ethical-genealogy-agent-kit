# Multi-Agent Genealogy Workflow

Running several AI agents concurrently (across **Claude, Codex, Gemini, and Grok Build**) accelerates archival research dramatically — **if** they never overwrite each other's files, never mint duplicate source IDs, never hammer the same archive website simultaneously, and never grade their own questionable handwriting transcriptions.

This kit solves all four problems with zero external dependencies using [`tools/coord.py`](../tools/coord.py).

---

The commands here say `python3 tools/...`. If your repository has no `tools/` folder, use the kit beside it (`python3 ../ethical-genealogy-agent-kit/tools/...`) or the plugin, and run them from inside your repository.

---

## Architecture: Worktree Isolation + Shared Runtime Blackboard

```text
your-genealogy-repo/                  <-- primary checkout stays clean on `main`
├── .git/
│   └── genealogy-coord/              <-- ONE live directory shared by ALL worktrees!
│       ├── claims.json               <-- who is researching which ancestral line
│       ├── reservations.json         <-- collision-free source/scan ID ranges
│       ├── blind.json                <-- blind second readings by another AI provider
│       ├── dead-ends.json            <-- verified dead ends (positive control required)
│       ├── tactics.json              <-- newly discovered archive tips
│       ├── desk.json                 <-- the human desk: searches for a person, with the answers
│       ├── uncertain-handwriting.json <-- words that a person must read
│       ├── reading-test/             <-- the private test of reading quality (set.json, runs.jsonl)
│       ├── claim-list.jsonl          <-- each claim with the words of its source
│       ├── runs.json                 <-- runs without a person: limits, reasons, hand-overs
│       ├── run-switch                <-- go, wait or stop: only the person sets it
│       └── research-log/
│           ├── searches.jsonl        <-- every search run (deduped via `log seen`)
│           ├── pages.jsonl           <-- every scan/page actually read (`log read`)
│           └── turns/<host>.json     <-- per-host rate limiter & circuit breaker locks
└── .env                              <-- local secrets (chmod 600, git-ignored, shared)

../repo-worktree-line-a/              <-- Agent 1 (Claude) on branch `research/line-a`
../repo-worktree-line-b/              <-- Agent 2 (Codex)  on branch `research/line-b`
../repo-worktree-line-c/              <-- Agent 3 (Gemini) on branch `research/line-c`
```

Because `<git-common-dir>/genealogy-coord/` lives inside Git's shared common directory rather than in tracked repository files, every worktree reads and updates live locks in real time with **zero Git merge conflicts**.

---

## Step-by-Step Multi-Agent Protocol

### 1. Branch cleanly from `origin/main`
Never edit `main` directly during research:
```bash
git worktree add -b research/dubuque-1880 ../repo-dubuque-1880 origin/main
cd ../repo-dubuque-1880
```

### 2. Inspect the live board & prior searches
```bash
python3 tools/coord.py status
python3 tools/coord.py log seen "Dubuque" 1880
```

### 3. Claim your line & reserve source/scan IDs atomically
```bash
python3 tools/coord.py claim "1880 Dubuque County census & city directories" --people 14,15 --who claude-worker
python3 tools/coord.py reserve IA 5 --note "1880 Dubuque census sheets"
```
- Overlapping person IDs print an immediate warning so two agents do not duplicate work.
- `reserve` scans both existing files and active reservations across all worktrees so two agents never mint `IA14` at the same time.

### 4. Take turns on archive websites (shared circuit breaker)
```bash
python3 tools/coord.py turn run archive.org --gap 5 -- curl -sSL "https://archive.org/..."
```
- Different agents can query *different* hosts in parallel (`archive.org` + `api.openarch.nl` + `lx2.loc.gov`).
- Two agents targeting the *same* host serialize cleanly with a file lock and minimum delay (`--gap`).
- If any host serves a CAPTCHA, Cloudflare challenge, or `HTTP 429`, trip the shared breaker immediately:
  ```bash
  python3 tools/coord.py turn refused example.org --kind captcha --why "Cloudflare challenge on search endpoint"
  ```
  After 2 refusals, the host automatically locks across all worktrees so no sibling agent wastes retries.

**Who may search here?** [`tools/archives.json`](../tools/archives.json) says it for more than 200 archives: `program`, `person` or `letter` (it answers only a written request). Each entry has the reason, the day on which somebody read the rules, and who that was.
```bash
python3 tools/coord.py who digitalarkivet.no               # what the register says, and what to do instead
python3 tools/coord.py who www.example.org --look          # read its robots.txt once, and keep the answer
python3 tools/coord.py who www.example.org --says person --why "The terms prohibit robots" --terms https://www.example.org/terms
```
- An archive that nobody has checked is for a person. `turn run` stops there and names the command for one look. One look is one request.
- A site is for a person if its `robots.txt` turns away the program of any AI company, or closes the site to all programs. `turn run` also stops an address that `robots.txt` closes, and it keeps the pause that the site asks for.
- `robots.txt` is only half of the rules. Read the terms too, and write down what they say.
- If two entries disagree, the stricter one wins. Your own entry can close an archive, and it can never open one that the kit has closed. Only a person with permission from the archive runs `turn clear HOST --force`.
- 114 entries come from [flip-genealogy](https://github.com/lavallee/flip-genealogy) (MIT), which read them on 26 December 2026. They keep its words, so “our script” is theirs. Rules change: if an entry is wrong, open an issue.

**The guard (optional: Claude Code, Codex, Hermes and Gemini CLI).** `turn run` stops only the commands that go through it. The guard also looks at the agent's own web fetch, its browser tools, and commands such as `curl`. It stops a request to an archive that is for people only, or to one that refused you not long ago, and it tells the agent how to put the search on the desk.
```bash
python3 tools/setup.py guard on       # Claude Code (or the button on the setup page); `guard off` removes it
python3 tools/setup.py guard on --for codex     # or hermes, or gemini
```
- The plugin for Claude Code brings the guard itself. It works only in a folder where the kit is in use, and `guard off` switches it off there.
- It reads two small files, sends nothing anywhere, and writes nothing.
- It is a reminder and not a wall. It cannot see what a script does that an agent wrote before.

### 5. Give a person what only a person may do
FamilySearch and many other archives do not permit programs, and other sites need a login. Those searches go on the **human desk**, one page that the person opens with `python3 tools/desk.py open`:
```bash
# The desk makes the link or the search line that this archive understands, and says what it cannot hold
python3 tools/desk.py ask --site proquest --given John --surname Smith --also "Smyth" \
  --event death --from 1885-03-02 --to 1885-03-09 --title "Death notice of John Smith" \
  --why "It should name his parents." --branch "Smith" --who claude-worker

python3 tools/desk.py inbox --who claude-worker     # what the person found, decided, or dropped as a lead
python3 tools/desk.py take S001 --who claude-worker
python3 tools/desk.py close S001 "Added as source IA15. His mother was a Miller." --who claude-worker

# Post a structured decision card onto the person's Decisions tab
python3 tools/desk.py decide --title "Which deed book first?" \
  --option "Road order books|Fastest way to map neighbors" \
  --option "Land deeds|Names adjoining owners directly" \
  --branch "Smith" --who claude-worker

# Live coordination: batch handoff, watcher daemon, or zero-dependency local MCP server
python3 tools/desk.py handoff
python3 tools/desk.py watch --who claude-worker --notify
python3 tools/desk_mcp.py --print-config
```
- `desk.py sites` lists the archives, and how each one reads `?`, `*`, spellings, dates and places. `desk.py build` takes the same facts and shows the search without putting it on the list.
- Some archives also permit programs. For those, `ask` wants the reason why a person should do it: `--human-because "the scan is too faint for me"`.
- The same search cannot go on the list twice. `coord.py log seen` also looks through the desk.
- “Not there” needs a control from the person too: one name that the same search does find.
- Hard-to-read words from `coord.py uncertain add` are on the same page. The person sees the word, the whole line and every reading with equal weight. The verdict goes back into the queue.
- The card stays short: `--why` takes 320 characters, and `--more` holds the background behind a fold. `desk.py brief S001 "..."` shortens an older card and keeps its text.
- A letter, a form or a call is a job for a person too: `desk.py ask --site other --task letter --way "The office=https://..." --way "The request=Hello, ..." --title "..." --human-because "..."`. The person copies the text, sends it and presses *I sent it*. The job then waits for the reply, and nobody has to do anything until it comes. `desk.py list --status sent` shows these letters, the one that waits longest first. `--task visit` is for a visit to an archive.
- **The desk never deletes the only copy of a file.** The person can add a scan or a PDF to every job. Save what proves something in the project, commit it, and then `close` the job: the desk lets its own copy go when a commit has the same bytes. Every other file stays, and the card says *only here*. The person can delete it there. `close --keep-files` keeps a file also when the project has a copy.
- `--way "label=https://..."` or `--way "label=line to copy"` puts a link or line on the desk as you wrote it, when the facts cannot say it. The best one comes first.
- `coord.py status` shows how many answers wait. `desk.py wait S001` returns as soon as the person answers.
- Everything stays in `<git-common-dir>/genealogy-coord/`. The page listens only on this computer (127.0.0.1), needs a key, and asks no other site for anything.

### 6. Log every search, read page, and verified dead end
```bash
# Positive result
python3 tools/coord.py log search "1880 US Census" "Dubuque, IA" "Smith" --result found --note "ED 171 sheet 12A"

# Negative result (REQUIRES --control proving the archive/query works!)
python3 tools/coord.py log search "1880 US Census" "Dubuque, IA" "Smyth" \
  --result none --control "John Smith found on ED 171 sheet 12A" \
  --missing "ED 173, two pages are not readable"   # what the search could not cover, or: none

# You stopped before the end. This is no "not found", and the next agent sees where to go on
python3 tools/coord.py log search "1880 US Census" "Dubuque, IA" "Smythe" \
  --result unfinished --missing "ED 175 to 180"

# Log every page actually read ("opened is not read")
python3 tools/coord.py log read "1880 US Census Dubuque ED 171" "12A" "Line 14: John Smith, 42, carpenter, b. NY"

# What was read so far, by register, and the searches by archive and place
python3 tools/coord.py log grid

# Record a ruled-out namesake permanently so future agents do not re-investigate
python3 tools/coord.py dead-end "Smith" "John Smith (b. 1835 Ohio, Dubuque Ward 1)" \
  --archive "1880 US Census Dubuque" \
  --control "Target John Smith (b. 1838 NY) on ED 171 sheet 12A" \
  --summary "Distinct household with different birthplace and spouse."
```

### 7. A Blind Second Reading of Difficult Handwriting (Cross-Provider)
When a load-bearing link rests on one faint, cursive, or early-modern scan:
```bash
# 1. Queue the scan for independent review
python3 tools/coord.py blind-request IA14 media/Scans/IA14.jpg \
  --question "Transcribe the father's surname and birthplace on line 14." --who claude-worker

# 2. Coordinator strips filenames, PNG text chunks, and JPEG EXIF/comments into a neutral folder
python3 tools/coord.py blind-prep B001 /tmp/blind-review-B001 --key /tmp/blind-key-B001.json

# 3. Ask a model from a DIFFERENT AI provider to transcribe /tmp/blind-review-B001/01.jpg with ZERO hints!

# 4. Record what the second reader said
python3 tools/coord.py blind-resolve B001 --reviewer gemini-reviewer --verdict agreed \
  --notes "The second reading gives the same surname and birthplace."
```
Two readers that agree lower the risk. They do not settle the word, so the link is "probable" at most. Three outside projects measured that two readers that look independent can share the same error. A word is settled only by a person (`coord.py uncertain add`, then the human desk) or by a second record that says the same. If the readers disagree, the word goes to a person.

**Test a reader on your own settled words.** Each word that a person settled on the desk is a test word: your clerk, your scan, and an answer that a person gave. [`tools/reading.py`](../tools/reading.py) makes a private test from these words and scores any reader, a model of another provider or your own.
```bash
python3 tools/reading.py set                                  # the private test set, from the settled words
python3 tools/reading.py sheet --out /tmp/reading-sheet       # pictures under neutral names, and a form
python3 tools/reading.py score /tmp/reading-sheet/answers.json --reader gemini-reviewer
python3 tools/reading.py qualify /tmp/reading-sheet/answers.json --reader gemini-reviewer
```
The kit has a made-up set of 20 words, so you can try the three commands before you have words of your own:
```text
$ python3 tools/reading.py sheet --set tests/fixtures/reading_set.json --out /tmp/reading-sheet
Wrote a sheet with 20 word(s), 0 with a picture: /tmp/reading-sheet
20 word(s) have no picture here. The reader can only answer "cannot read" for them.
Give the reader this folder and nothing else. It holds no true reading, no source and no file name of yours.
Then: python3 tools/reading.py score /tmp/reading-sheet/answers.json --reader NAME

$ python3 tools/reading.py score tests/fixtures/reading_answers.json --set tests/fixtures/reading_set.json
Reader made-up-reader: 20 word(s), 2026-12-29
Score: 8 of 20
   12  right and certain  (+1 each)
    2  right but unsure  (+0.5 each)
    1  cannot read  (+0 each)
    1  no answer  (+0 each)
    1  unsure, with the true reading among the others  (+0 each)
    1  wrong and unsure  (-1 each)
    2  wrong and certain  (-2 each)
Right: 14 of 20 (70%)
Wrong and certain:
  W006  read 'Muller', and the person read 'Miller' (a known look-alike)
  W011  read 'Muller', and the person read 'Müller'
Compared without capital letters and extra spaces. Accents count (--ignore-accents).
Not kept: this is not your own test set.

$ python3 tools/reading.py qualify tests/fixtures/reading_answers.json --set tests/fixtures/reading_set.json
... (the same count, and then)
NOT QUALIFIED as the blind second reader: 2 word(s) wrong and certain, and one is too many.
Use another reader, or settle more words on the desk and test again.
Not kept: this is not your own test set.
```
- "I cannot read this" costs nothing. A reader that is wrong and certain puts a wrong ancestor into the tree, so that costs the most.
- A reader may be the blind second reader only after a run with no word wrong and certain, with at least 60 % right (`--share` moves this), and on at least 20 words. The words in the set are the hard ones, so 60 % is not low.
- A pass is no proof for the next word. Under about 20 words a score means little.
- The set and the runs stay in `<git-common-dir>/genealogy-coord/reading-test/`. A run keeps the names of the words and never a true reading. The set is private and not locked: test a reader that sees only the sheet folder.
- A sheet holds pieces of your scans. Keep it out of Git. If a scan shows living people, a person decides before a model of another company reads it. The tool sends nothing anywhere.

**Five reading rules.**
1. **A date must lie between its neighbours.** Write one line `entry number, date` for each entry (`1829-03-?` when the day is unsure), then run `python3 tools/reading.py order FILE`. It also sees a gap or a repeat in the running number. A flag is a question, not an error: some entries were written late.
   ```text
   2 question(s) in 5 entries:
     line 3    entry 14 (1829-11-30) is not between the entry before (1829-09-12) and the entry after (1829-10-03)
     line 5    after entry 15 comes 17: 16 is missing, or a number was misread
   ```
2. **A correction step may not change a name, a date or a number by itself.** `python3 tools/reading.py changes raw.txt corrected.txt` lists each change to a word with a digit, to a word with a capital letter inside a sentence, and to a marked word (`[?x]`, `[a|b]`, `[illegible]`). A person decides those. It counts the other changes.
3. **Two readers that agree give "probable" at most.** See above: a person or a second record settles the word.
4. **A decision is bound to the image.** `uncertain add` keeps the SHA-256 of the scan, and the decision keeps the hash of that moment. `uncertain list` and the review sheet say when the file changed, and `uncertain resolve` then asks for `--image-changed-ok`.
5. **A word on a IIIF scan can be cited.** Queue the word with `--iiif <base address of the IIIF image>` and a box in shares of the page. `python3 tools/coord.py uncertain cite U001` then prints the address of the word region (`.../pct:31,42,8,3/max/0/default.jpg`) and a W3C Web Annotation with the reading, the verdict and who gave it. It prints text. It opens nothing and sends nothing.

### 8. Pre-merge verification & sequential Coordinator integration
Before pushing a research branch:
```bash
python3 tools/coord.py check --strict-branch
python3 tools/coord.py release C001 --status done --note "Verified and pushed"
```
One dedicated **Coordinator** merges finished branches into `main` sequentially (resolving any shared data-file touches cleanly), refreshes `RESEARCH_BOARD.md` via `python3 tools/coord.py snapshot`, and lets workers remove their temporary worktrees.

### 9. Keep the disk clean
Worktrees with their build folders, and the raw downloads of a county search, take gigabytes. This command shows them, with what to keep and why:

```bash
python3 tools/coord.py disk                                  # free space, worktrees, dist/ and .cache/
python3 tools/coord.py disk --scratch /tmp/census-downloads  # also a folder of downloads
```

It only looks. If something may go, it prints a command to look first and a command to run, and a person decides.

- **After you save the final scan** in the archive, the raw downloads may go: census PDFs, JP2 files, page strips. Keep every transcript (`.txt`, `.md`, `.json`): it is small, and it saves the next agent a day.
- **Do not copy gigabytes of `.cache/`** into a new worktree. On a Mac, `cp -Rc` makes a copy that shares its space until it changes. On Linux with Btrfs or XFS, use `cp -r --reflink=auto`.
- **Delete nothing without a yes from a person**, unless you made it yourself in this task. First see when it last changed, and if a program uses it (`lsof +D <folder>`).
- **`git worktree remove` also deletes files that Git ignores**, such as `.env` or private notes. The command above looks for them. An app that made a worktree also removes it: do that in the app.
- **A squash merge hides that a branch is merged.** Git still calls it unmerged. Look at the pull request before you decide.

---

## Multi-Agent Operational Tips

- **Search one contiguous archival band per session** *(grod220)*: Sweeping one complete township, decade, or register volume and logging both hits and exhausted negative ranges beats scattered one-off lookups.
- **Prefer direct archive APIs over general search engines** *(steveruizok)*: Running 4–6 parallel agents through general search engines trips shared-IP rate limits quickly; hit structured archival APIs first.
- **Salvage-resume on worker timeouts** *(steveruizok)*: If a subagent runs out of turns before summarizing, immediately resume it with *"0 more web searches — synthesize everything already verified in <= 4 tool calls"* so zero verified evidence is lost.
- **Spread work across providers** *(grod220)*: Balance parallel waves across Claude, Codex, and Gemini to keep provider quota headroom and preserve cross-provider blind review capability.

---

## A run without a person

Sometimes agents work for hours and nobody is there. Then three things must hold: a limit, a reason for every stop, and a switch that only the person sets. [`tools/run.py`](../tools/run.py) keeps all three in the shared coordinator folder, so every agent in every worktree sees the same run.

```bash
python3 tools/run.py start --minutes 120 --requests 60 --label "Baptism register 1865 to 1875, Solheim line"
python3 tools/run.py tick --requests 2      # before each step: 0 is go on, 2 is wait or stop
python3 tools/run.py stop --why "The limit of 60 requests is reached."
python3 tools/run.py report --found "..." --checked "..." --not-checked "..." --limits "..." --decide "..."
python3 tools/run.py status
```

When the run reaches a limit, `tick` ends with 2 and says what to do. This is its answer after the 60th request:

```text
STOP: the limit of 60 requests is reached (0 of 120 minutes, 60 of 60 requests). Start no new step. End the run and hand over: python3 tools/run.py stop --why "...", then python3 tools/run.py report --found "..." --checked "..." --not-checked "..." --limits "..." --decide "..."
```

The rules:

- **No run without both limits.** Minutes on the clock, and requests to archives. The longest run is 12 hours. Ask the person for the numbers before they leave. If nobody gave them, choose small ones.
- **Count every request.** `tick --requests N` takes the requests since the last tick. A request that failed or found nothing counts too. The tool cannot see a request that nobody counts.
- **Ask before each step.** `tick` answers `GO`, `WAIT` or `STOP`. On `WAIT`, start no new step, and ask again in a few minutes. On `STOP`, start no new step, and end the run.
- **Every stop has a reason.** `stop` without `--why` is refused. "The time limit is reached" is a reason. So is "the archive refused us", and so is "the last page is read".
- **Every run ends with a hand-over.** `report` is a form with five parts: **Found**, **Checked**, **Not checked**, **Limits reached**, **For the person to decide**. The tool refuses it when a part is missing. "Not checked" may not say "nothing": an agent that checked everything writes what "everything" was. "Limits reached" may not say "none" when the run reached one. The next run starts only after the hand-over.
- **The switch belongs to the person.** `python3 tools/run.py switch wait` or `switch stop`, in a terminal, and `switch go` to open it again. While it says `wait` or `stop`, no run starts. A switch file that nobody can read means `stop`.
- **A scheduled job proposes, and a person decides.** The kit has no timer, and it starts nothing by itself. If you start agents with a timer of your own, the job may search, read, and write down what it found: on its branch, in the claim list, on the human desk. It does not merge, publish, send, pay, delete or unlock an archive. A job cannot ask, so it writes its question under "For the person to decide". Begin with one job, and add the next one when you trust the first.

A hand-over, as the tool prints it and as `status` shows it later:

```text
Hand-over of RUN001 (Baptism register 1865 to 1875, Solheim line)
From 2026-12-28 22:47 to 2026-12-28 22:47: 0 of 120 minutes, 60 of 60 requests.
It stopped because: The limit of 60 requests is reached.

Found
  - The baptism of Lars Solheim, 1870, entry 14. Saved as DOC1 with its transcript.

Checked
  - The years 1868 to 1872, each entry read. Claim K001: quote found.

Not checked
  - The years 1865 to 1867 and 1873 to 1875.
  - Entry 9 of 1871, where the ink is too faint for me.

Limits reached
  - The 60 requests, in the year 1872.

For the person to decide
  - One word of entry 9 is on the human desk (U003).
  - May the next run have 120 requests?
```

The switch is a reminder and not a wall. The command wants a terminal with a person at it, and the command of an agent has none. An agent that wants to can still write the small file itself, so the rules in your `AGENTS.md` stay the rules. The limits are the same: they count what the agents report. Give an agent that works alone no tool to send mail, to pay or to publish.
