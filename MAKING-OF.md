# Making of making-of

The running story of this kit: what got decided, what got tested, and what turned out to
be wrong. Appended to after every working session. Newest entry at the bottom.

The point of this file is the wrong turns. README.md says where things landed; this is
the record of how, so a decision doesn't get re-litigated in six months because nobody
remembers why it went the way it did.

---

## Session 1 — 17 Aug 2026: the README

Reconstructed from git log on 8 Oct; no notes were kept at the time. Four commits in two
minutes (09:51–09:52): the initial commit, the CLAUDE.md block and seed header, and a
last line promising a Stop hook. The hook section ended in a placeholder
(`claude config  # not available here — edit .claude/settings.json directly`) and a line
of chat text offering to "wire that up". Both were pasted from a conversation and never
finished.

## Session 2 — 8 Oct 2026: from a convention to a standard process

Davin asked for the convention to be part of every session, without reminders, across
everything in `~/Documents/Projects-AI`.

**What the audit found.** 11 making-of files across about 28 projects. The rule itself
sat in only three `CLAUDE.md` files (Social, the Empty Folder website, Hawaiian Rummy).
Pipedia, the oldest and longest making-of (44 acts), had no mention of it in its own
`CLAUDE.md`. 14 projects had no making-of at all. There was no `CLAUDE.md` in the
workspace root, so a session started there or in most projects never saw the rule.

**WRONG THEORY: a Stop hook that echoes a reminder enforces the rule.** It doesn't. A
Stop hook's ordinary output is not shown to Claude; only `{"decision": "block",
"reason": ...}` reaches the model. The README had recommended the echo since August.
Replaced by `hooks/making-of-stop.py`, which reads the transcript and blocks once per
batch of unrecorded changes.

**Decided:**
- The block goes into the parent folder's `CLAUDE.md`, once. Claude Code reads every
  `CLAUDE.md` up the tree, so new projects inherit it. Per-project copies had already
  drifted.
- The hook goes in user settings, not project settings: project `.claude/settings.json`
  is not read from parent folders, so a project-level hook at the workspace root would
  miss every session started in a sub-folder.
- The hook blocks rather than nags each turn: once per set of changes, and
  `stop_hook_active` lets the answered turn finish. A trivial change gets a one-line
  "No making-of entry:" instead of an invented entry.
- Company and third-party repositories get their making-of in the wrapper folder.

**Tested.** Nine pipe tests against synthetic transcripts, all as expected: edit with no
entry blocks; same state again is silent; `stop_hook_active` is silent; edit then entry
is silent; entry then a new edit blocks; edits outside `--root` or under `.claude/` and
`/tmp` are silent; read-only Bash (`2>/dev/null`, `2>&1`) is silent; `git -C … commit`
blocks; a new edit after an earlier block blocks again; garbage stdin exits 0.

**Assumed, not verified:** the transcript layout (`type: assistant`, `message.content[]`
with `tool_use` blocks, a `cwd` per entry). The session that built this could not read a
real transcript from inside its sandbox. The first real session after installing the hook
is the test.

**Wrong turns in the session itself:**
- Three cross-references written into the new seed files pointed at passages that don't
  exist (the brand's vendoring "explained" in the root making-of; Social's making-of
  "covering" `DESIGN.md`; Sharks briefs with no location). Caught by grepping each one
  before finishing; rewritten to point at `INDEX.md` and `docs/IMPROVEMENT_PLAN.md`.
- The workspace rules first said every act "ends in a lesson line". Pipedia has 15
  lesson lines across 44 acts. Corrected to name which files use it.
- Cloning this repo into the workspace failed: the session's sandbox refuses writes to
  any `.git/config` and `.git/hooks/`. The work was committed in a scratch clone, and
  Davin pushes it and clones it into `apps/making-of/`.

## Session 3 — 8 Oct 2026: an installer, because "add this to settings.json" wasn't enough

Session 2 ended by telling Davin to paste a `Stop` entry "into the `hooks` section" of
`~/.claude/settings.json`. There was no `hooks` section: the file had never had a hook. An
instruction to merge JSON by hand, into a file the instructions never showed, is a step
for the person to get wrong.

Also caught: the clone into `apps/making-of/` came out on `main` without the new work,
because session 2 pushed a branch and the steps said to clone without saying to merge.
Fixed with a fast-forward of the local `main`; it still needs a push.

Added `hooks/install-hook.py`: loads the settings, adds the hook under `hooks.Stop`, keeps
every other key, backs the file up, and refuses to touch invalid JSON. Tested on scratch
files, all as expected: existing keys (`model`, `permissions`, a `PostToolUse` hook)
kept; second run reports "Already installed" and writes nothing; missing file created;
`{oops` left unchanged with exit 1; the installed command runs and exits 0.

## Session 4 — 15 Oct 2026: `lessons_digest.py`, because a manual pass mis-cited six acts

The workspace's first "learn from past sessions" pass (15 Oct, done by hand in another
session) read 26 making-ofs, grepped for `The lesson` / `WRONG THEORY` / `Correction to`,
and mapped grep line numbers to act numbers by eye. Six citations came out wrong (root
"Act 7" was Act 11; three Social acts were off). The fix is mechanical, so it's now a
script: `lessons_digest.py`. Standard library only, no network, no model.

**Where it lives.** It went here, in a public repo, only because nothing in it is about one
workspace: the root folder, output folder, signature file and rule files are all
arguments, and the markers it knows are the ones this README already documents. A grep
for workspace names in the script finds none. The digests it writes, which quote private
making-ofs, go to the caller's output folder, never here.

**How passages are found.** Section = nearest `##` heading above the line, parsed outside
code fences, never a line number. A marker counts only at the start of a line, list item
or sentence, or in bold: "the lesson lived" and "a wrong theory cheaper than a right one"
in running prose don't count. Text before the first `##` (a file's preamble describing the
convention) is skipped. Headings with no number (`Still open`, Pipedia's `Work: …`,
Nagi's `Change log`) are quoted with the last numbered heading before them, rather than
attributed to that heading, which is the error the hand pass made.

**Checked against the hand pass (verified, run on the real files).** 154 passages from the
26 files: 91 lessons, 38 wrong theories, 25 corrections, in 12 files (14 have none). Every
act number the 15 Oct report cites came out the same: root Acts 1, 9, 10, 11, 12; Social
4, 5, 9, 11, 12, 13, 15, 19, 21, 22, 24, 26, 27; Pipedia 2 and 45. Sample lines were also
mapped with an independent `awk` pass (website L4821 → Session 39, L5195 → Session 44,
L1746 → Session 16; Bus Tourist L791 and L1664 → Session 1; Pipedia L4768 → Act 44;
Nagi L857 → D-015, L1916 → Change log); all agreed. Two runs give byte-identical output
(`cmp`). A run dated 15 Nov against today's digest reports "Nothing new", by passage id.

**WRONG THEORY: a section with no dated heading can borrow the first date in its text.**
First run dated Pipedia Act 44 "19 Feb 2027": a date the text mentions as a future plan.
Now the fallback takes the latest date in the text that lies between the dates of the
sections around it and no later than today, and the digest marks it `~`. Social Act 21
shows why even that is a judgement: "Written 2026-08-30 … recovered 2026-09-30". The
script picks 30 Sep, the day it reached the file, which is what "new since the last
digest" needs. 31 passages remain `n.d.` (early Social and Pipedia acts with no date
anywhere usable); the manifest, not the date, decides what is new.

