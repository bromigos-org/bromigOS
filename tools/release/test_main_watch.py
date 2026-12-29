"""main-watch.yml says when a workflow's latest result on main is a failure, also when newer runs
have no result (skipped) or were of another kind. Runs the step itself with a `gh` that answers
from a list of runs.

Run: python3 -m unittest discover -s tools/release -v
"""
import json
import os
import subprocess
import tempfile
import time
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GH = r"""#!/usr/bin/env python3
import base64, json, os, subprocess, sys
from urllib.parse import parse_qs, urlsplit
args = sys.argv[1:]
with open(os.environ["SAID"], "a") as f:
    f.write(json.dumps(args) + "\n")
if os.environ["FAILS"] and any(os.environ["FAILS"] in a for a in args):
    sys.exit(os.environ["WITH"])
if args[0] != "api":
    print({"list": os.environ["OPEN"], "view": os.environ["BODY"]}.get(args[1], ""))
    sys.exit(0)
url = urlsplit(next(a for a in args[1:] if a.startswith("repos/")))
query = {k: v[0] for k, v in parse_qs(url.query).items()}
if url.path.endswith("/runs"):
    runs = json.loads(os.environ["RUNS"])
    status = query.get("status")
    runs = [r for r in runs if ("event" not in query or r["event"] == query["event"]) and (status in (None, "completed") and (r["conclusion"] or not status) or r["conclusion"] == status)]
    answer = {"workflow_runs": runs[:int(query["per_page"])]}
elif url.path.endswith("/jobs"):
    answer = {"jobs": json.loads(os.environ["JOBS"])}
elif url.path.endswith("/workflows"):
    answer = {"workflows": [{"id": 1, "name": "iso", "path": ".github/workflows/iso.yml", "state": "active"}]}
elif "/contents/" in url.path:
    answer = {"content": base64.b64encode(os.environ["FILE"].encode()).decode()}
else:
    answer = {"default_branch": "main"}
done = subprocess.run(["jq", "-r", args[args.index("-q") + 1]], input=json.dumps(answer), text=True)
sys.exit(done.returncode)
"""


def run(event, conclusion, day, id=0):
    return {"event": event, "id": id or day, "conclusion": conclusion, "created_at": f"2026-12-{day:02}T10:00:00Z", "html_url": f"https://example.invalid/{event}/{day}"}


