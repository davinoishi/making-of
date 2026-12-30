#!/usr/bin/env python3
"""Add the making-of Stop hook to your settings.json (in ~/.claude, or CLAUDE_CONFIG_DIR).

    python3 hooks/install-hook.py [--root ~/path/to/projects ...]
    python3 hooks/install-hook.py --remove

You don't need this with the making-of plugin, which brings the hook itself.

Keeps everything already in the file, backs it up first, and does nothing if the
hook is already there. If the hook is there but its file is gone (this checkout was
moved), it is pointed at this checkout; its --root folders stay unless you give new ones.
Without --root the hook applies to every project.
"""
import argparse
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time

HOOK = os.path.join(os.path.dirname(os.path.realpath(__file__)), "making-of-stop.py")
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("making_of_stop", HOOK)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def save(path, settings):
    path = os.path.realpath(path)  # a linked settings file stays a link
    text = json.dumps(settings, indent=2) + "\n"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, new = tempfile.mkstemp(dir=os.path.dirname(path), prefix="settings-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if os.path.exists(path):
            backup = base = f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
            n = 1
            while os.path.exists(backup):
                n += 1
                backup = f"{base}-{n}"
            shutil.copy2(path, backup)
            shutil.copymode(path, new)
            print(f"Backed up {path} to {backup}")
        os.replace(new, path)
    except BaseException:
        os.unlink(new)
        raise


def by_hand(path, command):
    sys.exit(f"The hook in {path} is part of a longer command. Nothing changed; edit it by hand:\n  {command}")


def remove(path, settings):
    groups = settings.get("hooks", {}).get("Stop", [])
    ours = [h["command"] for g in groups for h in g.get("hooks", []) if hook.parse_command(h.get("command"))]
    for command in ours:
        if not hook.parse_command(command)[2]:
            by_hand(path, command)
    if not ours:
        print(f"No making-of hook in {path}. Nothing changed.")
        return
    for g in groups:
        g["hooks"] = [h for h in g.get("hooks", []) if h.get("command") not in ours]
    settings["hooks"]["Stop"] = [g for g in groups if g["hooks"]]
    if not settings["hooks"]["Stop"]:
        del settings["hooks"]["Stop"]
    if not settings["hooks"]:
        del settings["hooks"]
    save(path, settings)
    print("Removed:\n  " + "\n  ".join(ours))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", default=[])
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--settings", default=hook.settings_file())
    args = ap.parse_args()
    path = os.path.expanduser(args.settings)

    settings = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                settings = json.load(f)
        except ValueError as e:
            sys.exit(f"{path} is not valid JSON ({e}). Nothing changed.")

    if args.remove:
        remove(path, settings)
        return
    stops = settings.setdefault("hooks", {}).setdefault("Stop", [])
    installed, roots = None, args.root
    for group in stops:
        for h in group.get("hooks", []):
            ours = hook.parse_command(h.get("command"))
            if ours:
                script, old_roots, alone = ours
                if os.path.exists(script):
                    print(f"Already installed in {path}:\n  {h['command']}")
                    return
                if not alone:
                    by_hand(path, h["command"])
                installed, roots = h, args.root or old_roots

    command = f'python3 "{HOOK}"'
    for r in roots:
        command += f' --root "{os.path.realpath(os.path.expanduser(r))}"'
    if installed:
        installed["command"] = command
    else:
        stops.append({"hooks": [{"type": "command", "command": command, "timeout": 10}]})

    save(path, settings)
    did = "Repaired the path of" if installed else "Added"
    print(f"{did} the making-of Stop hook in {path}:\n  {command}")
    gone = [r for r in roots if not os.path.isdir(os.path.expanduser(r))]
    if gone:
        print("These --root folders don't exist, so nothing in them is checked: " + ", ".join(gone))
    print("It applies to sessions started from now on.")


if __name__ == "__main__":
    main()
