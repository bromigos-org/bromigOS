"""Nothing is published before the tests that need a machine of their own have passed (tools/ci/machine_tests.py, packages.yml),
and a landing on GitHub's main starts each of them that our own git server left to it.

Run: python3 -m unittest discover -s tools/ci -p test_machine_tests.py
"""
import contextlib
import io
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / ".forgejo"), str(REPO / "tools/ci")]
import forge_checks  # noqa: E402
import machine_tests as wait  # noqa: E402
import which  # noqa: E402


def workflow(file):
    data = yaml.safe_load((REPO / ".github/workflows" / file).read_text())
    return data, data.get("on", data.get(True))


class TheWorkflows(unittest.TestCase):
    def test_it_waits_for_every_job_that_needs_a_machine(self):
        want = {}
        for file, job in forge_checks.SHORT:
            if not file.endswith("-image"):
                want.setdefault(f"{file}.yml", set()).add(workflow(f"{file}.yml")[0]["jobs"][job]["name"])
        self.assertEqual({file: set(names) for file, names in wait.TESTS.items()}, want)

    def test_a_landing_starts_each_that_it_needs(self):
        """Every file that starts one of them on our own git server starts its workflow on GitHub's main too."""
        files = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.splitlines()
        jobs = which.jobs((REPO / which.CHECKS).read_text())[1]
        for file, job in forge_checks.SHORT:
            if file.endswith("-image"):
                continue
            with self.subTest(job=job):
                push = workflow(f"{file}.yml")[1]["push"]
                self.assertIn("main", push["branches"])
                here = which.listed(jobs[f"{file}-{job}"], which.FOR)
                self.assertEqual([f for f in files if which.chosen(here, f) and not which.chosen(push["paths"], f)], [])

    def test_it_knows_what_starts_each_of_them(self):
        for file in wait.TESTS:
            on = workflow(file)[1]
            self.assertEqual(wait.paths(file), on["push"]["paths"])
            self.assertIn("workflow_dispatch", on, "a lost start is mended by hand")
            for commit, changed, name in (("a", "board/x.py\0lib/x.py\0homelab/x.py\0", True), ("b", "README.md\0", False), ("c", "", False)):
                with mock.patch.object(wait.subprocess, "run", return_value=mock.Mock(stdout=changed)):
                    self.assertEqual(bool(wait.lost(file, "0", commit)), name, (file, changed))

    def test_one_landing_does_not_stop_another_ones_run(self):
        for file in wait.TESTS:
            self.assertEqual(workflow(file)[0]["concurrency"], {"group": f"{file[:-4]}-${{{{ github.ref == 'refs/heads/main' && github.sha || github.ref }}}}",
                                                                "cancel-in-progress": "${{ github.event_name == 'pull_request' }}"})

    def test_the_packages_wait_and_the_images_wait_for_them_or_test_themselves(self):
        jobs = workflow("packages.yml")[0]["jobs"]
        self.assertEqual((jobs["publish"]["needs"], jobs["aur-bootstrap"]["needs"]), ("machine-tests", "publish"))
        self.assertNotRegex(jobs["publish"]["if"], r"always|failure|cancelled")
        self.assertEqual(jobs["machine-tests"]["if"], jobs["publish"]["if"], "left out, it would leave the publish out too")
        self.assertFalse([one for one in (jobs["machine-tests"], *jobs["machine-tests"]["steps"]) if one.get("continue-on-error")])
        self.assertGreater(jobs["machine-tests"]["timeout-minutes"] * 60, wait.WAIT + wait.SURE + 5 * 60, "it gives up before GitHub stops it, and so fails")
        self.assertGreater(wait.WAIT, 60 * max(workflow(file)[0]["jobs"][job].get("timeout-minutes", 0) for file, job in ((f"{f}.yml", j) for f, j in forge_checks.SHORT)))
        for file, test in (("board-image.yml", "board/container/test.sh bromigos-board:built"), ("mcp-image.yml", "bromigos-mcp/test.sh bromigos-mcp:built")):
            data, on = workflow(file)
            self.assertEqual(on["workflow_run"]["workflows"], ["packages"])
            self.assertIn("github.event.workflow_run.conclusion == 'success'", data["jobs"]["publish"]["if"])
            steps = [str(step.get("run")) for step in data["jobs"]["publish"]["steps"]]
            self.assertLess(next(i for i, run in enumerate(steps) if test in run), next(i for i, run in enumerate(steps) if "docker push" in run))


