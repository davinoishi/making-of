#!/usr/bin/env python3
"""Claude Code Stop hook: don't let a turn end with unrecorded changes.

Reads the session transcript. If a project's files were changed after the session's last
write to that project's MAKING-OF.md, it blocks the stop once and tells Claude to append
an entry (or to say in one line why none is needed). It blocks again only if more changes
follow, so a turn that already answered is never nagged twice.

It also looks for passwords and keys in the making-of files the session wrote to
(secret_scan.py), and blocks once for each it finds, naming the line and never the value.

Usage in settings.json (user level, so it covers sessions started in any sub-folder):

    "hooks": {"Stop": [{"hooks": [{"type": "command",
        "command": "python3 /path/to/making-of-stop.py --root ~/path/to/projects"}]}]}

--root limits it to changes under one folder; repeat it for several. Without --root it
applies everywhere. --plugin is how the making-of plugin runs it: the folders come from the
plugin's option, and with none set it checks only projects that already have a MAKING-OF.md.
It never fails a session: any error exits 0.

How it decides
- A file's project is the nearest folder above it that holds a MAKING-OF.md. A git worktree
  under .claude/worktrees/ counts as the checkout it belongs to.
- Edit and Write calls name their file. A shell command doesn't, so the hook looks at the
  disk: which files in the projects the command names (or ran in) changed while it ran.
  That sees cp, sed, redirects and scripts alike. What leaves no file behind to look at
  (rm, the source of an mv) and git commits and merges are read from the command.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from datetime import datetime

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
MAKING_OF = "making-of.md"
IGNORED_PARTS = ("/.claude/", "/.git/")
TEMP = ("/tmp", "/private/tmp", "/private/var", "/var/folders")
# Folders whose contents are generated, and never worth an entry.
SKIP_DIRS = {".git", ".claude", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
             ".next", ".cache", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
SKIP_FILES = (".pyc", ".DS_Store", "-journal", "-wal", "-shm")
WORKTREE = re.compile(r"/\.claude/worktrees/[^/]+(?=/|$)")
HEREDOC = re.compile(r"<<-?\s{0,9}(['\"]?)(\w{1,99})\1")
# Every pattern here runs on commands of any size, so none may backtrack over a long run.
PATHLIKE = re.compile(r"[\w.${}~@+/-]+")
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
NAMED = re.compile(r"(?<![\w./~-])making-of\.md", re.I)
# Text that writes, for when the disk can no longer say (see Session.overwritten).
WRITES = re.compile(r">>|\bwrite|\btee\b|\bsed\s{1,9}-i|\bopen\([^)]{0,300}['\"][aw]"
                    r"|>\s{0,9}\S{0,300}making-of\.md", re.I)
OPERATOR = re.compile(r"^[;&|()<>\n]+$")
GIT_RECORD = {"commit", "merge", "cherry-pick", "revert", "am"}
# These rewrite files with work that already exists somewhere, so what they touch is no change.
GIT_SYNC = {"checkout", "switch", "pull", "worktree", "clone", "reset", "rebase", "stash",
            "restore", "merge", "cherry-pick", "revert", "am", "init"}
HERE = os.path.dirname(os.path.realpath(__file__))
DEBUG = bool(os.environ.get("MAKING_OF_DEBUG"))  # show errors instead of staying quiet
LONGEST = 4096      # characters in a path
SLACK = 0.05        # seconds; file clocks run a little behind
WALK_SECONDS = 5.0  # of the hook's 10-second limit
NOTE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?:\.plugin)?\.json|new-\w+\.tmp")
KEEP_DAYS = 30      # notes about sessions older than this are deleted
TRIES = 2           # times to look again for a command whose search ran out of time

REASON = (
    "MAKING-OF check: this session changed files in these projects after its last entry in "
    "their MAKING-OF.md:\n{projects}\nBefore you finish, append to the MAKING-OF.md of each "
    "one (create it if there is none), following the rules in the nearest CLAUDE.md: a new "
    "dated entry at the bottom, or extend this session's entry if it already "
    "has one. Record what was decided, what was tested, and what turned out "
    "wrong, with receipts. If the change was trivial (a typo, formatting, a "
    "path fix) or the work is a read-only answer, reply with one line starting "
    "'No making-of entry:' and the reason instead. Do not invent wrong turns."
)

SECRET_REASON = (
    "MAKING-OF secret check: these lines look like they hold a password or key:\n{lines}\n"
    "A making-of often ends up public. Unless you already know that a line is harmless, take the "
    "value out without opening the file, so it isn't copied into this conversation:\n"
    "python3 {tool} --redact FILE LINE\n"
    "(This is the one exception to never editing an entry.) Then check whether it was already "
    "committed or pushed, and tell the user what kind of secret it was so they can replace it. "
    "If a line is harmless, say so; adding <!-- not-a-secret --> to it stops the question in "
    "later sessions. Never repeat the value."
)


def real(path, cwd=None):
    return os.path.realpath(os.path.join(cwd or os.getcwd(), os.path.expanduser(path)))


def within(path, folder):
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def without_heredocs(text):
    """The command without the bodies of its here-documents: those are another program's text."""
    kept, waiting = [], []
    for line in text.split("\n"):
        if waiting:
            if line.strip() == waiting[0]:
                waiting.pop(0)
            continue
        kept.append(HEREDOC.sub("", line))
        waiting = [m[2] for m in HEREDOC.finditer(line)]
    return "\n".join(kept).replace("\\\n", " ")


