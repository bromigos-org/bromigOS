#!/usr/bin/env python3
"""Refuse a change that would put a private name in this public repository.

    check_change.py BASE HEAD [--event FILE] [--names FILE] [--need-names]

It reads what the change adds between BASE and HEAD: the added lines, the new file names and the
commit messages; and, with --event (GitHub's own event file), the pull request's title and text.
What was there before is not read: main's old fixtures are not this change's doing.

The rules are the ones the repository already has:

- tools/release/privacy_guard.py: shapes (private addresses, internal DNS names, tokens). Its private
  patterns (PRIVACY_PATTERNS) are the release notes' list, stricter than the code's, and not read here;
- private_words.py: the hashed words, and the overlay's lab, machine and host names;
- the lab's names, one regular expression per line ('#' starts a comment), from $LAB_NAMES or
  --names FILE. The list itself lives in the private lab repository, never here.

A finding says where it is and which rule, never the matched text: CI's log is public too. A line
that must carry a shape (a test's made-up address) can end with `privacy: allow`; that excuses
shapes only, never a name.

--need-names fails when there is no list of the lab's names, so a missing secret is not a pass.

Exit status: 0 clean, 1 something private, 2 bad arguments, or no list with --need-names.
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "release")]
import privacy_guard  # noqa: E402
import private_words  # noqa: E402

SHAPES = [(label, re.compile(p)) for label, p in privacy_guard.PUBLIC]


def lab_names(text):
    """[(label, regex)] of a list; a line that is not a regular expression stops the check, unnamed."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            out.append((f"a name of the lab (line {n} of the private list)", re.compile(line, re.I)))
        except re.error:
            raise SystemExit(f"check_change: line {n} of the list of the lab's names is not a regular expression")
    return out


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, errors="replace").stdout


def added(base, head):
    """[(path, line number, text)] of every line the change adds."""
    out, path, n, hunk = [], None, 0, False
    diff = git("-c", "core.quotepath=off", "diff", "--no-color", "--no-ext-diff", "--unified=0", "--diff-filter=ACMR", f"{base}...{head}")
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            path, hunk = None, False
        elif line.startswith("@@"):
            n, hunk = int(re.search(r"\+(\d+)", line).group(1)), True
        elif not hunk and line.startswith("+++ b/"):
            path = line[6:].rstrip("\t")
        elif hunk and line.startswith("+"):
            out.append((path, n, line[1:]))
            n += 1
    return out


def words(base, head, event):
    """[(where, line number, text)] of what is said about the change: names of files, commits, the pull request."""
    out = [("the name of a file", i, p) for i, p in enumerate(
        filter(None, git("diff", "--name-only", "-z", "--diff-filter=ACR", f"{base}...{head}").split("\0")), 1)]
    for sha in git("rev-list", f"{base}..{head}").split():
        out += [(f"the message of commit {sha[:8]}", i, t) for i, t in enumerate(git("log", "-1", "--format=%B", sha).splitlines(), 1)]
    if event:
        with open(event) as f:
            pr = json.load(f).get("pull_request") or {}
        for what, key in (("title", "title"), ("text", "body")):
            out += [(f"the pull request's {what}", i, t) for i, t in enumerate((pr.get(key) or "").splitlines(), 1)]
        out.append(("the branch's name", 1, (pr.get("head") or {}).get("ref") or ""))
    return out


def findings(lines, names, finder, shapes):
    """[(where, line number, why)]. Names are refused on every line; shapes not where a line allows them."""
    out = []
    for where, n, text in lines:
        why = next((label for label, rx in names if rx.search(text)), None) or finder.search(text)
        if why:
            out.append((where, n, why))
    return sorted(set(out + privacy_guard.scan_lines(lines, shapes)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("--event")
    ap.add_argument("--names")
    ap.add_argument("--need-names", action="store_true")
    a = ap.parse_args(argv)
    text = os.environ.get("LAB_NAMES", "")
    if a.names:
        with open(a.names) as f:
            text = f.read()
    names = lab_names(text)
    if a.need_names and not names:
        print("privacy: there is no list of the lab's names here (the secret LAB_NAMES), so this cannot say the change is clean")
        return 2
    lines = added(a.base, a.head) + words(a.base, a.head, a.event)
    bad = findings(lines, names, private_words.Finder(), SHAPES)
    for where, n, why in bad:
        print(f"{where}:{n}: {why}")
    if bad:
        print("\nThis repository is public, so these are already visible on the branch. Say it without the name (\"the control\n"
              "server\", \"the lab's address\"), then replace the branch with fresh commits on main and correct the pull request's\n"
              "text: a new commit on top leaves the old one in view. A made-up address in a test can end with `privacy: allow`.")
        return 1
    print(f"privacy: {len(lines)} added lines, names and messages hold nothing private"
          + ("" if names else " (the lab's names were not checked: there is no list of them here)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