**Two smaller misses on the first run.** Lessons ending in a colon ("The lesson is in what
the obvious version of it broke:") stopped at the colon; the block after a colon is now
included. Nagi's change-log entries sit under one `## Change log` heading, so their date
comes from the bold date that starts each list item, not the heading.

**The evidence table found something on its first run.** With the 15 Oct report's counts
as `learnings/signatures-2026-10-15.txt` and `--rules` on the root `CLAUDE.md` and
`TOOLS.md`, the Rules column shows `no matches found` and `Operation not permitted` are now
in `CLAUDE.md`: proposal P1 had been adopted between the report and this run. Nobody had
to remember to check.

**A zsh trap, second sighting.** `echo ======` in this session failed with
`(eval):1: ===== not found`, the trap the 15 Oct report held back with one sighting.
Also: importing the script to test the parser wrote `__pycache__/` into this repo despite
`-I`; `-I` doesn't stop bytecode writes. Removed; use `-B` for that.

Not done: nothing committed or pushed (left for Davin). The digest
(`learnings/lessons-2026-10-15.md`) and signature file are outside this repo. Assumed, not
tested: the signature parser on a real paste from the app's search; it was tested on a
table, tab-separated, `count query` and `query ≥40` lines, and skips a line with no count.

## Session 5 — 15 Oct 2026: the sweep joins the kit (collect, review, adopt)

Davin asked for a review of this repo and for the lessons step to live here, "so we collect
and then review as part of the repo workflow". Until now the kit wrote making-ofs and, since
Session 4, collected them (`lessons_digest.py`); the review lived only in his workspace, as a
scheduled task prompt full of his own paths.

**Review findings.** Session 4's script, README §4 and entry were uncommitted and consistent.
The script has no private names or paths (grepped for the workspace's names and `/Users/`).
The README intro still said "Three pieces". There was no `.gitignore`, though Session 4 had
already had `__pycache__/` written into the repo once. `.claude/` holds only the harness's
empty `.cc-writes`, untracked.

**Added.** `skills/lessons-sweep/SKILL.md`: a generic version of that workspace's sweep. Every
path (projects root, learnings folder, rule files, the script) is an input, and the learnings
folder must not be a public repo, because digests quote private making-ofs. Three stages:
collect (optional signature re-count from a transcript search, then the digest), review (gate:
learned independently in 3+ projects or sessions *and* not already in a rule file, read in
full, at most 4 proposals, citations checked against the digest), adopt (only proposals the
user names, applied verbatim, checked by script, recorded in the report). It also checks
whether earlier rules cut their error counts, and proposes a hook if not. The README now
lists five pieces and has §5 with the install command (`cp -R skills/lessons-sweep
~/.claude/skills/lessons-sweep`). `.gitignore`: `__pycache__/`, `*.pyc`, `.claude/`.

**Kept clear of the skill-loader trap.** A sibling skill in the same workspace showed today
that the loader replaces `$0` in SKILL.md text with the first argument ("$0.06/hour" came out
as a URL). The new SKILL.md and README have no `$` followed by a digit and no `$ARGUMENTS`
(grepped).

**Tested (verified).** The skill's collect command, run exactly as written against the real
workspace with `--stdout`: exit 0, 156 passages (154 this morning; today's two new wrong
theories), evidence table intact. The run also confirmed why the gate says to read rule files
rather than trust the digest: `I told you` shows Rules "none", though a rule adopted today
covers it in other words. **Not tested:** a full sweep through the skill (review and adopt),
and installing it from this repo. The workspace's scheduled task still carries its own prompt.

**Wrong turn, a small one.** Checking `.claude/` with `git check-ignore -v $R/.claude/*`
failed with zsh's `no matches found`, the unquoted-glob failure the workspace's rules gained
a line about this morning, and the one the new skill warns about too.

Not done: nothing committed or pushed.

**Committed and pushed, same day.** On Davin's go-ahead: `c522422` on `main` (5 files, +921/−2),
pushed to `davinoishi/making-of`; `git ls-remote origin refs/heads/main` returns the same SHA.
This line is the only change after that commit.

## Session 6 — 29 Dec 2026: the hook learns whose change it is (T-104)

A review on 13 Nov had measured four gaps in the Stop hook: edits under `.claude/worktrees/`
ignored, one entry clearing every project, `mv`/`cp`/`rm` and generator scripts unseen, and
`git merge` and `git -C` missed or credited to the wrong folder. The review itself, with its
eight-case probe, was not on this machine, so the tests were written from the task's one-line
summary of the gaps, not from the probe.

**WRONG THEORY: "most edits go through the Edit and Write tools anyway".** That comment
justified the narrow shell pattern since session 2. Counted over the main sessions kept on ai-workers:
2,896 Bash calls, 84 Write, 7 Edit; 471 of the Bash calls were Python here-documents that
write files. 215 of the 685 changes the old hook saw were credited to the bare workspace
root, because it used the session's folder, not the file's.

**Decided: look at the disk, not at the command.** Every tool call and its result carry a
time in the transcript. The hook lists the files that changed between the two, in the
projects the command names or ran in. One mechanism covers `cp`, `sed`, redirects and
scripts; only `rm`, `mv` and git are still read from the text. Results are saved per command
at each stop, because a later write by another session erases the evidence.

**Decided:** entries clear one project; the nearest folder with a making-of owns a file;
commits and merges count only when the session shows nothing else for that repository, so
entry-then-commit no longer blocks. Kept on purpose after review: an entry and a change in the
same command count as recorded, in either order.

**Tested.** `tests/`, the first ones in this repo: 68, on real folders with commands really run. The
old hook failed 29 of the first 49 (some only because the message format changed). 21 bugs were
planted at the end; 19 were caught, the two misses were weak tests, now fixed and both caught.
Replay over 81 real sessions: 19 flagged against 20 for the old hook, slowest 0.78 s on a
40 MB transcript. Of the 28 project flags in that replay, 9 were the replay's own artefact (a
later session had written to the same making-of) and 19 were changes with no later entry.

**Wrong turns.**
- The first version passed all its tests at the first run and still had three ways to go silent
  for a whole session. A Codex review (read-only, one pass, 10 findings) found them: a regex
  that took over 11 s on a 100 KB line, `git -C` with no operand raising an error that hid
  every later change, and a search that ran out of time being saved as "nothing changed".
  All fixed, with tests. Swallowing every error is what made them invisible: set
  `MAKING_OF_DEBUG=1` to see them, as the tests now do.
- The tests checked the hook's message but not that it said `"decision": "block"`. An
  "approve" would have passed.
- The first replay flagged 32 sessions, and most of the excess was lost evidence, not lost
  entries. The same can happen live when two sessions write to one making-of within minutes;
  the hook now falls back to the command's text in that case.
- An `rm` was first judged by "is the file absent and did the command succeed". `rm a && false`
  and `rm -f missing` both came out wrong. It now asks whether the folder changed.

**The moved checkout, tested in part.** With the file gone, `python3` exits 2, which for a Stop
hook would normally block. By the hooks documentation (read today, not tried in a live
session) Claude Code treats "can't open" on Stop as a non-blocking error, so nothing loops: the
check just stops. The real defect was next to it: `install-hook.py` saw the dead path and said
"Already installed". It now repairs the path and keeps the `--root` folders.

Live on ai-workers since this session; the installed command run on this session's own
transcript named `apps/making-of` and nothing else. Not done: licence, plugin, README for a
stranger, secret guard. Nothing committed.

**Licence and push, same evening.** Davin chose MIT and approved the push and merge. `LICENSE`
added, with a line in the README. This closes "licence" and "nothing committed" above; the
plugin, the README for a stranger and the secret guard are still open.

## Session 7 — 29 Dec 2026: the kit becomes a plugin, and a README for strangers (T-104)

The 13 Nov brief no longer exists, so this and what follows go by the task's one-line list.

**Decided:**
- **This repo is the plugin and its own marketplace** (`"source": "./"`): two commands to install.
- **By default the plugin checks only projects that already have a `MAKING-OF.md`.** The
  hook's old default, everywhere, would have interrupted every repository a stranger owns. The
  `folders` option brings back "every project under here".
- **`/making-of:start`** puts the rule and the first file in place. Their text moved to
  `templates/`; the README shows both, and a test fails if the copies differ.
- **No version number.** With one, users stay on the old copy until somebody remembers to change
  it. Without one, every push to `main` is a release. `claude plugin validate` warns about it.
- The plugin leaves folders to a `settings.json` hook that already covers them.
- The README leads with the problem and the install, not with the pieces.

**Found by trying it.** The plugin docs don't say how a list option reaches a hook. A throwaway
plugin that printed its environment showed it: one variable, joined with commas
(`CLAUDE_PLUGIN_OPTION_FOLDERS=/a b/c,~/d`). So a folder with a comma in its path can't be used.

**Tested.** 89 tests. Real sessions with `--plugin-dir`: a project with a making-of was asked
once and wrote a proper entry; one without was left alone; one under the `folders` option was
asked; the start skill made both files. Installed from the marketplace on disk into a
throwaway profile. **Not tested:** installing from GitHub (it isn't pushed), the lessons sweep
run as a plugin skill, macOS for the new code, Windows.

**Wrong turns.** A Codex review (one pass, 8 findings, all real, all fixed):
- **WRONG THEORY: the plugin can decide by the session's folder whether the older hook has it
  covered.** A session that starts in a covered folder and edits a file elsewhere was then
  checked by neither. It's decided per file now.
- The two hooks shared one notes file per session, so whichever ran first could hide a change
  from the other. The per-command cache added in session 6 made it possible.
- `argparse` ends a program with exit code 2, which `except Exception` doesn't catch and which
  blocks a Stop. A mistyped option in `settings.json` could have blocked every turn. That
  was in the hook since October.
- `--remove`, new today, would have deleted `… making-of-stop.py && say done` whole. Longer
  commands are now left for the user to edit.
- The plugin's tests passed with the hook taken out of `hooks.json`. One now runs the command
  exactly as declared there.

Then 11 planted bugs: 10 caught. The miss was a test of file permissions that used the mode
temporary files have anyway.

Not done: the secret guard. The README says plainly that nothing checks for secrets yet.
Nothing committed or pushed.

**Pushed, same evening.** Davin approved the commit and the push to `main`.

## Session 8 — 30 Dec 2026: the secret check (T-104, last part)

**Pushed first:** the plugin, as `278b95c`. Installing it from GitHub, signed out and in an empty
profile, worked with the two commands in the README, and the installed files equal the repo. A
made-up repository name failed, as it should. That closes the untested item in session 7.

**Decided:**
- The Stop hook searches the making-of files a session wrote to (`hooks/secret_scan.py`), and
  blocks once per finding with the line and the kind, never the value.
- It also runs when the hook has already blocked once in the turn. Most entries are written in
  answer to that block, so skipping it there would have missed the usual case.
- After the write, not before: only then does it see what a script wrote. The cost is that a
  secret committed in the same turn is already in the history. The README says so.
- `--redact` takes the value out without anyone opening the file.
- Shapes of known keys, plus values written after words like "password". It doesn't try to
  understand sentences.

**Tested.** 108 tests. On all 5,826 markdown files in the workspace: 3 hits, all placeholders in two
app READMEs; none in any making-of. In a real session a script wrote a made-up GitHub token into
an entry: Claude was stopped once, ran the redact command, and the token was in neither the file nor
the transcript afterwards. **Not tested:** real keys of each service (every example is
made up from the published shape), macOS, Windows.

**Wrong turns.**
- **"No findings in 7 MB of making-ofs" proved nothing at first.** It was only worth something after
  planted keys of every kind were found. Two kinds of password (digits only, three words)
  were not, and the rule was loosened.
- **WRONG THEORY: telling Claude to take the secret out is enough.** A Codex review (one pass,
  8 findings, 7 fixed) pointed out that opening the file and editing the line copies the secret
  into the transcript. Hence `--redact`.
- The scanner counted line numbers from the top of the file for every candidate: 18.8 s on 1 MB of
  "password: required", past the hook's 10-second limit, which would have silenced the older
  reminder too.
- Two different SSH keys looked the same, because only the first line was compared and it holds the
  same header in each. The random test keys hid that.
- Markdown hid keys: `_ghp_…_` in italics, a quoted private key, a password in a table cell.
- Left alone: a secret in a folder's name would show in the message.
- Testing the fix for a making-of replaced by a pipe hung the test run until it was
  stopped after ten minutes, because that test had no time limit. It has one now.

Live on ai-workers. Not committed or pushed.

**Pushed, same day,** on Davin's go-ahead.

**Checked after the push (`d4b3c67`).** A throwaway profile that had `278b95c` installed from GitHub:
`claude plugin update` alone answered "already at the latest version (278b95cd107a)", which was
wrong. After `claude plugin marketplace update making-of` the same command moved it to
`d4b3c67cf26a`, equal to the repo. The README now gives both commands, pushed on Davin's go-ahead.

## Session 9 — 30 Dec 2026: three security problems a scan sent us looking for (T-413)

A SkillSpector scan of the public repo (v2.12.0, commit `4490094`) said 100, critical, do not
install. All 38 findings were false alarms: most were `rm` and `os.environ` in the tests. The
hooks folder scored 9, safe. Reading the code by hand for the scan's report found three real
problems that the scanner missed, and that three Codex reviews had missed too. Each was
reproduced before it was fixed:

1. **Notes in a shared, fixed folder** (`<temp>/making-of-hook`). On a machine with several users
   the first one owns it, and everyone else's hook stopped with no message.
2. **A link planted in that folder** made the hook write its notes over the file it pointed to.
3. **File names went into the message as they were.** A name with line breaks could put its own
   lines in front of Claude.

**Decided:** the notes live in the plugin's data folder, or in `making-of-hook` in the Claude config
folder for the settings hook; only the user can read them; they're written to a new file and moved
into place. If they can't be saved, the user sees "The making-of check is off" with the reason, on
turns where there was something to ask. Names in messages stay on one line, with control and
invisible characters replaced, and are cut at 400 characters.

**Tested.** 122 tests; 8 of the first 9 new ones failed on the old code. 18 planted bugs, all
caught. In real sessions the plugin wrote its notes to its own folder (0700, file 0600), and the
"check is off" message reached the user when that folder couldn't be made. **Not tested:** a machine
with two real users (simulated with a folder that couldn't be written), macOS.

**Wrong turns.**
- **The first fix was more dangerous than the problem.** Notes no longer sit in a temp folder that
  gets emptied, so the hook now clears them after 30 days. The first version deleted every old
  file in the folder, and followed a link to do it. A Codex review (one pass, 6 findings, all
  fixed) caught it. It now deletes only files named like its own notes.
- That cleanup could also fail after the notes were saved, and the hook then kept quiet about a
  secret it had already marked as reported.
- The first test for the planted link used a file name that the old code never wrote to, so it
  passed on the broken version. It now plants the names both versions use.

Sessions open during the change may be asked once more: their old notes weren't carried over,
because they came from the folder that couldn't be trusted. Live on ai-workers. Not pushed.

**Pushed, same day,** on Davin's go-ahead.
