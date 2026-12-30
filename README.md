# making-of

Your README says where a project ended up. Your git log says what changed. Neither says why
you dropped the first idea, which number turned out to be wrong, or what you already tried
that didn't work. Six months later you, or Claude, try it again.

A `MAKING-OF.md` is that missing record: what was decided, what was tested, and what turned out
to be wrong. This kit makes Claude Code keep one, in every session, without being reminded.

An entry looks like this (from [this repo's own](MAKING-OF.md)):

> **WRONG THEORY: a Stop hook that echoes a reminder enforces the rule.** It doesn't. A Stop
> hook's ordinary output is not shown to Claude; only `{"decision": "block", "reason": ...}`
> reaches the model. The README had recommended the echo since August.

## Install

You need Claude Code and `python3`, on macOS or Linux. It hasn't been tried on Windows. In
Claude Code:

```
/plugin marketplace add davinoishi/making-of
/plugin install making-of@making-of
```

Then, in a project:

```
/making-of:start
```

That adds the rule to the project's `CLAUDE.md` and creates its first `MAKING-OF.md`. Work as
usual from there.

To get a newer version later, run both of these in a shell, in this order. The second alone can
say you're up to date when you aren't:

```bash
claude plugin marketplace update making-of
claude plugin update making-of@making-of
```

**What you'll notice.** When a turn changed files and wrote no entry, Claude is stopped once
and asked for it. It writes the entry, or says in one line why none is needed ("No making-of
entry: fixed a typo"). It's asked again only if more files change.

**Which projects it checks.** Only those that already have a `MAKING-OF.md`; your other
repositories are left alone. To require one in every project under a folder, name the folder in
the plugin's option: `/plugin configure making-of@making-of`.

**What it runs.** One Python script at the end of each turn. It reads the session's transcript
and the change times of files in your projects, and asks git which files are modified. It
uses the standard library only, makes no network calls, and keeps a small note per
session in a private folder of its own, for 30 days. If the script fails, your session
carries on.

**Private by default? No.** A making-of is a file in your repository. If the repository is
public, so is the file. The rule tells Claude to keep secrets out, and the hook
[checks for them](#the-secret-check), but it can't catch them all. Read an entry before you
push it.

## What's in the kit

| Piece | What it does |
|---|---|
| [The rule](templates/rule.md) | A `CLAUDE.md` section: when to write an entry, and what a good one holds |
| [The first file](templates/seed.md) | A header to start from. An empty convention gets ignored; a file with a shape gets added to |
| [The Stop hook](hooks/making-of-stop.py) | Asks for the entry when a session forgot it |
| [The secret check](hooks/secret_scan.py) | Stops the turn when an entry seems to hold a password or key |
| `/making-of:start` | Puts the first two in place |
| `/making-of:lessons-sweep` | Reads all your making-ofs together, finds lessons learned three times or more, and proposes rules |

The rule alone isn't enough: a long session can end without the entry. The hook alone isn't
either: it can ask for an entry but not say what makes one good.

## The rule

If you keep many projects under one folder, put this once in that folder's `CLAUDE.md`. Claude
Code reads every `CLAUDE.md` from the working folder up, so new projects get it too.

```markdown
## MAKING-OF.md

Every project keeps a `MAKING-OF.md` next to its README. It is the running story of the
project: what got decided, what got tested, and what turned out to be wrong.

- **Every working session that changes files or makes a decision adds an entry**, before
  wrapping up, without being asked. A read-only question needs none. A trivial fix (typo,
  formatting, a path) needs none; say so in one line instead.
- **Append, never rewrite.** New dated section at the bottom. Never edit or tidy earlier
  entries. If a past conclusion was wrong, add a "Correction to session N" subsection and
  leave the original in place. Records keep the paths and names that were true when they
  were written, even after a move.
- **The point of the file is the wrong turns.** Bad cost estimates, misread API
  responses, theories that got disproved, instructions that didn't work. An entry that
  only records the clean final answer is a failed entry. Keep superseded theories under a
  `WRONG THEORY:` heading rather than deleting them. Do not invent wrong turns either: a
  session that went straight gets a short entry.
- **Receipts.** The actual numbers, commands, error text, and file paths.
- **Say what was verified vs. assumed.** Mark anything not actually run as assumed.
- **No project file yet?** Create it from the seed header before the first entry.
- **Never put secrets in it.** Making-ofs are source material for public write-ups.
```

## The first file

```markdown
# Making of <project>

The running story of this project: what got decided, what got tested, and what turned out
to be wrong. Appended to after every working session. Newest entry at the bottom.

The point of this file is the wrong turns. README.md says where things landed; this is
the record of how, so a decision doesn't get re-litigated in six months because nobody
remembers why it went the way it did.

---

## Session 1 — <date>: <what happened>
```

Two shapes work. Pick one per project and keep it.

- **Sessions** (`## Session N — <date>: <title>`), one entry per working session. The default.
- **Acts** (`## Act N — <title> (<date>)`, each ending in a `> **The lesson:**` line), for
  projects that will become an article or a video. An act is a story with a turn in it. The
  bar: *would someone competent have believed the wrong thing here?*

## How the hook decides

**Whose change it is.** A file belongs to the nearest folder above it that has a
`MAKING-OF.md`, and an entry clears that project only. Files in a git worktree under
`.claude/worktrees/` belong to the checkout the worktree came from, and an entry in either
copy counts.

**What counts as a change:**

- Files written with Edit, Write, MultiEdit and NotebookEdit.
- Files that a shell command changed. The command's text can't tell you what
  `python3 generate.py` wrote, so the hook looks at the disk: which files changed while the
  command ran, in the projects it names or ran in. That covers `cp`, `sed`, redirects and
  scripts.
- Files removed with `rm` or moved away with `mv`.
- `git commit`, `merge`, `cherry-pick`, `revert` and `am`, credited to the repository they ran
  in (`git -C` included), when the session shows no other change or entry there and they
  don't bring a making-of entry along.

**What doesn't:** files that `git checkout`, `pull`, `worktree add` and the like put in place;
generated folders (`node_modules`, `dist`, `build`, caches); `.claude/` and `.git/`.

**What it can't see:** changes made by subagents, by a background command after the turn has
ended, or by a script that writes to a project its command doesn't name. If two sessions
work in one project at the same moment, one can be asked about the other's change.

## The secret check

At the end of a turn the hook also searches the making-of files the session wrote to for
things shaped like a secret: keys from about twenty services, private keys, passwords in URLs,
and values written after words like "password" or "token". If it finds one, Claude is told the
line and the kind, never the value, and given a command that takes the value out without
showing it. It asks once per finding, and Claude tells you what to replace.

It runs after the file is written, so a secret that was committed in the same turn is already
in your git history: replace the secret, don't just delete the line. A password in an ordinary
sentence gets through. If a line is harmless, `<!-- not-a-secret -->` on it stops the question.

To check files yourself, or before a commit:

```bash
python3 hooks/secret_scan.py path/to/MAKING-OF.md   # exits 1 if it finds something
python3 hooks/secret_scan.py --redact path/to/MAKING-OF.md   # takes out what it finds
```

## Reading them back

A dozen making-ofs hold the same lesson learned three times, and nobody reads them side by
side. [`lessons_digest.py`](lessons_digest.py) does: it walks a folder for every
`MAKING-OF.md` / `making-of.md` (skipping `node_modules`, `.git`, `_archive` and
`.claude/worktrees`), pulls out each passage marked `The lesson`, `WRONG THEORY` or
`Correction to`, and writes a dated digest grouped by project.

```bash
python3 -I lessons_digest.py ~/path/to/projects --out-dir ~/path/to/learnings
```

- **Cited by heading, not line number.** Each passage is tied to the `##` heading it sits
  under (Act N, Session N, or the heading's own text), found by parsing the file.
  Mapping grep line numbers to acts by eye is how citations go wrong.
- **What's new since last time.** Each digest ends with a manifest of passage ids; the
  next run lists the passages that weren't in it, dated or not.
- **Optional evidence table.** `--signatures FILE` takes error-signature counts you paste
  from a transcript search (`count | query | last seen | note`, one per line) and shows,
  for each, the making-of passages that mention it. `--rules CLAUDE.md` (repeatable) adds
  whether a rule file already covers it.
- Standard library only, no network, no model. Same files in, same digest out. Deciding
  which lessons become rules is the sweep's job.

### The lessons sweep

`/making-of:lessons-sweep` turns a digest into rules, in three steps:

1. **Collect.** It runs the digest.
2. **Review.** It groups lessons that say the same thing, and proposes a rule only for one
   learned separately in three or more projects or sessions that no rule covers yet. At most
   four at a time, each with its exact text and target file.
3. **Adopt.** Nothing changes until you name the ones you want.

Give it your projects folder, a folder for the reports and your rule files. Keep the reports
folder out of public repositories, because digests quote your making-ofs. Every two weeks is a
good rhythm.

## Without the plugin

Clone this repository, paste the rule and the first file yourself, and add the hook to
`~/.claude/settings.json` (or the one in `CLAUDE_CONFIG_DIR`) with:

```bash
python3 hooks/install-hook.py --root ~/path/to/projects
```

It keeps your other settings and backs the file up first. `--root` limits the hook to one
folder; repeat it for several, or leave it out to check everything. If you move the clone, run
the command again from its new place: until then nothing is checked. `--remove` takes the hook
out. For the sweep, copy `skills/lessons-sweep` to `~/.claude/skills/`.

If you install the plugin as well, it leaves the folders this hook covers to it, so you
aren't asked twice.

## Lessons from running it

The convention has been in daily use since August 2026, the hook since October, across more
than 40 making-ofs.

- **One rule in the parent folder beats a copy in each project.** Copies drift: the three
  per-project copies here had already diverged, and new projects never got one.
- **Code you don't own gets its making-of in the wrapper folder,** not in someone else's
  repository. Keep a wrapper folder around company or third-party checkouts and put the
  file there.
- **Check the branch before trusting a making-of.** A checkout left on an old branch
  shows old decisions. The file is only as current as the commit you are reading.
- **Work done on another machine still gets recorded on the one that decides.** If a
  build or render runs elsewhere from a brief, the session that reviews the result writes
  the entry.

## Working on the kit

```bash
python3 -B -m unittest discover -s tests   # needs git and bash
claude plugin validate .
claude --plugin-dir .                      # try it in one session
```

The hook keeps quiet about its own errors. Set `MAKING_OF_DEBUG=1` to see them. The plugin has
no version number on purpose: every push to `main` is a release.

## Licence

[MIT](LICENSE).
