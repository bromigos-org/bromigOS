#!/usr/bin/env python3
"""CI ok: one check that says every workflow this change should have started did start, finished and passed.

The test workflows here are filtered by path, so no one of them runs every time, and a missing one looks like one
that wasn't needed. This reads the workflow files of the tested commit and the files it changed, works out by
GitHub's own rules which ones had to start (docs/ci-ok.md), and waits for each. It fails, naming the workflow, when
one never started within START_MINUTES, is switched off in GitHub, was skipped or cancelled, or didn't pass, and when
it can't tell.

  ci_ok.py            in Actions (GITHUB_* and GH_TOKEN; read access to contents and actions)
  ci_ok.py --list EVENT BRANCH FILE...    what such a change must start, from the files here
"""
import fnmatch
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

import yaml

SELF = ".github/workflows/ci-ok.yml"
EVENTS = ("pull_request", "push", "merge_group")
START_MINUTES = 10        # a workflow with no run this long after the first look never started
WAIT_MINUTES = 100        # the job's own limit is a little more
EVERY_SECONDS = 60
PR_TYPES = {"opened", "synchronize", "reopened"}


class Unreadable(Exception):
    """A workflow, a pattern or an answer this can't judge: never a pass."""


def pattern(glob):
    """GitHub's filter pattern as a regular expression: `*` stops at `/`, `**` doesn't, `?` and `+` count the
    character before them, `[]` is a set."""
    out, i = "", 0
    while i < len(glob):
        c = glob[i]
        if glob.startswith("**/", i) and (i == 0 or glob[i - 1] == "/"):
            out, i = out + "(?:.*/)?", i + 3
            continue
        if glob.startswith("**", i):
            out, i = out + ".*", i + 2
            continue
        if c == "*":
            out += "[^/]*"
        elif c in "?+" and out:
            out += c
        elif c == "[":
            end = glob.find("]", i)
            if end < 0 or not re.fullmatch(r"[A-Za-z0-9-]+", glob[i + 1:end]):
                raise Unreadable(f"the pattern {glob}")
            out, i = out + glob[i:end + 1], end + 1
            continue
        elif c == "\\" and i + 1 < len(glob):
            out, i = out + re.escape(glob[i + 1]), i + 2
            continue
        else:
            out += re.escape(c)
        i += 1
    try:
        return re.compile(out)
    except re.error as error:
        raise Unreadable(f"the pattern {glob}") from error


def chosen(patterns, text):
    """Does the list choose it: the last pattern that matches decides, and `!` takes out."""
    hit = False
    for p in patterns:
        if pattern(p.removeprefix("!")).fullmatch(text):
            hit = not p.startswith("!")
    return hit


def names(filters, key):
    value = filters.get(key)
    value = [value] if isinstance(value, str) else value
    if value is not None and not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
        raise Unreadable(f"`{key}`")
    return value


def starts(text, event, branch, files):
    """Must this event, on this branch (a pull request's base), with these files, start the workflow?"""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise Unreadable("it isn't YAML") from error
    on = data.get("on", data.get(True)) if isinstance(data, dict) else None       # YAML 1.1 reads a bare `on` as true
    if isinstance(on, (str, list)):
        return event in ([on] if isinstance(on, str) else on)
    if not isinstance(on, dict):
        raise Unreadable("it has no `on`")
    if event not in on:
        return False
    f = on[event] or {}
    if not isinstance(f, dict):
        raise Unreadable(f"`{event}`")
    if event == "pull_request" and "types" in f and not PR_TYPES & set(names(f, "types") or ()):
        return False
    take, leave = names(f, "branches"), names(f, "branches-ignore")
    if event == "push" and take is None and leave is None and ("tags" in f or "tags-ignore" in f):
        return False
    if (take is not None and not chosen(take, branch)) or (leave is not None and chosen(leave, branch)):
        return False
    take, leave = names(f, "paths"), names(f, "paths-ignore")
    if event == "merge_group" or (take is None and leave is None):
        return True
    return any(chosen(take, n) if take is not None else not chosen(leave, n) for n in files)


