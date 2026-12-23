#!/usr/bin/env python3
"""Whether a scheduled release run has work to do (docs/release.md, "Releases by themselves").

release-prepare.yml and release-promote.yml also run on a daily schedule. Before either does
anything, this says whether it is due, and why not when it isn't:

  schedule.py prepare [--output FILE] [--summary FILE] [--no-ci]
  schedule.py promote [--days N] [--output FILE] [--summary FILE] [--no-ci]

prepare is due when bromigOS's main is green, has commits since the newest release tag (rc or
stable), and no release PR (a release/ branch) is open already. promote is due when the newest
release candidate is at least N days old (default 3, the RELEASE_RC_DAYS variable), has a
GitHub Release that isn't withdrawn, has no stable tag yet, no newer rc or stable release
exists, and main is green.

It writes `due=yes` or `due=no` (and `reason=...`, and for promote `rc=...`) to --output (the
step's $GITHUB_OUTPUT), the verdict to --summary ($GITHUB_STEP_SUMMARY), and prints the
verdict. It exits 0 either way: "not due" is a quiet day, not a failure. Only a question it
cannot answer (git or gh failing) exits non-zero, so the run is red and someone looks.

--no-ci skips the green-main check (for a try by hand). The check itself is release.py
ci-green, the one release-prepare and release-promote use.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
REPO = "bromigos-org/bromigOS"
ANY_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-rc(\d+))?$")
DAY = 86400
DEFAULT_DAYS = 3


class Unknown(Exception):
    """A question this can't answer: the run fails rather than guess."""


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise Unknown(f"git {' '.join(args[:2])}: {r.stderr.strip()[-400:]}")
    return r.stdout.strip()


def key(tag):
    """Sort key: v0.1.2-rc1 < v0.1.2-rc2 < v0.1.2 < v0.1.3-rc1."""
    m = ANY_TAG.match(tag)
    a, b, c, rc = m.groups()
    return (int(a), int(b), int(c), int(rc) if rc else float("inf"))


def release_tags(repo):
    return sorted((t for t in git(repo, "tag", "-l", "v*").split() if ANY_TAG.match(t)), key=key)


def tag_time(repo, tag):
    """When the tag was made: an annotated tag's own date, a plain tag's commit's."""
    out = git(repo, "for-each-ref", "--format=%(creatordate:unix)", f"refs/tags/{tag}")
    if not out:
        raise Unknown(f"no tag {tag}")
    return int(out)


# ------------------------------------------------------------------ the decisions

