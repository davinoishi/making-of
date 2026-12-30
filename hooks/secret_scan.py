#!/usr/bin/env python3
"""Find passwords, keys and tokens in text files, without ever printing them.

    python3 hooks/secret_scan.py FILE [FILE ...]
    python3 hooks/secret_scan.py --redact FILE [LINE ...]

Prints one line per finding (file, line number, what it looks like) and exits 1 if there are
any. --redact replaces the values in the file with a note, on the given lines or on all, so
that nobody has to open the file and copy a secret into a chat to take it out. The making-of Stop hook runs the same check on the making-of files a session wrote to.
A line that contains "not-a-secret" is skipped.

It knows the shapes of common keys, and values given to names like "password". It is a net
with holes: a password written in an ordinary sentence gets through.
"""
import bisect
import math
import os
import re
import sys

ALLOW = "not-a-secret"
KNOWN = [  # (what it is, pattern); the first group, if any, is the secret part
    ("AWS access key", r"(?<![A-Za-z0-9])(?:AKIA|ASIA)([0-9A-Z]{16})(?![A-Za-z0-9])"),
    ("GitHub token", r"(?<![A-Za-z0-9])gh[pousr]_([A-Za-z0-9]{36,255})(?![A-Za-z0-9])"),
    ("GitHub token", r"(?<![A-Za-z0-9])github_pat_(\w{50,255})(?![A-Za-z0-9])"),
    ("GitLab token", r"(?<![A-Za-z0-9])glpat-([\w-]{20,255})"),
    ("Anthropic key", r"(?<![A-Za-z0-9])sk-ant-([\w-]{20,255})"),
    ("OpenAI-style key", r"(?<![A-Za-z0-9])sk-(?!ant-)(?:proj-|svcacct-)?([\w-]{20,255})"),
    ("Stripe key", r"(?<![A-Za-z0-9])[sr]k_live_(\w{16,255})(?![A-Za-z0-9])"),
    ("API key", r"(?<![A-Za-z0-9])sk_([A-Za-z0-9]{32,255})(?![A-Za-z0-9])"),
    ("Slack token", r"(?<![A-Za-z0-9])xox[abeoprs]-([\w-]{10,255})"),
    ("Slack webhook", r"hooks\.slack\.com/services/(T\w{5,20}/B\w{5,20}/\w{16,40})"),
    ("Discord webhook", r"discord(?:app)?\.com/api/webhooks/\d{10,25}/([\w-]{40,100})"),
    ("Google API key", r"(?<![A-Za-z0-9])AIza([\w-]{35})"),
    ("Google client secret", r"(?<![A-Za-z0-9])GOCSPX-([\w-]{20,60})"),
    ("npm token", r"(?<![A-Za-z0-9])npm_([A-Za-z0-9]{36})(?![A-Za-z0-9])"),
    ("Hugging Face token", r"(?<![A-Za-z0-9])hf_([A-Za-z0-9]{30,60})(?![A-Za-z0-9])"),
    ("SendGrid key", r"(?<![A-Za-z0-9])SG\.([\w-]{16,40}\.[\w-]{30,60})"),
    ("Resend key", r"(?<![A-Za-z0-9])re_([A-Za-z0-9]{8,12}_[A-Za-z0-9]{20,40})(?![A-Za-z0-9])"),
    ("Tailscale key", r"(?<![A-Za-z0-9])tskey-(?:auth|api|client)-([\w-]{16,100})"),
    ("signed token (JWT)", r"(?<![A-Za-z0-9])eyJ[\w-]{10,2000}\.eyJ[\w-]{10,4000}\.([\w-]{20,1000})"),
    ("private key", r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----([A-Za-z0-9+/=\\\s>]{20,9000})"),
    ("password in a URL", r"(?<![A-Za-z0-9])[a-z][a-z0-9+.-]{1,20}://[^\s:/@'\"`]{0,100}:([^\s:/@'\"`]{4,200})@"),
    ("bearer token", r"(?i)(?<![A-Za-z0-9])bearer\s{1,3}([\w.~+/-]{20,2000})"),
]
KNOWN = [(kind, re.compile(pattern)) for kind, pattern in KNOWN]
PASSWORD = re.compile(  # written as a setting, so a weak one counts too
    r"(?i)(?:password|passwd|passphrase)[\"'`*]{0,3}\s{0,3}[:=|]\s{0,3}[\"'`*]{0,3}([^\s\"'`,;<>()\[\]{}|]{6,200})")
NAMED = re.compile(
    r"(?i)(?:password|passwd|passphrase|secret|token|api[_ -]?key|access[_ -]?key|private[_ -]?key)"
    r"[\"'`*]{0,3}\s{0,3}(?:[:=|]|\bis\b)\s{0,3}[\"'`*]{0,3}([^\s\"'`,;<>()\[\]{}|]{8,200})")
PLACEHOLDER = re.compile(
    r"(?i)example|your|placeholder|redacted|removed|dummy|change.?me|replace|xxx|\*\*\*|\.\.\.|…|^\$|\$[{(]"
    r"|^(?:pass|password|passwd|secret|user|postgres)$|^(?-i:[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)$")
UUID = re.compile(r"(?i)[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def entropy(text):
    """Bits per character: about 2 for repetitive text, over 3 for random keys."""
    return -sum(n / len(text) * math.log2(n / len(text)) for n in map(text.count, set(text)))


def looks_chosen(value):
    """For a value written after "password:": a password, or just the next word of a sentence?"""
    value = value.rstrip(".:*_")
    if value.replace("-", "").isalpha():
        return value.count("-") >= 2  # three words or more; "case-sensitive" is a description
    return len(value) >= 6 and not re.search(r"^[/~.]|/.*/|\.\w{1,4}$|^\d+-[a-z]+$", value)


def looks_random(value):
    """For a value that only its name gives away: is it a secret, or a word, path or id?"""
    value = value.rstrip(".:*_")
    kinds = [any(c.isdigit() for c in value), any(c.islower() for c in value),
             any(c.isupper() for c in value), any(not c.isalnum() for c in value)]
    return (len(value) >= 8 and kinds[0] and sum(kinds) >= 2 and entropy(value) >= 2.8
            and not UUID.fullmatch(value) and not re.search(r"[/\\].*[/\\]|^[/~.]|\.\w{1,4}$|\(|^\d[\d.,:/-]*\w{0,3}$|^\d+-[a-z]+$", value))


def find(text):
    """[(start, end, what it looks like)] of the secret parts, in order, never overlapping."""
    ends = [m.start() for m in re.finditer("\n", text)]
    allowed = {n for n, line in enumerate(text.split("\n")) if ALLOW in line}
    taken = []
    for kind, pattern in KNOWN + [("password", PASSWORD), ("value of a password, key or token", NAMED)]:
        for m in pattern.finditer(text):
            value = m[1]
            if PLACEHOLDER.search(value):
                continue
            if pattern is PASSWORD:
                fits = looks_chosen(value)
            elif pattern is NAMED:
                fits = looks_random(value)
            else:
                fits = kind == "password in a URL" or entropy(value) >= 2.8 and (
                    any(c.isdigit() for c in value) or value != value.lower() != value.upper())
            if not fits or bisect.bisect_left(ends, m.start()) in allowed:
                continue
            at = bisect.bisect_left(taken, (m.start(1),))
            before, after = taken[at - 1:at], taken[at:at + 1]
            if (before and before[0][1] > m.start(1)) or (after and after[0][0] < m.end(1)):
                continue  # the known kinds go first, so the better name is kept
            taken.insert(at, (m.start(1), m.end(1), kind))
    return taken


def scan(text):
    """[(line number, what it looks like, the value)], in order. Never show the value."""
    ends = [m.start() for m in re.finditer("\n", text)]
    return [(bisect.bisect_left(ends, a) + 1, kind, text[a:b]) for a, b, kind in find(text)]


def redact(path, lines):
    """Replace the values on these lines, or on all; return [(line number, what it was)]."""
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        text = f.read()
    done = []
    for (a, b, kind), (line, _, value) in reversed(list(zip(find(text), scan(text)))):
        if not lines or line in lines:
            tail = value[len(value.rstrip()):]
            text = f"{text[:a]}[removed: {kind}]{tail}{text[b:]}"
            done.append((line, kind))
    if done:
        with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(text)
    return done[::-1]


def shown(path):
    return "".join(c if c.isprintable() else "?" for c in path)


def main():
    args = sys.argv[1:]
    if args[:1] == ["--redact"] and len(args) > 1 and all(a.isdigit() for a in args[2:]):
        done = redact(args[1], {int(a) for a in args[2:]})
        for line, kind in done:
            print(f"{shown(args[1])}:{line}: removed {kind}")
        sys.exit(0 if done else "Nothing found there, so nothing was changed.")
    if not args or args[0].startswith("-"):
        sys.exit(__doc__)
    count = 0
    for path in args:
        if not os.path.isfile(path):
            sys.exit(f"Not a file: {shown(path)}")
        with open(path, encoding="utf-8", errors="replace") as f:
            for line, kind, _ in scan(f.read()):
                print(f"{shown(path)}:{line}: {kind}")
                count += 1
    sys.exit(1 if count else 0)


if __name__ == "__main__":
    main()