def shown(path):
    """A path for the message to Claude. Whoever named the file chose this text, so it stays on
    one line, without control or invisible characters, and at a sane length."""
    text = "".join(c if c.isprintable() else "?" for c in path)
    return text if len(text) <= 400 else f"{text[:200]}[...]{text[-190:]}"


def generated(path):
    return path.endswith(SKIP_FILES) or not SKIP_DIRS.isdisjoint(WORKTREE.sub("", path).split(os.sep))


def is_making_of(path):
    return os.path.basename(path).lower() == MAKING_OF


class Projects:
    """Maps files to projects. A project is named by its folder in the main checkout."""

    def __init__(self, roots, existing_only=False, elsewhere=()):
        self.roots = roots
        self.elsewhere = elsewhere          # folders that another making-of hook looks after
        self.existing_only = existing_only  # leave projects without a making-of alone
        self.cache = {}

    def covers(self, path):
        """Is this file one the hook watches?"""
        if not self.in_scope(path) or any(within(path, r) for r in self.elsewhere):
            return False
        return not self.existing_only or any(map(self.has_making_of, self.find(path)))

    def in_scope(self, path):
        if self.roots:
            root = next((r for r in self.roots if within(path, r)), None)
            if root is None:
                return False
            path = path[len(root.rstrip(os.sep)):]
        elif any(within(path, t) for t in TEMP):
            return False
        return not any(part in WORKTREE.sub("", path) + "/" for part in IGNORED_PARTS)

    def has_making_of(self, folder):
        if folder not in self.cache:
            try:
                self.cache[folder] = any(is_making_of(n) and os.path.isfile(os.path.join(folder, n))
                                         for n in os.listdir(folder))
            except OSError:
                self.cache[folder] = False
        return self.cache[folder]

    def walkable(self, folder):
        """Without --root, a stray "/word" in a command must not send the hook round the disk."""
        return bool(self.roots) or self.has_making_of(folder) or (
            folder != os.path.expanduser("~") and os.path.exists(os.path.join(folder, ".git")))

    def find(self, path):
        """(project, folder on disk) for a file or folder; they differ in a worktree."""
        top = next((r for r in self.roots if within(path, r)), os.sep)
        first = folder = path if os.path.isdir(path) else os.path.dirname(path)
        while within(folder, top):
            main = WORKTREE.sub("", folder)
            if self.has_making_of(folder) or self.has_making_of(main):
                return main, folder
            if folder == os.path.dirname(folder):
                break
            folder = os.path.dirname(folder)
        return WORKTREE.sub("", first), first  # nobody keeps a making-of here yet


