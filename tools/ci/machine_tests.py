#!/usr/bin/env python3
"""Waits for the tests that need a machine of their own, before anything is published (docs/ci-runners.md, "Before a publish").

    python3 tools/ci/machine_tests.py        in packages.yml, on main or a release's tag

On our own git server these run after the change has landed, at GitHub. A publish carries everything on main that isn't
published yet, not only its own commit's change. So for each workflow in TESTS the newest run on main counts, at this commit or
before it: a landing that starts none of them can't publish what an earlier one broke.

Exit 0: they passed. Exit 1: one failed, or had no result after WAIT minutes. The run is then a failure and `main watch` says so:
a job that GitHub stops at its own time limit is only "cancelled", which nobody hears of. So this gives up first.

Standard library only.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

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


def look(file, names, commit, ask=api, older=behind):
    """(`passed`, `waiting` or `failed`, about it) for one workflow's jobs."""
    runs = ask(f"actions/workflows/{file}/runs?branch=main&event=push&per_page=100")
    if runs is None:
        return "waiting", f"{file}: GitHub gave no answer"
    run = next((r for r in runs["workflow_runs"] if older(r["head_sha"], commit)), None)
    if run is None:
        return "passed", f"{file}: never ran on main"
    where = f"{file} on {run['head_sha'][:7]} ({run['html_url']})"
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
    # A release's tag comes long after its commit's runs. A push to main starts them together with this one.
    sys.exit(wait(os.environ["GITHUB_SHA"], start=START if os.environ.get("GITHUB_REF") == "refs/heads/main" else 0))
