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
        folder = os.path.join(ROOT, ".github", "workflows")
        for path in glob.glob(os.path.join(folder, "*.yml")) + glob.glob(os.path.join(folder, "*.yaml")):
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
        # A new shape of runs-on must be taught to classify(), not shown as "unknown", in either column.
        for row in ci_runners.rows():
            self.assertNotIn("unknown", (row[2], row[3]), row)

    def test_a_yaml_workflow_is_read_too(self):
        # GitHub runs .yaml workflows as well as .yml ones.
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, ".github", "workflows")
            os.makedirs(folder)
            with open(os.path.join(folder, "a.yml"), "w") as handle:
                handle.write("on: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n")
            with open(os.path.join(folder, "b.yaml"), "w") as handle:
                handle.write("on: push\njobs:\n  two:\n    runs-on: ubuntu-24.04\n")
            got = [(r[0], r[1], r[2]) for r in ci_runners.rows(tmp)]
        self.assertEqual(got, [("`a.yml:4`", "`one`", "`ubuntu-latest`"), ("`b.yaml:4`", "`two`", "`ubuntu-24.04`")])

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
        # The shape packaging/README.md gives for the test and check jobs (board-tests.yml's integration job).
        expr = "${{ " + ci_runners.PLAIN_GUARD + "(github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository) && vars.CI_RUNNER || 'ubuntu-24.04' }}"
        self.assertEqual(ci_runners.classify(expr, None, []), ("the paid runner `CI_RUNNER` names, else `ubuntu-24.04`", "when private"))

    def test_a_lab_variable_counts_only_when_private(self):
        expr = "${{ " + ci_runners.PRIVATE_GUARD + "!inputs.hosted && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}"
        self.assertEqual(ci_runners.classify(expr, None, []), ("`ubuntu-latest` (`CI_RUNNER_SMOKE` only when private)", "when private"))

    def test_a_fixed_label(self):
        self.assertEqual(ci_runners.classify("ubuntu-latest", None, []), ("`ubuntu-latest`", "no: fixed in the workflow"))

    def test_a_matrix(self):
        body = ["    strategy:", "      matrix:", "        mac: [macos-latest, macos-15]"]
        self.assertEqual(ci_runners.classify("${{ matrix.mac }}", None, body)[0], "`macos-latest`, `macos-15`")

    def test_a_changed_guard_is_unknown(self):
        # `false &&` sends the job to its fallback: the table must not still name the paid runner.
        plain = ci_runners.PLAIN_GUARD
        for expr in (
            "${{ " + plain + "false && vars.CI_RUNNER || 'ubuntu-latest' }}",
            "${{ " + plain + "vars.CI_RUNNER && false || 'ubuntu-latest' }}",
            "${{ " + ci_runners.PRIVATE_GUARD + "github.event_name == 'pull_request' && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}",
            "${{ " + plain + "vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}",
        ):
            with self.subTest(expr=expr):
                self.assertEqual(ci_runners.classify(expr, None, []), ("unknown", "unknown"))

    def test_an_unsupported_fallback_is_unknown(self):
        for expr in (
            "${{ " + ci_runners.PRIVATE_GUARD + "vars.CI_RUNNER_SMOKE || vars.OTHER }}",
            "${{ " + ci_runners.PRIVATE_GUARD + "vars.CI_RUNNER_SMOKE }}",
        ):
            with self.subTest(expr=expr):
                self.assertEqual(ci_runners.classify(expr, None, []), ("unknown", "unknown"))

    def test_a_private_guard_after_the_plain_guard_is_private_only(self):
        # On a public repository the private guard is false, so the job gets its fallback:
        # the table must not name the paid runner, wherever the guards stand.
        plain, private = ci_runners.PLAIN_GUARD, ci_runners.PRIVATE_GUARD
        want = ("`ubuntu-latest` (`CI_RUNNER` only when private)", "when private")
        for expr in (
            "${{ " + plain + private + "vars.CI_RUNNER || 'ubuntu-latest' }}",
            "${{ " + private + plain + "vars.CI_RUNNER || 'ubuntu-latest' }}",
            "${{ " + plain + "github.event_name != 'pull_request' && " + private + "vars.CI_RUNNER || 'ubuntu-latest' }}",
        ):
            with self.subTest(expr=expr):
                self.assertEqual(ci_runners.classify(expr, None, []), want)

    def test_the_plain_guard_after_another_condition_is_still_the_paid_runner(self):
        expr = "${{ github.event_name != 'pull_request' && " + ci_runners.PLAIN_GUARD + "vars.CI_RUNNER || 'ubuntu-24.04' }}"
        self.assertEqual(ci_runners.classify(expr, None, []), ("the paid runner `CI_RUNNER` names, else `ubuntu-24.04`", "when private"))

    def test_a_condition_without_either_guard_is_unknown(self):
        expr = "${{ github.event_name != 'pull_request' && vars.CI_RUNNER || 'ubuntu-24.04' }}"
        self.assertEqual(ci_runners.classify(expr, None, []), ("unknown", "unknown"))

    def test_two_variables(self):
        expr = "${{ " + ci_runners.PRIVATE_GUARD + "!inputs.hosted && (vars.CI_RUNNER_PACKAGES || vars.CI_RUNNER) || 'ubuntu-24.04' }}"
        self.assertEqual(ci_runners.classify(expr, None, [])[0], "`ubuntu-24.04` (`CI_RUNNER_PACKAGES`, `CI_RUNNER` only when private)")

    def test_an_unguarded_variable_is_unknown(self):
        self.assertEqual(ci_runners.classify("${{ vars.CI_RUNNER || 'ubuntu-latest' }}", None, [])[1], "unknown")


if __name__ == "__main__":
    unittest.main()
