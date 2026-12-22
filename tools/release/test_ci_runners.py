"""docs/ci-runners.md lists every CI job and the runner it asks for, in step with the workflows
(tools/release/ci_runners.py). Billed minutes are never estimated: every row says "unavailable".

Run: python3 -m unittest discover -s tools/release -p 'test_ci_runners.py' -v
"""
import contextlib
import glob
import io
import os
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ci_runners  # noqa: E402

ROOT = ci_runners.ROOT
PAGE = os.path.join(ROOT, "docs", "ci-runners.md")


class TheTable(unittest.TestCase):
    def test_the_page_is_in_step_with_the_workflows(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ci_runners.main(["--check", PAGE]), 0, "run: python3 tools/release/ci_runners.py --write docs/ci-runners.md")

    def test_every_job_has_a_row(self):
        # The line reader against a YAML parser: no job is missed or invented.
        want = set()
        for path in glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")):
            with open(path) as handle:
                for job in yaml.safe_load(handle)["jobs"]:
                    want.add((os.path.basename(path), job))
        got = {(r[0].strip("`").split(":")[0], r[1].strip("`")) for r in ci_runners.rows()}
        self.assertEqual(got, want)

    def test_each_cited_line_sets_the_runner(self):
        for where, job, runner, lab, billed in ci_runners.rows():
            name, line = where.strip("`").split(":")
            with open(os.path.join(ROOT, ".github", "workflows", name)) as handle:
                text = handle.read().split("\n")[int(line) - 1]
            with self.subTest(where=where, job=job):
                self.assertRegex(text.strip(), r"^(runs-on|uses):")

    def test_billed_minutes_are_never_estimated(self):
        for row in ci_runners.rows():
            self.assertEqual(row[4], "unavailable", row)

    def test_no_runner_is_left_unread(self):
        # A new shape of runs-on must be taught to classify(), not shown as "unknown".
        for row in ci_runners.rows():
            self.assertNotEqual(row[3], "unknown", row)

    def test_a_stale_page_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = os.path.join(tmp, "page.md")
            with open(page, "w") as handle:
                handle.write(f"# x\n\n{ci_runners.START}\n\n| old |\n{ci_runners.END}\n")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ci_runners.main(["--check", page]), 1)
                self.assertEqual(ci_runners.main(["--write", page]), 0)
                self.assertEqual(ci_runners.main(["--check", page]), 0)


class Classify(unittest.TestCase):
    """The runner each guard gives a public repository (tools/release/test_workflow_runners.py)."""

    def test_the_paid_runner(self):
        expr = "${{ " + ci_runners.PLAIN_GUARD + "(github.event_name != 'pull_request') && vars.CI_RUNNER || 'ubuntu-24.04' }}"
        self.assertEqual(ci_runners.classify(expr, None, []), ("the paid runner `CI_RUNNER` names, else `ubuntu-24.04`", "when private"))

    def test_a_lab_variable_counts_only_when_private(self):
        expr = "${{ " + ci_runners.PRIVATE_GUARD + "!inputs.hosted && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}"
        self.assertEqual(ci_runners.classify(expr, None, []), ("`ubuntu-latest` (`CI_RUNNER_SMOKE` only when private)", "when private"))

    def test_a_fixed_label(self):
        self.assertEqual(ci_runners.classify("ubuntu-latest", None, []), ("`ubuntu-latest`", "no: fixed in the workflow"))

    def test_a_matrix(self):
        body = ["    strategy:", "      matrix:", "        mac: [macos-latest, macos-15]"]
        self.assertEqual(ci_runners.classify("${{ matrix.mac }}", None, body)[0], "`macos-latest`, `macos-15`")

    def test_an_unguarded_variable_is_unknown(self):
        self.assertEqual(ci_runners.classify("${{ vars.CI_RUNNER || 'ubuntu-latest' }}", None, [])[1], "unknown")


if __name__ == "__main__":
    unittest.main()
