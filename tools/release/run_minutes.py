#!/usr/bin/env python3
"""Billed minutes of one finished workflow run, one row a job attempt (docs/ci-runners.md).

    python3 tools/release/run_minutes.py DIR      print the table for the run recorded in DIR

DIR holds three answers of GitHub's REST API for one run, saved as they came (or trimmed to
the fields read here):

    run.json      GET /repos/{owner}/{repo}/actions/runs/{run_id}
    jobs.json     GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs?filter=all&per_page=100
    timing.json   GET /repos/{owner}/{repo}/actions/runs/{run_id}/timing

`filter=all` lists every attempt's jobs, not only the latest attempt's. The timing answer is
GitHub's own billing record for the run: `billable.<OS>.job_runs` gives each billed job's id and
its billable time in milliseconds. A job missing from it is not billed by GitHub; it is shown as
"unreported", never as 0, because the runner it used (a paid provider's, or a self-hosted one)
may bill elsewhere, in records this script does not read. Nothing is estimated from wall time.

GitHub bills a job in whole minutes, rounded up; the table shows that and the milliseconds.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import sys

UNREPORTED = "unreported"


class Refused(ValueError):
    """The recorded answers do not describe one finished run, whole."""


def load(folder):
    def read(name):
        with open(os.path.join(folder, name), encoding="utf-8") as handle:
            return json.load(handle)

    return read("run.json"), read("jobs.json"), read("timing.json")


def billed(timing):
    """{job id: billable ms} from a timing answer; refuses one without a `billable` object."""
    if not isinstance(timing.get("billable"), dict):
        raise Refused("timing.json has no billable object: not a run timing answer")
    found = {}
    for os_name, entry in timing["billable"].items():
        for job in entry.get("job_runs", []):
            if job["job_id"] in found:
                raise Refused(f"job {job['job_id']} is billed twice in timing.json ({os_name})")
            found[job["job_id"]] = job["duration_ms"]
    return found


def minutes(start, end):
    parse = lambda s: datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    return (parse(end) - parse(start)).total_seconds() / 60


def rows(run, jobs, timing):
    """One (attempt, job, job id, runner, wall minutes, billed ms or None) a job attempt."""
    if run.get("status") != "completed":
        raise Refused(f"run {run.get('id')} is {run.get('status')!r}, not completed")
    listed = jobs.get("jobs", [])
    if jobs.get("total_count") != len(listed):
        raise Refused(f"jobs.json lists {len(listed)} of {jobs.get('total_count')} jobs: fetch every page")
    ms = billed(timing)
    ids = set()
    out = []
    for job in listed:
        if job["run_id"] != run["id"]:
            raise Refused(f"job {job['id']} belongs to run {job['run_id']}, not {run['id']}")
        if job["status"] != "completed":
            raise Refused(f"job {job['id']} is {job['status']!r}, not completed")
        ids.add(job["id"])
        wall = minutes(job["started_at"], job["completed_at"]) if job.get("started_at") and job.get("completed_at") else None
        out.append((job["run_attempt"], job["name"], job["id"], ", ".join(job.get("labels") or []), wall, ms.get(job["id"])))
    stray = sorted(set(ms) - ids)
    if stray:
        raise Refused(f"timing.json bills jobs jobs.json does not list: {stray}")
    return sorted(out, key=lambda r: (r[0], r[1], r[2]))


def table(run, jobs, timing):
    lines = [
        f"Run {run['id']} (`{run['name']}`, {run['event']}, {run['run_attempt']} attempts, {run['conclusion']}):",
        "",
        "| Attempt | Job | Job id | Runner label | Wall minutes | Billed minutes | Billable ms |",
        "|---|---|---|---|---|---|---|",
    ]
    for attempt, name, job_id, label, wall, ms in rows(run, jobs, timing):
        wall_text = f"{wall:.1f}" if wall is not None else "none"
        if ms is None:
            billed_text, ms_text = UNREPORTED, "not in GitHub's record"
        else:
            billed_text, ms_text = str(math.ceil(ms / 60000)), str(ms)
        lines.append(f"| {attempt} | `{name}` | {job_id} | `{label}` | {wall_text} | {billed_text} | {ms_text} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", help="the folder with run.json, jobs.json and timing.json")
    args = parser.parse_args(argv)
    try:
        sys.stdout.write(table(*load(args.folder)))
    except Refused as error:
        print(f"run_minutes: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
