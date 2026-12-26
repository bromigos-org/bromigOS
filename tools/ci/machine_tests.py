#!/usr/bin/env python3
"""Waits for the tests that need a machine of their own, before anything is published (docs/ci-runners.md, "Before a publish").

    python3 tools/ci/machine_tests.py        in packages.yml, on main or a release's tag

On our own git server these run after the change has landed, at GitHub. A publish carries everything on main that isn't
published yet, not only its own commit's change. So for each workflow in TESTS the newest run on main counts, at this commit or
before it: a landing that starts none of them can't publish what an earlier one broke. GitHub loses a start now and then. So on
main, a file changed since that run which should have started another one is no pass.

Exit 0: they passed. Exit 1: one failed, or had no result after WAIT minutes. The run is then a failure and `main watch` says so:
a job that GitHub stops at its own time limit is only "cancelled", which nobody hears of. So this gives up first.

Standard library only.
"""
import functools
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / ".forgejo"))
import which  # noqa: E402

# {workflow: the jobs in it}. tools/ci/test_machine_tests.py holds it equal to what forge_checks.py calls a machine's job. The two
# images' tests aren't here: board-image.yml and mcp-image.yml run them themselves before they push.
TESTS = {
    "board-tests.yml": ("Board on a Server (systemd)",),
    "ghosts-tests.yml": ("Builders on a real systemd user manager", "Website sign-in in a real browser"),
    "homelab-tests.yml": ("Apps on a Server (Podman)", "App databases on a Server (Podman)"),
}
WAIT = 100 * 60         # the longest of them may take 60 minutes there. packages.yml gives this job 120
START = 60              # a push's other runs are there within seconds of this one
LOOK = 30
SURE = 5 * 60           # a job that lost its machine is started once more by itself (rerun-stopped.yml): red counts when it stays


def api(path):
    """GitHub's answer, or None when there is none just now."""
    request = urllib.request.Request(f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com')}/repos/{os.environ['GITHUB_REPOSITORY']}/{path}", headers={
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.load(answer)
    except (urllib.error.URLError, OSError, ValueError) as error:
        print(f"GitHub gave no answer: {error}", flush=True)
        return None


def behind(sha, commit):
    """Is `sha` this commit, or one before it?"""
    return sha == commit or subprocess.run(["git", "merge-base", "--is-ancestor", sha, commit], capture_output=True).returncode == 0


def paths(file):
    """What a push must touch to start this workflow."""
    push = re.search(r"(?m)^  push:\n((?:    .*\n)+)", (REPO / ".github/workflows" / file).read_text())[1]
    return re.findall(r'(?m)^      - "(.+)"$', push)


def lost(file, since, commit):
    """A file changed after `since` that should have started this workflow, or None."""
    changed = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", since, commit], capture_output=True, text=True, check=True).stdout.split("\0")
    return next((name for name in changed if name and which.chosen(paths(file), name)), None)


def look(file, names, commit, ask=api, older=behind, missed=lost):
    """(`passed`, `waiting` or `failed`, about it) for one workflow's jobs."""
    runs = ask(f"actions/workflows/{file}/runs?branch=main&per_page=100")      # one started by hand counts too: it is the way to mend a lost start
    if runs is None:
        return "waiting", f"{file}: GitHub gave no answer"
    run = next((r for r in runs["workflow_runs"] if older(r["head_sha"], commit)), None)
    if run is None:
        return "passed", f"{file}: never ran on main"
    where = f"{file} on {run['head_sha'][:7]} ({run['html_url']})"
    name = missed(file, run["head_sha"], commit)
    if name:
        return "failed", f"{file} has not started for {name}, which changed after its last run, {where}. Start it by hand on main"
    jobs = ask(f"actions/runs/{run['id']}/jobs?per_page=100")
    if jobs is None:
        return "waiting", f"{where}: GitHub gave no answer"
    found = {job["name"]: job for job in jobs["jobs"]}
    ended = {name: found[name]["conclusion"] if name in found and found[name]["status"] == "completed" else None for name in names}
    red = [f"{name}: {how}" for name, how in ended.items() if how not in (None, "success")]
    left = [name for name, how in ended.items() if how is None]
    if not red and not left:
        return "passed", where
    about = f"{where}: {', '.join([*red, *(f'{name}: no result' for name in left)])}"
    return ("failed" if run["status"] == "completed" else "waiting"), about      # a job isn't started again before its run has ended


def wait(commit, see=look, clock=time.monotonic, sleep=time.sleep, start=START):
    begun, said, red = clock(), {}, {}
    sleep(start)
    while True:
        now = {file: see(file, names, commit) for file, names in TESTS.items()}
        for file, (state, about) in now.items():
            if said.get(file) != (state, about):
                print(f"{state}: {about}", flush=True)
            if state != "failed":
                red.pop(file, None)
            elif red.setdefault(file, clock()) + SURE <= clock():
                print(f"::error::Nothing is published: {about}. Mend it, or run that job again, then run this workflow again", flush=True)
                return 1
        said = now
        if all(state == "passed" for state, _ in now.values()):
            return 0
        if clock() - begun >= WAIT:
            print(f"::error::Nothing is published: no result after {WAIT // 60} minutes. " + "; ".join(about for state, about in now.values() if state != "passed"), flush=True)
            return 1
        sleep(LOOK)


if __name__ == "__main__":
    # A push to main starts them together with this one. A release's tag comes long after its commit's runs. It may be on a
    # commit beside main, where none of them ever starts, so a lost start isn't asked about there.
    main = os.environ.get("GITHUB_REF") == "refs/heads/main"
    sys.exit(wait(os.environ["GITHUB_SHA"], see=look if main else functools.partial(look, missed=lambda *_: None), start=START if main else 0))