def expected(workflows, event, branch, files):
    """The paths among {path: text} that must start, this check itself left out."""
    out = set()
    for path, text in workflows.items():
        try:
            if path != SELF and starts(text, event, branch, files):
                out.add(path)
        except Unreadable as error:
            raise Unreadable(f"{path}: {error}") from error
    return out


def judge(want, runs, off, waited):
    """(what is still awaited, what is wrong), in words, from the newest run of each workflow. `runs`: the commit's
    runs of this event; `off`: the workflows switched off in GitHub; `waited`: minutes since the first look."""
    newest = {}
    for run in runs:
        path = str(run.get("path") or "").split("@")[0]
        if path not in newest or (run.get("run_number") or 0, run.get("id") or 0) > (newest[path].get("run_number") or 0, newest[path].get("id") or 0):
            newest[path] = run
    waits, bad = [], []
    for path in sorted(want):
        name, run = path.rsplit("/", 1)[-1], newest.get(path)
        if run is None:
            if path in off:
                bad.append(f"{name} is switched off in GitHub")
            elif waited >= START_MINUTES:
                bad.append(f"{name} never started")
            else:
                waits.append(f"{name} hasn't started")
        elif run.get("status") != "completed":
            waits.append(f"{name} is {run.get('status') or 'unknown'}")
        elif run.get("conclusion") != "success":
            bad.append(f"{name}: {run.get('conclusion') or 'no result'}")
    return waits, bad


def api(path):
    """One GET to GitHub, every page of it: the list under its one list key."""
    out, page = [], 1
    while True:
        url = f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{os.environ['GITHUB_REPOSITORY']}/{path}&per_page=100&page={page}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as answer:
            data = json.load(answer)
        rows = next((v for v in data.values() if isinstance(v, list)), None)
        if rows is None or "total_count" not in data:
            raise Unreadable(f"GitHub's answer to {path.split('?')[0]}")
        out += rows
        if not rows or len(out) >= data["total_count"]:
            return out
        page += 1


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def here(root="."):
    return {str(p.relative_to(root)): p.read_text() for p in sorted(pathlib.Path(root, ".github/workflows").iterdir())
            if any(fnmatch.fnmatch(p.name, g) for g in ("*.yml", "*.yaml"))}


def main():
    if sys.argv[1:2] == ["--list"]:
        print("\n".join(sorted(expected(here(), sys.argv[2], sys.argv[3], sys.argv[4:]))))
        return 0
    event = os.environ["GITHUB_EVENT_NAME"]
    if event not in EVENTS:
        print(f"{event}: nothing to wait for")
        return 0
    sha, branch = os.environ["CI_OK_SHA"], os.environ["CI_OK_BRANCH"]
    # The checked-out commit is the change on its base: its first parent is what it is compared with, as GitHub does.
    files = git("diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD").split("\0")[:-1]
    want = expected(here(), event, branch, files)
    print(f"{len(files)} files changed; these must run:", *(f"  {p}" for p in sorted(want)), sep="\n", flush=True)
    began, said, failed = time.monotonic(), None, 0
    while True:
        waited = (time.monotonic() - began) / 60
        try:
            off = {w["path"] for w in api("actions/workflows?") if w.get("state") != "active"}
            waits, bad = judge(want, api(f"actions/runs?head_sha={sha}&event={event}"), off, waited)
            failed = 0
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            failed += 1
            waits, bad = [f"GitHub didn't answer ({type(error).__name__})"], []
            if failed >= 10:
                bad = waits
        if bad:
            for line in bad:
                print(f"::error::CI ok: {line}")
            return 1
        if not waits:
            print(f"every one of the {len(want)} ran and passed")
            return 0
        if waits != said:
            print(f"{waited:.0f} min: " + "; ".join(waits), flush=True)
            said = waits
        if waited >= WAIT_MINUTES:
            print("::error::CI ok: still waiting after " + f"{WAIT_MINUTES} minutes: " + "; ".join(waits))
            return 1
        time.sleep(EVERY_SECONDS)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Unreadable as error:
        print(f"::error::CI ok can't tell which workflows this change starts: {error}")
        sys.exit(1)
