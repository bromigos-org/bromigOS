"""Billed minutes of one finished run, one row a job attempt (tools/release/run_minutes.py,
docs/ci-runners.md "Billed minutes of one run").

The fixture tools/release/fixtures/run-51015950162/ holds GitHub's own answers for iso-check
run 51015950162 of bromigos-org/bromigOS, recorded on 2026-12-22 from api.github.com without a
token (the repository is public): the run, its jobs with `filter=all`, and its timing. run.json
and jobs.json are trimmed to the fields the script reads; timing.json is whole.

Run: python3 -m unittest discover -s tools/release -p 'test_run_minutes.py' -v
"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_minutes  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RUN = os.path.join(HERE, "fixtures", "run-51015950162")
PAGE = os.path.join(ROOT, "docs", "ci-runners.md")
START = "<!-- run-minutes run-51015950162 (tools/release/run_minutes.py; don't edit by hand) -->"
END = "<!-- /run-minutes -->"


def recorded():
    return run_minutes.load(RUN)


class TheRecordedRun(unittest.TestCase):
    def test_each_attempt_has_its_own_row_with_githubs_billed_time(self):
        rows = run_minutes.rows(*recorded())
        self.assertEqual([(r[0], r[1], r[2], r[5]) for r in rows], [
            (1, "check", 157503672040, 0),
            (2, "check", 157527027133, 0),
        ])

    def test_wall_time_is_shown_but_never_billed(self):
        # Attempt 1 ran 10 min 40 s and attempt 2 10 min 19 s; GitHub billed neither.
        rows = run_minutes.rows(*recorded())
        self.assertAlmostEqual(rows[0][4], 640 / 60)
        self.assertAlmostEqual(rows[1][4], 619 / 60)
        self.assertIn("| 1 | `check` | 157503672040 | `ubuntu-latest` | 10.7 | 0 | 0 |", run_minutes.table(*recorded()))

    def test_the_page_shows_exactly_the_scripts_table(self):
        with open(PAGE, encoding="utf-8") as handle:
            page = handle.read()
        self.assertIn(START, page)
        self.assertIn(END, page)
        shown = page.split(START, 1)[1].split(END, 1)[0].strip("\n") + "\n"
        self.assertEqual(shown, run_minutes.table(*recorded()))

    def test_the_command_prints_the_table(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(run_minutes.main([RUN]), 0)
        self.assertEqual(out.getvalue(), run_minutes.table(*recorded()))


class Unreported(unittest.TestCase):
    def test_unreported_when_githubs_record_does_not_list_the_job(self):
        # A job on a paid provider's runner or a self-hosted one is not in GitHub's billing
        # record. It stays unreported, never 0 and never its wall time.
        run, jobs, timing = recorded()
        timing = copy.deepcopy(timing)
        timing["billable"]["UBUNTU"]["job_runs"] = [j for j in timing["billable"]["UBUNTU"]["job_runs"] if j["job_id"] != 157527027133]
        jobs = copy.deepcopy(jobs)
        jobs["jobs"][1]["labels"] = ["blacksmith-4vcpu-ubuntu-2404"]
        rows = run_minutes.rows(run, jobs, timing)
        self.assertIsNone(rows[1][5])
        self.assertIn("| 2 | `check` | 157527027133 | `blacksmith-4vcpu-ubuntu-2404` | 10.3 | unreported | not in GitHub's record |",
                      run_minutes.table(run, jobs, timing))

    def test_unreported_when_github_bills_nothing_for_any_job(self):
        run, jobs, timing = recorded()
        rows = run_minutes.rows(run, jobs, {"billable": {}, "run_duration_ms": 637000})
        self.assertEqual([r[5] for r in rows], [None, None])


class Refused(unittest.TestCase):
    def refused(self, run, jobs, timing, words):
        with self.assertRaises(run_minutes.Refused) as caught:
            run_minutes.rows(run, jobs, timing)
        self.assertIn(words, str(caught.exception))

    def test_a_run_still_going(self):
        run, jobs, timing = recorded()
        self.refused(dict(run, status="in_progress"), jobs, timing, "not completed")

    def test_a_job_still_going(self):
        run, jobs, timing = recorded()
        jobs = copy.deepcopy(jobs)
        jobs["jobs"][0]["status"] = "queued"
        self.refused(run, jobs, timing, "not completed")

    def test_a_page_of_jobs_missing(self):
        run, jobs, timing = recorded()
        self.refused(run, dict(jobs, total_count=3), timing, "fetch every page")

    def test_a_job_of_another_run(self):
        run, jobs, timing = recorded()
        jobs = copy.deepcopy(jobs)
        jobs["jobs"][0]["run_id"] = 1
        self.refused(run, jobs, timing, "belongs to run 1")

    def test_a_billed_job_the_jobs_list_lacks(self):
        # e.g. jobs.json fetched without filter=all: only the latest attempt's jobs.
        run, jobs, timing = recorded()
        jobs = dict(jobs, total_count=1, jobs=[j for j in jobs["jobs"] if j["run_attempt"] == 2])
        self.refused(run, jobs, timing, "157503672040")

    def test_an_answer_that_is_not_a_timing(self):
        run, jobs, _ = recorded()
        self.refused(run, jobs, {"message": "Not Found"}, "no billable object")

    def test_the_command_exits_1_and_says_why(self):
        run, jobs, timing = recorded()
        folder = self.enterContext(tempfile.TemporaryDirectory())
        for name, body in (("run.json", dict(run, status="in_progress")), ("jobs.json", jobs), ("timing.json", timing)):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
                json.dump(body, handle)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(run_minutes.main([folder]), 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("not completed", err.getvalue())


if __name__ == "__main__":
    unittest.main()
