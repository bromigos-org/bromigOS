#!/usr/bin/env python3
"""Re-run a job whose lab runner was stopped under it (once), or that GitHub never
handed to one of its own runners (until one takes it, a few hours at most).

The lab lets ghost work take a full node's room from CI runners (preemption),
and a node can go down: the job then fails with "The runner has received a
shutdown signal" or "lost communication with the server". GitHub writes those
as an error line only when the runner process itself was stopped. rerun-stopped.yml
runs this when a run ends red.

The rules, all of them:
  - the job failed (or was cancelled) on a lab runner: an ARC runner pod,
    `<scale set>-<5>-runner-<5>` (GitHub's own runners are never named so);
  - one of those two lines is the runner's own error line in the job's log
    (`##[error]The runner has received a shutdown signal...`; GitHub writes
    it only when the runner process itself was stopped, never for a test or
    build failure; the annotations often show only "The operation was
    canceled."), or one of its annotations;
  - it is the job's first attempt: a job re-run once and stopped again is a
    person's question, never a loop;
  - the run came from this repository, not a fork.
Or, the second case: a job that got no runner at all (no runner name) and whose
annotation is GitHub's own "The job was not acquired by Runner of type hosted even
after multiple attempts": its hosted pool had no room (2026-12-21 and 12-22: mcp
standalone's macos-latest leg twice, "Due to capacity constraints, jobs targeting
macOS arm64 runners may experience longer queue times"), so no code of ours ran.
It is asked for again up to its UNACQUIRED_ATTEMPTS-th attempt: GitHub gives up after about
15 minutes, and a second one often found no Mac either (2026-12-28: four in a row, no
candidate that morning). Not once a newer run of the workflow is there for the branch: that
one counts, and an older one asking again could push it out of the line. A job that a runner took and that failed is never re-run.
One such job per call (GitHub reruns one part of a run at a time; its
dependents, such as "CI ok", re-run with it); the next red end of the run
brings the next. But when every red job of the run is one no runner took, all of them
re-run together: GitHub carries the others into the new attempt as cancelled, without the
annotation this reads, so they would never be asked for again (2026-12-28).
Never a job that failed for any other reason. One plain note on the pull
request for each re-run.

Standard library only. Environment: GH_TOKEN (actions: write, pull-requests:
write), GITHUB_API_URL, GITHUB_REPOSITORY, GITHUB_EVENT_PATH.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

RUNNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*-[a-z0-9]{5}-runner-[a-z0-9]{5}$")
STOPPED = ("The runner has received a shutdown signal", "lost communication with the server")
# GitHub's annotation on a job none of its hosted runners took: nothing of ours ran
UNACQUIRED = "was not acquired by Runner of type hosted"
# How often such a job is tried in all, about 15 minutes each: six hours. On 2026-12-28 the 17th
# attempt was the first to pass, after more than three hours of asking (GitHub allows 50 re-runs)
UNACQUIRED_ATTEMPTS = 24
# The runner's own error line in a job's log (a test printing the words has no such prefix).
LOG_LINE = re.compile(r"^(?:\S+Z )?##\[error\](.*(?:The runner has received a shutdown signal|lost communication with the server).*)$", re.M)
LOG_TAIL = 64 * 1024


class _NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """A job's log is a redirect to storage that must not get our token."""


def _request(method: str, path: str, body=None) -> bytes:
    request = urllib.request.Request(os.environ.get("GITHUB_API_URL", "https://api.github.com") + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                                              "Content-Type": "application/json"})
    request.add_unredirected_header("Authorization", f"Bearer {os.environ['GH_TOKEN']}")
    with urllib.request.build_opener(_NoAuthOnRedirect).open(request, timeout=60) as answer:
        return answer.read()


def call(method: str, path: str, body=None):
    text = _request(method, path, body)
    return json.loads(text) if text else None


def log_tail(repo: str, job_id: int) -> str:
    return _request("GET", f"/repos/{repo}/actions/jobs/{job_id}/logs")[-LOG_TAIL:].decode("utf-8", "replace")


def _read(what: str, fetch, default):
    """A read that can't be made (a permission, a log or a job that's gone)
    is no signal, said as a warning: this helper never fails a run over it."""
    try:
        return fetch()
    except (OSError, ValueError) as error:
        print(f"::warning::could not read {what}: {error}")
        return default


def stopped_line(job_id: int, annotations_of, log_of) -> str:
    """The line that says the runner was stopped, or ''. The job's log first
    (the runner's own error line); its annotations only when the log has none."""
    found = LOG_LINE.search(_read(f"the log of job {job_id}", lambda: log_of(job_id), "") or "")
    if found:
        return found.group(1).strip()[:200]
    annotations = _read(f"the annotations of job {job_id}", lambda: annotations_of(job_id), []) or []
    return next((str(a.get("message") or "")[:200] for a in annotations if isinstance(a, dict)
                 and any(line in str(a.get("message") or "") for line in STOPPED)), "")