class MainWatch(unittest.TestCase):
    def watch(self, *runs, fails="", why="gh: Server Error (HTTP 502)", ends=0, issue="", body="", jobs=(),
              file='on:\n  schedule:\n    - cron: "23 10 * * 1"\n  push:\n'):
        """The workflow's step over these runs, newest first: the body of the issue it opens, or ''.
        `fails`: the call that fails, by a part of its address, with `why`; `ends`: how the step then ends."""
        with open(os.path.join(ROOT, ".github/workflows/main-watch.yml")) as f:
            step = yaml.safe_load(f)["jobs"]["watch"]["steps"][-1]
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "gh"), "w") as f:
                f.write(GH)
            os.chmod(os.path.join(d, "gh"), 0o755)
            said = os.path.join(d, "said")
            env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], REPO="o/r", SELF="main watch", SAID=said, RUNS=json.dumps(runs), JOBS=json.dumps(jobs), RUNNER_TEMP=d, FAILS=fails, WITH=why, OPEN=issue, BODY=body, FILE=file)
            done = subprocess.run(["bash", "-c", step["run"]], env=env, capture_output=True, text=True)
            self.assertEqual((done.returncode, "" if ends else done.stderr), (ends, ""), done.stderr)
            with open(said) as f:
                calls = [json.loads(line) for line in f]
        self.calls = calls
        made = [c for c in calls if c[:2] == ["issue", "create"]]
        return made[0][made[0].index("--body") + 1] if made else ""

    def test_the_weekly_iso_of_december_21(self):
        body = self.watch(*[run("workflow_run", "skipped", 22)] * 150, run("push", "success", 21), run("schedule", "failure", 20), run("schedule", "success", 13))
        self.assertIn("**iso**: its scheduled run failed 2026-12-20T10:00:00Z ([run](https://example.invalid/schedule/20))", body)

    def test_which_failure_it_names_and_when_none(self):
        skipped = [run("workflow_run", "skipped", 28)]
        for name, named, runs in (
                ("the newest failed", "push/22", [run("push", "failure", 22), run("push", "success", 21)]),
                ("the newest passed", None, [run("push", "success", 22), run("push", "failure", 21)]),
                ("a failed push under skipped ones", "push/22", [*skipped * 150, run("push", "failure", 22), run("push", "success", 21)]),
                ("a passed push under skipped ones", None, [*skipped * 150, run("push", "success", 22), run("push", "failure", 21)]),
                ("a timeout under skipped ones", "push/22", [*skipped, run("push", "timed_out", 22), run("push", "success", 21), run("push", "failure", 20)]),
                ("a schedule made good by hand", None, [run("workflow_dispatch", "success", 22), run("schedule", "failure", 21)]),
                ("a schedule made good by hand, under many pushes", None, [run("push", "success", 23)] * 150 + [run("workflow_dispatch", "success", 22), run("schedule", "failure", 21)]),
                ("a schedule under many pushes", "schedule/21", [run("push", "success", 23)] * 150 + [run("schedule", "failure", 21), run("workflow_dispatch", "success", 20)]),
                ("a schedule made good by itself", None, [run("schedule", "success", 22), run("schedule", "failure", 21)]),
                ("a skipped schedule over a failed one", "schedule/21", [run("push", "success", 23), run("schedule", "skipped", 22), run("schedule", "failure", 21)]),
                ("a failed push after a failed schedule", "push/23", [run("push", "failure", 23), run("schedule", "failure", 21)]),
                ("a cancelled run after a pass", None, [run("push", "cancelled", 22), run("push", "success", 21)]),
                ("a cancelled run after a failure", "push/21", [*skipped, run("push", "cancelled", 22), run("push", "failure", 21)]),
                ("a schedule made good by hand, under skipped runs and a push", None,
                 [*skipped * 150, run("push", "success", 23), run("workflow_dispatch", "success", 22), run("schedule", "failure", 21)]),
                ("a schedule that couldn't start, under many pushes", "schedule/21", [run("push", "success", 23)] * 150 + [run("schedule", "startup_failure", 21)]),
                ("a schedule that ran out of time, under many pushes", "schedule/21", [run("push", "success", 23)] * 150 + [run("schedule", "timed_out", 21)]),
                ("only skipped runs", None, skipped),
                ("none at all", None, [])):
            with self.subTest(name):
                body = self.watch(*runs)
                self.assertEqual(body.count("- **iso**"), int(named is not None), body)
                self.assertIn(f"https://example.invalid/{named})" if named else "", body)

    def test_a_push_that_never_got_a_machine_is_named_once_it_is_over(self):
        mac = [{"name": "Build it on a Mac", "conclusion": "cancelled", "runner_name": ""}, {"name": "Linux", "conclusion": "success", "runner_name": "GitHub Actions 1"}]
        gone, passed = run("push", "cancelled", 22), run("push", "success", 21)
        body = self.watch(gone, passed, jobs=mac)
        self.assertIn("**iso**: nothing tested it, no machine came for: Build it on a Mac; 2026-12-22T10:00:00Z ([run](https://example.invalid/push/22))", body)
        just_now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 600))
        for name, runs, jobs in (
                ("it is asked for again", [dict(gone, conclusion=None), passed], mac),
                ("a newer push waits or runs", [run("push", None, 23), gone, passed], mac),
                ("a newer push passed", [run("push", "success", 23), gone], mac),
                ("it ended ten minutes ago", [dict(gone, updated_at=just_now), passed], mac),
                ("somebody stopped it on its machine", [gone, passed], [dict(mac[0], runner_name="GitHub Actions 2")]),
                ("only a schedule was stopped", [run("schedule", "cancelled", 22), passed], mac)):
            with self.subTest(name):
                self.assertEqual(self.watch(*runs, jobs=jobs), "")
        self.assertIn("push/20", self.watch(gone, run("push", "failure", 20), jobs=mac), "a failure under it is still the failure")

    def test_a_failed_call_ends_the_run_and_leaves_the_issue(self):
        for call in ("/actions/workflows", "/contents/", "status=completed", "event=schedule", "status=success"):
            self.watch(*[run("push", "success", 22)] * 100, run("schedule", "failure", 20), fails=call, ends=1)
            self.assertFalse([c for c in self.calls if c[0] == "issue"], call)

    def test_an_open_issue_is_changed_only_when_it_says_something_else(self):
        runs = [run("push", "failure", 22)]
        body = self.watch(*runs)

        def did():
            return [c[1] for c in self.calls if c[0] == "issue"]
        self.watch(*runs, issue="7", body=body)
        self.assertEqual(did(), ["list", "view"])
        self.watch(*runs, issue="7", body="something else")
        self.assertEqual(did(), ["list", "view", "edit"])
        self.watch(*runs, issue="7", fails="view", ends=1)
        self.assertEqual(did(), ["list", "view"], "it could not be read: left as it is")
        self.watch(run("push", "success", 22), issue="7")
        self.assertEqual(did(), ["list", "close"])

    def test_two_runs_of_one_second_and_a_schedule_on_one_line(self):
        self.assertIn("push/22", self.watch(run("push", "success", 22, id=5), run("push", "failure", 22, id=6)))
        self.assertEqual(self.watch(run("push", "success", 22, id=6), run("push", "failure", 22, id=5)), "")
        self.assertIn("schedule/20", self.watch(run("push", "success", 22), run("schedule", "failure", 20), file='on: {schedule: [{cron: "0 0 * * *"}], push: {}}\n'))
        for cron in ('- cron : "0 0 * * 1"', "- 'cron': '0 0 * * 1'"):
            self.assertIn("schedule/20", self.watch(run("push", "success", 22), run("schedule", "failure", 20), file=f"on:\n  schedule:\n    {cron}\n  push:\n"), cron)

    def test_a_trigger_it_no_longer_has(self):
        """homelab's lane check failed on a push of November 30, 2026 and starts only by hand since."""
        for file in ("on:\n  workflow_dispatch:\n", "on: workflow_dispatch\n", "on: [workflow_dispatch, pull_request]\n"):
            self.assertEqual(self.watch(run("push", "failure", 20), file=file), "", file)
            self.assertIn("workflow_dispatch/20", self.watch(run("workflow_dispatch", "failure", 20), file=file), file)
        self.assertEqual(self.watch(run("push", "success", 21), run("schedule", "failure", 22), file="on:\n  push:\n"), "")
        self.assertIn("push/20", self.watch(run("push", "failure", 20), file="name: no triggers read\n"), "not known: it counts")

    def test_failures_of_a_trigger_it_lost_bury_none_that_counts(self):
        skipped, lost, red = run("workflow_run", "skipped", 28), run("schedule", "failure", 24), run("push", "failure", 20)
        for older in ([skipped] * 99 + [lost, red], [skipped] * 100 + [lost] * 30 + [red]):
            self.assertIn("**iso**: failed 2026-12-20", self.watch(*older, file="on:\n  push:\n  workflow_run:\n"))
            self.assertEqual(self.watch(*older[:-1], file="on:\n  push:\n  workflow_run:\n"), "")

    def test_every_way_to_write_a_trigger(self):
        red, green = run("schedule", "failure", 20), run("push", "success", 21)
        for file in ('on:\n  "schedule":\n    - cron: "0 0 * * 1"\n  push:\n', "on:\n  'schedule' :\n    - cron: '0 0 * * 1'\n  push:\n", '"on":\n  push: # each one\n  schedule:\n'):
            self.assertIn("its scheduled run failed", self.watch(green, red, file=file), file)
        for file in ("on: {push: {},\n  schedule: [{cron: '0 0 * * 1'}]}\n", "name: x\non:\n    push:\n      branches: [main]\n    schedule: [{cron: '0 0 * * 1'}]\n"):
            self.assertIn("schedule/20", self.watch(run("push", "success", 22), run("schedule", "failure", 20), file=file), file)
        # what an event's own settings are called is no event
        for file in ("on: {workflow_dispatch: {inputs: {push: {type: string}}}}\n", "on:\n  workflow_dispatch:\n    inputs:\n      push:\n        type: string\n"):
            self.assertEqual(self.watch(run("push", "failure", 22), file=file), "", file)
        # a file that isn't YAML says nothing of its triggers: every failure counts
        self.assertIn("push/22", self.watch(run("push", "failure", 22), file="on: [push\njobs: }\n"))
        for more in ({"file": "on: [push\njobs: }\n"}, {"fails": "/contents/", "why": "gh: Not Found (HTTP 404)"}):
            self.assertIn("schedule/20", self.watch(run("push", "success", 22), run("schedule", "failure", 20), **more), "perhaps it still has a schedule")
        self.assertIn("schedule/20", self.watch(run("push", "success", 22), run("schedule", "failure", 20), file="on:\n  schedule:\n  push:\nenv:\n  DATE: 2026-02-30\n"))
        for file in ("on:\n  - push\n  - workflow_dispatch\n", "on:\n- push\n- workflow_dispatch\n\njobs:\n  schedule:\n", "on: [push, workflow_dispatch]\n", "on: push\n"):
            self.assertEqual(self.watch(red, file=file), "", file)
            self.assertIn("**iso**: failed", self.watch(run("push", "failure", 20), file=file), file)

    def test_a_workflow_with_no_file_on_the_branch_is_still_read(self):
        self.assertIn("push/22", self.watch(run("push", "failure", 22), fails="/contents/", why="gh: Not Found (HTTP 404)"))

    def test_what_it_costs(self):
        for calls, runs in ((1, [run("schedule", "success", 22), run("push", "success", 21)]), (1, [run("push", "success", 22)]),
                            (1, [run("push", "success", 22)] * 99 + [run("schedule", "success", 21)]), (6, [run("push", "success", 22)] * 100)):
            self.watch(*runs)
            self.assertEqual(sum("/runs?" in " ".join(call) for call in self.calls), calls)


if __name__ == "__main__":
    unittest.main()
