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