class Command:
    """What a shell command's text says: folders it names, files it removes, git it runs."""

    def __init__(self, text, cwd):
        self.places = [cwd]   # folders and files it ran in or names
        self.gone = []        # paths given to rm, or moved away
        self.moved = []       # where mv put things
        self.git = []         # (verb, folder, names a making-of)
        self.vars = {"HOME": os.path.expanduser("~"), "PWD": cwd}
        self.cwd = cwd
        for words, targets in self.split(without_heredocs(text)):
            self.name(words + targets)
            self.read(words)
        for word in set(PATHLIKE.findall(text)):
            path = self.expand(word.lstrip("-+@")) if "/" in word and len(word) < LONGEST else None
            if path:
                self.places += {real(path, cwd), real(path, self.cwd)}
        for name in set(NAMED.findall(text)):
            self.places.append(real(name, self.cwd))

    @staticmethod
    def split(shell):
        """Yield (words, redirect targets) for each simple command."""
        lexer = shlex.shlex(shell, posix=True, punctuation_chars=";&|()<>\n")
        lexer.whitespace, lexer.whitespace_split = " \t\r", True
        words, targets, redirect = [], [], False
        try:
            for token in lexer:
                if OPERATOR.match(token):
                    redirect = "<" in token or ">" in token
                    if redirect:
                        if words and words[-1].isdigit():
                            words.pop()  # the 2 of 2>
                    else:
                        yield words, targets
                        words, targets = [], []
                elif redirect:
                    targets.append(token)
                    redirect = False
                else:
                    words.append(token)
        except ValueError:  # unbalanced quotes: keep what was read
            pass
        yield words, targets

    def name(self, words):
        """Remember words that are paths, also those with spaces or without a slash."""
        for word in set(words):
            path = self.expand(word) if len(word) < LONGEST else None
            if path and not path.startswith("-") and "\0" not in path:
                path = real(path, self.cwd)
                if os.path.lexists(path) or os.path.isdir(os.path.dirname(path)):
                    self.places.append(path)

    def expand(self, word):
        """The word with known variables filled in, or None if one isn't known."""
        out = VARIABLE.sub(lambda m: self.vars.get(m[1] or m[2], "\0"), word)
        return None if "\0" in out or "$" in out else out

    def read(self, words):
        while words and (words[0] in ("then", "do", "else", "{", "!", "sudo", "command", "time")
                         or re.match(r"^\w+=", words[0])):
            word = words.pop(0)
            if "=" in word:
                name, value = word.split("=", 1)
                value = self.expand(value)
                if value is None:
                    self.vars.pop(name, None)
                else:
                    self.vars[name] = value
        if not words:
            return
        verb = os.path.basename(words[0])
        args = [self.expand(w) for w in words[1:]]
        paths = [real(a, self.cwd) for a in args if a and len(a) < LONGEST and not a.startswith("-")]
        if verb == "cd" and paths:
            self.cwd = paths[0]
            self.places.append(self.cwd)
        elif verb in ("rm", "unlink", "rmdir"):
            self.gone += paths
        elif verb == "mv" and len(paths) > 1:
            self.gone += paths[:-1]
            for p in paths[:-1]:
                inside = os.path.join(paths[-1], os.path.basename(p))
                self.moved.append(inside if os.path.lexists(inside) else paths[-1])
        elif verb == "git":
            self.read_git(args)

    def read_git(self, args):
        folder, i = self.cwd, 0
        while i < len(args) and (args[i] or "-").startswith("-"):
            if args[i] == "-C" and i + 1 < len(args):
                if args[i + 1] is None:
                    return  # which repository can't be told
                folder = real(args[i + 1], folder)
            i += 2 if args[i] in ("-C", "-c") else 1
        if i >= len(args) or args[i] is None or "--abort" in args:
            return
        self.places.append(folder)
        self.git.append((args[i], folder, any(a and is_making_of(a) for a in args[i:])))
        if args[i] in ("rm", "mv"):
            paths = [real(a, folder) for a in args[i + 1:] if a and not a.startswith("-")]
            self.gone += paths if args[i] == "rm" else paths[:-1]