class TheWait(unittest.TestCase):
    ORDER = ["one", "two", "three"]         # main, oldest first

    def setUp(self):
        self.now, self.runs = 0, {file: [] for file in wait.TESTS}
        self.touched = {}                   # {workflow: the commit that changed a file of its}

    def ran(self, file, sha, *ends, status="completed"):
        """`ends`: how each job of that workflow stands, None while it runs."""
        self.runs[file].insert(0, {"id": f"{file}@{sha}", "head_sha": sha, "html_url": "address", "status": status, "ends": ends})

    def ask(self, path):
        if path.startswith("actions/workflows/"):
            return {"workflow_runs": self.runs[path.split("/")[2]]}
        file, _ = path.split("/")[2].split("@")
        run = next(r for r in self.runs[file] if r["id"] == path.split("/")[2])
        return {"jobs": [{"name": name, "status": "completed" if end else "in_progress", "conclusion": end} for name, end in zip(wait.TESTS[file], run["ends"])] + [{"name": "unit", "status": "completed", "conclusion": "failure"}]}

    def result(self, commit="two", at=None):
        """(exit code, minutes, what it said). `at`: {minute: what happens then}."""
        todo = dict(at or {})
        def sleep(seconds):
            self.now += seconds
            for minute in [m for m in todo if m * 60 <= self.now]:
                todo.pop(minute)()
        older = lambda sha, of: self.ORDER.index(sha) <= self.ORDER.index(of)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            missed = lambda file, since, of: "its/file" if file in self.touched and not older(self.touched[file], since) and older(self.touched[file], of) else None
            code = wait.wait(commit, see=lambda *a: wait.look(*a, ask=self.ask, older=older, missed=missed), clock=lambda: self.now, sleep=sleep)
        return code, self.now / 60, said.getvalue()

    def test_a_commit_that_started_none_and_passed_before_is_published(self):
        self.ran("board-tests.yml", "one", "success")
        self.assertEqual(self.result()[:2], (0, 1))

    def test_it_waits_for_what_the_commit_started(self):
        self.ran("homelab-tests.yml", "two", "success", None, status="in_progress")
        def done():
            self.runs["homelab-tests.yml"].clear()
            self.ran("homelab-tests.yml", "two", "success", "success")
        code, minutes, _ = self.result(at={9: done})
        self.assertEqual((code, minutes), (0, 9))

    def test_a_red_one_publishes_nothing_and_neither_does_the_next_commit(self):
        self.ran("ghosts-tests.yml", "one", "success", "failure")
        for commit in ("one", "two"):
            code, _, said = self.result(commit)
            self.assertEqual(code, 1)
            self.assertIn("::error::Nothing is published: ghosts-tests.yml on one (address): Website sign-in in a real browser: failure", said)

    def test_a_later_pass_mends_it_and_a_later_commits_run_says_nothing_about_this_one(self):
        self.ran("board-tests.yml", "one", "failure")
        self.ran("board-tests.yml", "two", "success")
        self.ran("board-tests.yml", "three", "failure")
        self.assertEqual(self.result("two")[0], 0)
        self.assertEqual(self.result("three")[0], 1)

    def test_a_start_that_got_lost_is_no_pass(self):
        self.ran("board-tests.yml", "one", "success")
        self.touched["board-tests.yml"] = "two"
        code, minutes, said = self.result()
        self.assertEqual((code, minutes), (1, 6))
        self.assertIn("Nothing is published: board-tests.yml has not started for its/file, which changed after its last run", said)
        self.now = 0
        self.assertEqual(self.result("three")[0], 1, "nor may the next commit publish it")
        self.now = 0
        self.assertEqual(self.result("one")[0], 0, "the commit before it has nothing to do with it")

    def test_one_that_starts_late_or_by_hand_counts(self):
        self.ran("board-tests.yml", "one", "success")
        self.touched["board-tests.yml"] = "two"
        self.assertEqual(self.result(at={4: lambda: self.ran("board-tests.yml", "two", "success")})[:2], (0, 4))

    def test_a_job_that_is_started_once_more_is_waited_for(self):
        self.ran("board-tests.yml", "two", "failure")
        def again(end, status):
            self.runs["board-tests.yml"].clear()
            self.ran("board-tests.yml", "two", end, status=status)
        self.assertEqual(self.result(at={3: lambda: again(None, "in_progress"), 12: lambda: again("success", "completed")})[:2], (0, 12))

    def test_one_that_was_stopped_or_left_out_has_not_passed(self):
        for end in ("cancelled", "skipped", "timed_out"):
            self.runs["board-tests.yml"].clear()
            self.ran("board-tests.yml", "two", end)
            self.assertEqual(self.result()[0], 1, end)

    def test_no_result_ever_ends_as_a_failure(self):
        self.ran("board-tests.yml", "two", None, status="queued")
        code, minutes, said = self.result()
        self.assertEqual(code, 1)
        self.assertLessEqual(minutes, wait.WAIT / 60 + 1)
        self.assertIn("no result after 100 minutes", said)
        self.runs, self.now = {file: None for file in wait.TESTS}, 0       # GitHub that doesn't answer is no pass either
        self.ask = lambda path: None
        self.assertEqual(self.result()[0], 1)


if __name__ == "__main__":
    unittest.main()
