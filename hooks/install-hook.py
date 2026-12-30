#!/usr/bin/env python3
"""Add the making-of Stop hook to ~/.claude/settings.json.

    python3 hooks/install-hook.py [--root ~/path/to/projects ...]

Keeps everything already in the file, backs it up first, and does nothing if the
hook is already there. If the hook is there but its file is gone (this checkout was
moved), it is pointed at this checkout; its --root folders stay unless you give new ones.
Without --root the hook applies to every project.
"""
import argparse
import json
import os
import shlex
import shutil
import sys
import time

HOOK = os.path.join(os.path.dirname(os.path.realpath(__file__)), "making-of-stop.py")


def script_and_roots(command):
    """(hook script, its --root folders) for a command that runs this hook, else None."""
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    at = 1 if words and os.path.basename(words[0]).startswith("python") else 0
    while at and at < len(words) and words[at].startswith("-"):
        at += 1  # python's own options
    if at >= len(words) or os.path.basename(words[at]) != os.path.basename(HOOK):
        return None
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--root", action="append", default=[])
    return os.path.expanduser(words[at]), ap.parse_known_args(words[at + 1:])[0].root


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", default=[])
    ap.add_argument("--settings", default="~/.claude/settings.json")
    args = ap.parse_args()
    path = os.path.expanduser(args.settings)

    settings = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                settings = json.load(f)
        except ValueError as e:
            sys.exit(f"{path} is not valid JSON ({e}). Nothing changed.")

    stops = settings.setdefault("hooks", {}).setdefault("Stop", [])
    installed, roots = None, args.root
    for group in stops:
        for h in group.get("hooks", []):
            ours = script_and_roots(h.get("command", ""))
            if ours:
                script, old_roots = ours
                if os.path.exists(script):
                    print(f"Already installed in {path}:\n  {h['command']}")
                    return
                installed, roots = h, args.root or old_roots

    command = f'python3 "{HOOK}"'
    for r in roots:
        command += f' --root "{os.path.realpath(os.path.expanduser(r))}"'
    if installed:
        installed["command"] = command
    else:
        stops.append({"hooks": [{"type": "command", "command": command, "timeout": 10}]})

    if os.path.exists(path):
        backup = f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(path, backup)
        print(f"Backed up {path} to {backup}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
        f.write("\n")
    did = "Repaired the path of" if installed else "Added"
    print(f"{did} the making-of Stop hook in {path}:\n  {command}")
    gone = [r for r in roots if not os.path.isdir(os.path.expanduser(r))]
    if gone:
        print("These --root folders don't exist, so nothing in them is checked: " + ", ".join(gone))
    print("It applies to sessions started from now on.")


if __name__ == "__main__":
    main()