class Session:
    def __init__(self, projects, state):
        self.projects = projects
        self.seen = state.get("seen", {})  # tool call id -> events already read from the disk
        self.tries = state.get("tries", {})
        self.cut_short = set()  # folders whose search ran out of time
        self.dirty = {}
        self.deadline = time.monotonic() + WALK_SECONDS
        self.trees = {}
        self.events = []  # ("change" | "entry" | "git", project, detail)

    def files(self, folder):
        """[(path, mtime, ctime)] for a project's own files, without projects nested in it."""
        if folder in self.trees:
            return self.trees[folder]
        found, todo = [], [folder]
        while todo:
            if time.monotonic() > self.deadline:
                self.cut_short.add(folder)
                break
            here = todo.pop()
            try:
                with os.scandir(here) as it:
                    entries = list(it)
            except OSError:
                continue
            if here != folder and any(is_making_of(e.name) and e.is_file() for e in entries):
                continue
            for n, e in enumerate(entries):
                if n % 1000 == 999 and time.monotonic() > self.deadline:
                    self.cut_short.add(folder)
                    break
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.name not in SKIP_DIRS:
                            todo.append(e.path)
                    elif not e.name.endswith(SKIP_FILES):
                        s = e.stat(follow_symlinks=False)
                        found.append((e.path, s.st_mtime, s.st_ctime))
                except OSError:
                    continue
        self.trees[folder] = found
        return found

    def by_git(self, path, synced):
        """Is this file as git left it, in a repository the command switched or merged?"""
        if not any(within(path, top) for top in synced):
            return False
        top = repo_top(os.path.dirname(path))
        if top not in self.dirty:
            out = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", top, "ls-files", "-mo",
                                  "--exclude-standard", "-z"], capture_output=True, timeout=3)
            self.dirty[top] = {os.path.join(top, os.fsdecode(n)) for n in out.stdout.split(b"\0")}
        return path not in self.dirty[top]

    @staticmethod
    def removed(path, start):
        """Gone, and by this command: the folder it was in has changed since the start."""
        if os.path.lexists(path):
            return False
        while not os.path.isdir(path):
            path = os.path.dirname(path)
        return os.stat(path).st_mtime >= start - SLACK

    @staticmethod
    def overwritten(path, end):
        """Did a making-of change again after the command? Another session may have added to
        it, and then its times no longer show what this command did."""
        try:
            return is_making_of(path) and os.stat(path).st_mtime > end
        except OSError:
            return False

    def edit(self, path):
        if self.projects.covers(path):
            kind = "entry" if is_making_of(path) else "change"
            self.events.append((kind, self.projects.find(path)[0], path))

    def bash(self, call, text, cwd, start, end, failed):
        if call in self.seen:
            self.events += [tuple(e) for e in self.seen[call]]
            return
        cmd = Command(text, cwd)
        find, covers = self.projects.find, self.projects.covers
        changes, entries, recorded = {}, {}, []

        synced = [repo_top(f) for verb, f, _ in cmd.git if verb in GIT_SYNC]
        folders = {find(p) for p in set(cmd.places) if covers(p)}
        for project, folder in sorted(folders):
            if not self.projects.walkable(folder):
                continue
            for path, mtime, ctime in self.files(folder):
                if not (start - SLACK <= mtime <= end or start - SLACK <= ctime <= end):
                    continue
                if self.by_git(path, synced):
                    continue
                if is_making_of(path):
                    entries[path] = project
                else:
                    changes.setdefault(project, path)
        if not failed and WRITES.search(text):
            entries.update({p: find(p)[0] for p in cmd.places if covers(p) and self.overwritten(p, end)})
        for path in cmd.gone:
            if covers(path) and not generated(path) and self.removed(path, start):
                changes.setdefault(find(path)[0], path)
        for path in cmd.moved:
            if covers(path) and os.path.lexists(path):
                if is_making_of(path):
                    entries[path] = find(path)[0]
                else:
                    changes.setdefault(find(path)[0], path)

        # A commit or merge that carries the making-of along needs no other entry.
        carried = {repo_top(f) for _, f, names in cmd.git if names}
        for verb, folder, _ in cmd.git:
            top = repo_top(folder)
            if verb not in GIT_RECORD or failed or top in carried or not covers(folder):
                continue
            project, disk = find(folder)
            if verb != "commit" and any(
                    is_making_of(p) and start - SLACK <= c <= end for p, _, c in self.files(disk)):
                continue
            recorded.append((project, folder))

        events = [("change", p, w) for p, w in changes.items()]
        events += [("entry", p, w) for w, p in sorted(entries.items())]
        events += [("git", p, w) for p, w in recorded]
        if self.cut_short.isdisjoint(f for _, f in folders) or self.tries.get(call, 0) >= TRIES:
            self.seen[call] = events
            self.tries.pop(call, None)
        else:
            self.tries[call] = self.tries.get(call, 0) + 1  # look again at the next stop
        self.events += events


