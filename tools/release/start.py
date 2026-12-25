#!/usr/bin/env python3
"""Does this push to main land a release that nothing else starts? (docs/release.md, "When main lives on our own git server")

    python3 tools/release/start.py BEFORE AFTER

release-start.yml runs it on a push that changes tools/release/current.json. A release pull request merged at GitHub starts
release.yml by itself. One that landed on our own git server reaches GitHub as a plain push, and then this starts it. Which
of the two it was is read twice: from who made the commit, and from GitHub's pull requests. When those disagree, or anything
else isn't as a prepared release has it, this exits 1 with the reason and nothing is released.

Writes `tag` and `sha` (the release commit) to GITHUB_OUTPUT when there is a release to start, and neither when there is none.
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import release  # noqa: E402

SLUG, CURRENT = os.environ.get("GITHUB_REPOSITORY") or "bromigos-org/bromigOS", "tools/release/current.json"
# what prepare.sh commits, and nothing else
FILES = {"CHANGELOG.md", "manual/src/whats-new.md", "core/Cargo.toml", "core/Cargo.lock", CURRENT}
GITHUB = "noreply@github.com"          # who commits what is merged at GitHub
TAGS = {"rc": r"v{}-rc[1-9]\d*", "stable": r"v{}"}


class Refused(Exception):
    """Nothing is released, and somebody has to look."""


def git(repo, *args):
    done = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if done.returncode:
        raise Refused(f"git {args[0]}: {done.stderr.strip()[:200]}")
    return done.stdout


def decide(repo, before, after, api=None, main="main"):
    """((tag, release commit) or None, why). `main`: the branch that was pushed."""
    if not re.fullmatch(r"[0-9a-f]{40}", before) or not before.strip("0"):
        raise Refused("GitHub names no commit that main was on before")
    if subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", before, after], capture_output=True).returncode:
        raise Refused(f"main was on {before[:7]}, and that isn't under {after[:7]}")
    landed = git(repo, "log", "--first-parent", "--format=%H", f"{before}..{after}", "--", CURRENT).split()
    if len(landed) != 1:
        raise Refused(f"{len(landed)} commits of this push change {CURRENT}, not one")
    sha, = landed
    try:
        pulls = [pull for pull in release.pulls_of(SLUG, sha, api) if pull.get("merged_at") and (pull.get("base") or {}).get("ref") == main]
    except (Exception, SystemExit) as error:
        raise Refused(f"GitHub didn't say whether {sha[:7]} is a pull request's: {error}") from error
    by_github = git(repo, "log", "-1", "--format=%ce", sha).strip() == GITHUB
    if by_github and pulls:
        return None, f"{sha[:7]} was merged at GitHub (#{pulls[0].get('number')}). If that was a release, its merge has started release.yml"
    if by_github or pulls:
        raise Refused(f"{sha[:7]} was committed by {'GitHub' if by_github else 'somebody else than GitHub'}, and "
                      f"GitHub names {'a' if pulls else 'no'} merged pull request for it: this can't tell whether release.yml was started already")
    files = set(git(repo, "diff", "--name-only", "--no-renames", f"{sha}^", sha).splitlines())
    if files - FILES:
        raise Refused(f"{sha[:7]} changes more than a release does: {', '.join(sorted(files - FILES)[:5])}")
    try:
        about = json.loads(git(repo, "show", f"{sha}:{CURRENT}"))
        tag, version, kind = (str(about[key]) for key in ("tag", "version", "kind"))
    except (ValueError, KeyError, TypeError) as error:
        raise Refused(f"{CURRENT} at {sha[:7]} can't be read: {type(error).__name__} {error}") from error
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or kind not in TAGS or not re.fullmatch(TAGS[kind].format(re.escape(version)), tag):
        raise Refused(f"{CURRENT} at {sha[:7]} names {tag!r}, {kind!r} and {version!r}: no release")
    if git(repo, "ls-remote", "--tags", "origin", f"refs/tags/{tag}").strip():
        raise Refused(f"{tag} exists already")
    return (tag, sha), f"{sha[:7]} lands {tag}, and it wasn't merged at GitHub"


def main(args):
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        found, why = decide(".", *args, main=os.environ.get("GITHUB_REF_NAME") or "main")
    except Refused as error:
        print(f"::error::nothing is released: {error}. docs/release.md, \"When main lives on our own git server\", says what to do", file=sys.stderr)
        return 1
    print(why)
    if found:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
            handle.write("tag={}\nsha={}\n".format(*found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
