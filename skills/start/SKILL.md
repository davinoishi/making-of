---
name: start
description: Set up a MAKING-OF.md in a project, or the making-of rule for a whole folder of projects. Use when the user asks to start, set up or add a making-of, to have Claude record decisions and wrong turns in a project, or to move from the settings.json making-of hook to this plugin. It adds a rule to CLAUDE.md and creates the first file. Not for writing an ordinary entry in a project that already has a MAKING-OF.md.
---

# Start a making-of

A `MAKING-OF.md` is the running story of a project: what was decided, what was tested, and
what turned out to be wrong. This sets one up. The plugin's Stop hook then asks for an entry
whenever a session changes files and records nothing.

## 1. Where

- **One project:** the folder that holds its README.
- **Many projects under one folder:** the rule goes once into that folder's `CLAUDE.md`,
  because sessions in its sub-folders read it too. Each project still gets its own file.

If the request doesn't make clear which one, ask. If the folder is a repository the user
doesn't own, put the file in a wrapper folder around it. If the repository is public, say so:
the making-of will be public too.

## 2. The rule

Read `${CLAUDE_PLUGIN_ROOT}/templates/rule.md`. If the `CLAUDE.md` there already has a
making-of section, leave it and say so. Otherwise append the template unchanged, creating the
file if there is none.

## 3. The first file

If there's already a `MAKING-OF.md` (in any case), leave it. Otherwise create it from
`${CLAUDE_PLUGIN_ROOT}/templates/seed.md`, with the project's name and today's date filled in.
Write Session 1 only from what is known: this conversation, or the git log. If it's
reconstructed from the log, say that in the entry. Don't invent wrong turns.

## 4. An older install

Look in the `hooks` of the user's `settings.json` (in `$CLAUDE_CONFIG_DIR` if that is set,
otherwise `~/.claude`) for a command that runs `making-of-stop.py`. If there is one, the plugin
leaves the folders it covers to it, so nothing is asked twice.
Tell the user, and offer to switch over: note its `--root` folders, then run
`python3 "${CLAUDE_PLUGIN_ROOT}/hooks/install-hook.py" --remove` (it backs the file up first).
Those folders go into the plugin's `folders` option:
`/plugin configure making-of@making-of`. Don't remove it without a yes.

## 5. Say what happened

Which files were added or left alone, and what the hook will now do: with the `folders` option
empty, it checks only projects that have a `MAKING-OF.md`.