def repo_top(folder):
    here = folder
    while not os.path.exists(os.path.join(here, ".git")):
        if here == os.path.dirname(here):
            return folder
        here = os.path.dirname(here)
    return here


def stamp(entry, default):
    try:
        return datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, AttributeError):
        return default


def calls(transcript):
    """Yield (id, tool, input, cwd, start, end, failed) for each tool call, in order."""
    found, results = [], {}
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"tool_use"' not in line and '"tool_result"' not in line:
                continue
            try:
                entry = json.loads(line)
                content = entry["message"]["content"]
            except (ValueError, KeyError, TypeError):
                continue
            for block in content if isinstance(content, list) else ():
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and entry.get("type") == "assistant":
                    found.append((block, entry))
                elif block.get("type") == "tool_result":
                    results[block.get("tool_use_id")] = (stamp(entry, None), bool(block.get("is_error")))
    for n, (block, entry) in enumerate(found):
        call, inp = block.get("id") or str(n), block.get("input") or {}
        end, failed = results.get(call, (None, False))
        if inp.get("run_in_background"):
            end = None  # its result only says that it started
        yield (call, block.get("name"), inp, entry.get("cwd"),
               stamp(entry, None), end or time.time(), failed)


def unrecorded(events):
    """{project: (position of its last change, an example)} for changes after its last entry."""
    pending, known = {}, set()
    for i, (kind, project, detail) in enumerate(events):
        if kind == "entry":
            pending.pop(project, None)
        elif kind == "change":
            pending[project] = (i, detail)
        elif not any(within(p, project) for p in known):
            # A commit or merge counts only when nothing it could hold was seen before.
            pending[project] = (i, detail)
        known.add(project)
    return pending


def parse_command(command):
    """(script, --root folders, is that all it does) if a settings command runs this hook, else None."""
    try:
        words = shlex.split(command)
    except (ValueError, AttributeError, TypeError):
        return None
    at = 1 if words and os.path.basename(words[0]).startswith("python") else 0
    while at and at < len(words) and words[at].startswith("-"):
        at += 1  # python's own options
    if at >= len(words) or os.path.basename(words[at]) != "making-of-stop.py":
        return None
    script, rest, roots = os.path.expanduser(words[at]), words[at + 1:], []
    while rest:
        if rest[0] == "--root" and len(rest) > 1:
            roots.append(rest[1])
            rest = rest[2:]
        elif rest[0].startswith("--root="):
            roots.append(rest[0][len("--root="):])
            rest = rest[1:]
        else:
            return script, roots, False
    return script, roots, True


def secrets(session, told):
    """New findings in the making-of files this session wrote to: ["path, line 3: AWS access key"]."""
    files = {w for kind, _, w in session.events if kind == "entry" and w}
    if not files:
        return []
    sys.dont_write_bytecode = True
    sys.path.insert(0, HERE)
    import secret_scan
    lines = []
    for path in sorted(files):
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                found = secret_scan.scan(f.read())
        except OSError:
            continue
        for number, kind, value in found:
            # Four characters of a hash: enough to know it again, useless for guessing it.
            key = f"{path} {kind} " + hashlib.sha256(value.encode()).hexdigest()[:4]
            if key not in told:
                told.append(key)
                lines.append(f"{shown(path)}, line {number}: {kind}")
    return lines


def notes_folder(plugin):
    """Where to remember what was already asked: the user's own folder, not the shared temp one."""
    data = os.environ.get("CLAUDE_PLUGIN_DATA") if plugin else None
    return os.path.join(data or os.path.dirname(settings_file()), "making-of-hook")


def save_notes(path, notes):
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, new = tempfile.mkstemp(dir=folder, prefix="new-", suffix=".tmp")  # private, and never through a link
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(notes, f)
        os.replace(new, path)
    except BaseException:
        os.unlink(new)
        raise
    try:
        clear_old_notes(folder)
    except OSError:
        pass  # the notes are saved, and that's what counts