def prepare_due(repo, main, open_release_prs, green):
    """(due, reason). `main`: the ref of main; `open_release_prs`: the open PRs from release/
    branches, as [(number, branch)]; `green`: () -> (ok, why)."""
    tags = [t for t in release_tags(repo)
            if subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", t, main]).returncode == 0]
    if not tags:
        return False, "no release tag on main yet: the first release is cut by hand"
    newest = tags[-1]
    new = git(repo, "rev-list", "--count", f"{newest}..{main}")
    if int(new) == 0:
        return False, f"nothing merged since {newest}"
    if open_release_prs:
        n, branch = open_release_prs[0]
        return False, f"release PR #{n} ({branch}) is open: it lands first"
    ok, why = green()
    if not ok:
        return False, f"main's CI isn't green: {why}"
    return True, f"{new} commit(s) on main since {newest}, and main is green"


def promote_due(repo, days, now, release_of, green):
    """(due, reason, rc). `release_of(tag)`: its GitHub Release as gh's JSON
    ({"name", "isDraft", "isPrerelease"}), or None when it has none."""
    tags = release_tags(repo)
    rcs = [t for t in tags if ANY_TAG.match(t).group(4)]
    if not rcs:
        return False, "no release candidate", ""
    rc = rcs[-1]
    stable = rc.split("-rc")[0]
    if stable in tags:
        return False, f"{rc} is promoted already ({stable})", rc
    if key(tags[-1]) > key(rc):
        return False, f"{tags[-1]} is newer than {rc}", rc
    age = (now - tag_time(repo, rc)) / DAY
    if age < days:
        return False, f"{rc} is {age:.1f} days old; it is promoted after {days:g}", rc
    rel = release_of(rc)
    if rel is None or rel.get("isDraft"):
        return False, f"{rc} has no published GitHub Release: was it released?", rc
    if "withdrawn" in (rel.get("name") or "").lower():
        return False, f"{rc} was withdrawn ({rel.get('name')})", rc
    ok, why = green()
    if not ok:
        return False, f"main's CI isn't green: {why}", rc
    return True, f"{rc} has been out {age:.1f} days with no newer candidate, and main is green", rc


# ------------------------------------------------------------------ GitHub

# What gh prints, read the way gh defines it. gh 2.45's binary carries both messages used here
# ("release not found", "Unknown JSON field: %q"); its manual lists the fields
# (cli.github.com/manual/gh_pr_list and gh_release_view, "JSON Fields", read 2026-12-23).
PR_FIELDS = "number,headRefName"
RELEASE_FIELDS = "name,isDraft,isPrerelease"


def release_prs_from(text):
    """`gh pr list --json number,headRefName`'s output (a JSON array of objects with exactly
    those fields) -> [(number, branch)] of the release/ branches. Anything else is Unknown."""
    try:
        prs = json.loads(text)
    except ValueError as e:
        raise Unknown(f"gh pr list printed no JSON: {e}")
    if not isinstance(prs, list):
        raise Unknown("gh pr list printed no list")
    out = []
    for p in prs:
        if not isinstance(p, dict) or set(p) != set(PR_FIELDS.split(",")) \
                or not isinstance(p["number"], int) or not isinstance(p["headRefName"], str):
            raise Unknown(f"gh pr list: not a {PR_FIELDS} entry: {p!r}")
        if p["headRefName"].startswith("release/"):
            out.append((p["number"], p["headRefName"]))
    return out


def release_from(code, stdout, stderr, tag):
    """`gh release view TAG --json name,isDraft,isPrerelease`'s answer -> its object, or None
    when gh says the release doesn't exist (exit 1, "release not found")."""
    if code != 0:
        if "release not found" in stderr.lower():
            return None
        raise Unknown(f"gh release view {tag}: {stderr.strip()[-400:]}")
    try:
        rel = json.loads(stdout)
    except ValueError as e:
        raise Unknown(f"gh release view {tag} printed no JSON: {e}")
    if not isinstance(rel, dict) or set(rel) != set(RELEASE_FIELDS.split(",")) \
            or not isinstance(rel["name"], str) or not isinstance(rel["isDraft"], bool):
        raise Unknown(f"gh release view {tag}: not a {RELEASE_FIELDS} object: {rel!r}")
    return rel


def open_release_prs():
    r = subprocess.run(["gh", "pr", "list", "-R", REPO, "--state", "open", "--limit", "100",
                        "--json", PR_FIELDS], capture_output=True, text=True)
    if r.returncode != 0:
        raise Unknown(f"gh pr list: {r.stderr.strip()[-400:]}")
    return release_prs_from(r.stdout)


def github_release(tag):
    r = subprocess.run(["gh", "release", "view", tag, "-R", REPO, "--json", RELEASE_FIELDS],
                       capture_output=True, text=True)
    return release_from(r.returncode, r.stdout, r.stderr, tag)


def ci_green():
    r = subprocess.run([sys.executable, os.path.join(HERE, "release.py"), "ci-green", "--repo", REPO],
                       capture_output=True, text=True)
    sys.stderr.write(r.stderr)
    if r.returncode == 0:
        return True, ""
    last = [line for line in r.stderr.splitlines() if line.startswith("release: ")]
    return False, (last[-1][len("release: "):] if last else f"release.py ci-green exited {r.returncode}")


# ------------------------------------------------------------------ output

def report(what, due, reason, output=None, summary=None, extra=None):
    line = f"{what}: {'due' if due else 'not due'}: {reason}"
    print(f"release: {line}")
    if output:
        with open(output, "a") as f:
            f.write(f"due={'yes' if due else 'no'}\n")
            f.write("reason=" + reason.replace("\n", " ") + "\n")
            for k, v in (extra or {}).items():
                f.write(f"{k}={v}\n")
    if summary:
        with open(summary, "a") as f:
            head = "A release is due" if due else "No release today"
            f.write(f"## {head} ({what}, scheduled)\n\n{reason}.\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("what", choices=["prepare", "promote"])
    p.add_argument("--days", default=str(DEFAULT_DAYS),
                   help="promote: how many days an rc is out first (empty: the default, 3)")
    p.add_argument("--output")
    p.add_argument("--summary")
    p.add_argument("--repo", default=ROOT)
    p.add_argument("--main", default="origin/main")
    p.add_argument("--no-ci", action="store_true")
    a = p.parse_args(argv)
    green = (lambda: (True, "")) if a.no_ci else ci_green
    try:
        if a.what == "prepare":
            due, reason = prepare_due(a.repo, a.main, open_release_prs(), green)
            report("prepare", due, reason, a.output, a.summary)
        else:
            days = float(a.days) if a.days.strip() else DEFAULT_DAYS
            if days < 0:
                raise Unknown(f"--days must be 0 or more, not {a.days}")
            due, reason, rc = promote_due(a.repo, days, time.time(), github_release, green)
            report("promote", due, reason, a.output, a.summary, {"rc": rc if due else ""})
    except (Unknown, ValueError) as e:
        print(f"release: {a.what}: can't tell whether a release is due: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