def unacquired_line(job_id: int, annotations_of) -> str:
    """GitHub's annotation that no hosted runner took the job, or ''."""
    annotations = _read(f"the annotations of job {job_id}", lambda: annotations_of(job_id), []) or []
    return next((str(a.get("message") or "")[:200] for a in annotations if isinstance(a, dict)
                 and UNACQUIRED in str(a.get("message") or "")), "")


def pick(jobs: list, annotations_of, log_of) -> tuple[dict, str] | None:
    """The first job to re-run, with the line that says its runner was
    stopped or that no runner took it, or None."""
    for job in jobs:
        # a job whose attempt GitHub doesn't give is never re-run
        attempt = job.get("run_attempt")
        if job.get("conclusion") not in ("failure", "cancelled") or type(attempt) is not int or attempt < 1:
            continue
        if RUNNER.match(job.get("runner_name") or ""):
            if attempt != 1:
                continue
            line = stopped_line(job["id"], annotations_of, log_of)
        elif not (job.get("runner_name") or "").strip():
            if attempt >= UNACQUIRED_ATTEMPTS:
                continue
            line = unacquired_line(job["id"], annotations_of)
        else:
            continue
        if line:
            return job, line
    return None


def none_ran(jobs: list, annotations_of) -> list:
    """The run's red jobs when no runner took any of them, else []."""
    red = [job for job in jobs if job.get("conclusion") not in ("success", "skipped", "neutral", None)]
    return red if all(not (job.get("runner_name") or "").strip() and unacquired_line(job["id"], annotations_of) for job in red) else []


def replaced(repo: str, run: dict) -> bool:
    """Whether the branch has a newer run of the same workflow and event. Unreadable: no."""
    query = urllib.parse.urlencode({"branch": run.get("head_branch") or "", "event": run.get("event") or "", "per_page": 1})
    runs = (_read(f"newer runs than {run['id']}", lambda: call("GET", f"/repos/{repo}/actions/workflows/{run.get('workflow_id')}/runs?{query}"), {})
            or {}).get("workflow_runs") or []
    return any(int(r["id"]) > int(run["id"]) for r in runs)


def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as handle:
        run = json.load(handle)["workflow_run"]
    if ((run.get("head_repository") or {}).get("full_name") or "").lower() != repo.lower():
        print("A fork's run: not re-run.")
        return 0
    jobs = (_read(f"the jobs of run {run['id']}", lambda: call("GET", f"/repos/{repo}/actions/runs/{run['id']}/jobs?filter=latest&per_page=100"), {})
            or {}).get("jobs") or []
    def annotations_of(job_id):
        return call("GET", f"/repos/{repo}/check-runs/{job_id}/annotations?per_page=50") or []

    chosen = pick(jobs, annotations_of, lambda job_id: log_tail(repo, job_id))
    if chosen is None:
        print(f"{run.get('name')} run {run['id']}: no job to re-run (none lost its runner or went without one, or each was tried often enough).")
        return 0
    job, line = chosen
    unacquired = not (job.get("runner_name") or "").strip()
    if unacquired and replaced(repo, run):
        print(f"{run.get('name')} run {run['id']}: no runner took {job.get('name')}, but the branch has a newer run, which counts instead.")
        return 0
    waiting = none_ran(jobs, annotations_of) if unacquired else []
    names = ", ".join(str(j.get("name")) for j in waiting) if len(waiting) > 1 else str(job.get("name"))
    try:
        call("POST", f"/repos/{repo}/actions/runs/{run['id']}/rerun-failed-jobs" if len(waiting) > 1
             else f"/repos/{repo}/actions/jobs/{job['id']}/rerun")
    except OSError as error:
        # the run is already re-running, or it went: a warning, never a red run
        print(f"::warning::could not re-run {names} of run {run['id']}: {error}")
        return 0
    print(f"Re-ran {names} of run {run['id']}: "
          + (f"no runner took it: \"{line}\"." if unacquired else f"its runner {job.get('runner_name')} said \"{line}\"."))
    often = f"It is tried {UNACQUIRED_ATTEMPTS} times at most" if unacquired else "It is re-run once"
    why = ("GitHub had no runner of that kind free, so it never started" if unacquired
           else "a lab runner was taken for ghost work, so the job stopped")
    for pull in (run.get("pull_requests") or [])[:1]:
        _read(f"a note on pull request #{pull.get('number')}", lambda: call("POST", f"/repos/{repo}/issues/{int(pull['number'])}/comments",
              {"body": f"Re-ran `{names}`: {why}; the code did not fail it. {often}."}), None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