def clear_old_notes(folder):
    """Delete this hook's own notes about sessions long gone, and nothing else."""
    if os.path.islink(folder):
        return
    old = time.time() - KEEP_DAYS * 86400
    with os.scandir(folder) as entries:
        for e in entries:
            if NOTE.fullmatch(e.name) and e.is_file(follow_symlinks=False) and e.stat().st_mtime < old:
                os.unlink(e.path)


def settings_file():
    return os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"),
                        "settings.json")


def settings_hook_folders():
    """Folders a making-of hook in the user's settings.json looks after; "/" when it has no --root."""
    try:
        with open(settings_file(), encoding="utf-8") as f:
            groups = json.load(f)["hooks"]["Stop"]
        found = [parse_command(h.get("command")) for g in groups for h in g["hooks"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return [real(r) for hook in found if hook and os.path.exists(hook[0]) for r in hook[1] or ["/"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", default=[])
    ap.add_argument("--plugin", action="store_true")
    args = ap.parse_args()

    data = json.load(sys.stdin)
    elsewhere = []
    if args.plugin:
        elsewhere = settings_hook_folders()
        # Claude Code joins the values of a list option with commas.
        folders = os.environ.get("CLAUDE_PLUGIN_OPTION_FOLDERS", "").split(",")
        args.root += [f.strip() for f in folders if f.strip()]
    transcript = data.get("transcript_path")
    if not transcript or not os.path.exists(transcript):
        return

    state_file = os.path.join(notes_folder(args.plugin), re.sub(
        r"[^\w-]", "_", data.get("session_id", "x")) + (".plugin" if args.plugin else "") + ".json")
    try:
        state = {}
        if os.path.isfile(state_file):  # not a pipe, which would hang
            with open(state_file, encoding="utf-8") as f:
                state = json.load(f)
    except (OSError, ValueError):
        state = {}
    if not isinstance(state, dict):
        state = {}  # written by an earlier version

    session = Session(Projects([real(r) for r in args.root], args.plugin and not args.root, elsewhere), state)
    for call, name, inp, cwd, start, end, failed in calls(transcript):
        try:
            cwd = real(cwd or data.get("cwd") or os.getcwd())
            if name in WRITE_TOOLS and not failed:
                path = inp.get("file_path") or inp.get("notebook_path")
                if path:
                    session.edit(real(path, cwd))
            elif name == "Bash" and start is not None:
                session.bash(call, inp.get("command") or "", cwd, start, end, failed)
        except Exception:  # one odd command must not hide the changes after it
            if DEBUG:
                raise

    told = state.get("told", {})  # project -> position of the last change we blocked on
    new = {}
    if not data.get("stop_hook_active"):  # else we already blocked this turn; don't ask twice
        pending = unrecorded(session.events)
        new = {p: v for p, v in pending.items() if v[0] > told.get(p, -1)}
        told.update({p: v[0] for p, v in new.items()})
    # Always, because the entry is usually written in answer to the block.
    warned, leaks = state.get("warned", []), []
    try:
        leaks = secrets(session, warned)
    except Exception:  # the other check still counts
        if DEBUG:
            raise
    notes = {"seen": session.seen, "tries": session.tries, "told": told, "warned": warned}
    try:
        save_notes(state_file, notes)
    except OSError as e:
        # Without notes it would ask the same thing every turn. Tell the user and stay out.
        if new or leaks:
            print(json.dumps({"systemMessage": "The making-of check is off: it can't save its notes in "
                                               f"{shown(os.path.dirname(state_file))} ({e.strerror})."}))
        return

    reasons = []
    if leaks:
        reasons.append(SECRET_REASON.format(
            lines="\n".join(leaks), tool=shlex.quote(shown(os.path.join(HERE, "secret_scan.py")))))
    if new:
        lines = "\n".join(f"{shown(p)}\n  (for example {shown(w)})" for p, (_, w) in sorted(new.items()))
        reasons.append(REASON.format(projects=lines))
    if reasons:
        print(json.dumps({"decision": "block", "reason": "\n\n".join(reasons)}))


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit):  # a broken reminder must never break a session
        if DEBUG:
            raise
    sys.exit(0)
