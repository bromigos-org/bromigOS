"""docs/ci-runners.md lists every CI job with the workflow line that sets its runner, the
runner that line configures, whether the job is a candidate to return to the lab's runners,
and its billed minutes, marked unavailable (bromigOS#590). The workflows show where a job
may run, not where each attempt ran or what it cost, so the table never estimates minutes.

These tests hold the table to the workflows: every job has a row, each row cites the line
that sets the job's runner, and the runner and lab cells say what that line says. When a
workflow changes, print the current table and paste it over the old one:

    python3 tools/release/test_ci_runners_table.py --table

Run: python3 -m unittest discover -s tools/release -v
"""
import glob
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOC = os.path.join(ROOT, "docs", "ci-runners.md")
PLAIN_GUARD = "(github.event.repository.private || !startsWith(vars.CI_RUNNER, 'homelab-')) && "
PRIVATE_GUARD = "github.event.repository.private && "
HEADER = "| Workflow | Job | Configured at | Configured runner | Lab candidate | Billed minutes |"


def jobs():
    """Each job in .github/workflows, in file order: (file, job id, name, line, key, value, body)."""
    for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
        name = os.path.basename(path)
        with open(path) as f:
            lines = f.read().split("\n")
        start = next(i for i, l in enumerate(lines) if l.rstrip() == "jobs:")
        current = None
        for i in range(start + 1, len(lines)):
            line = lines[i]
            m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
            if m:
                if current:
                    yield current
                current = {"file": name, "id": m.group(1), "name": None, "line": None,
                           "key": None, "value": None, "body": []}
                continue
            if current is None:
                continue
            current["body"].append(line)
            m = re.match(r"^    name: (.*)$", line)
            if m and current["name"] is None:
                current["name"] = m.group(1).strip().strip('"')
            m = re.match(r"^    (runs-on|uses): (.*)$", line)
            if m and current["line"] is None:
                current["line"], current["key"], current["value"] = i + 1, m.group(1), m.group(2).strip()
        if current:
            yield current


def runner_cell(job):
    """What the job's runs-on (or uses) line configures, in words."""
    value = job["value"]
    if job["key"] == "uses":
        return f"Calls `{os.path.basename(value.split('@')[0])}`; its own row says where"
    if not value.startswith("${{"):
        return f"GitHub's `{value}`"
    expr = value[3:-2].strip()
    fallback = re.search(r"\|\| '([^']+)'\s*$", expr).group(1)
    names = []
    for n in re.findall(r"vars\.(CI_RUNNER\w*)", expr):
        if n not in names:
            names.append(n)
    fork = "pull_request.head.repo.full_name" in expr
    no_pr = "github.event_name != 'pull_request'" in expr and not fork
    if expr.startswith(PLAIN_GUARD):
        text = f"The paid hosted runner `CI_RUNNER` names, else GitHub's `{fallback}`"
        return text + (f"; GitHub's `{fallback}` for a fork's pull request" if fork else "")
    if expr.startswith(PRIVATE_GUARD):
        text = f"GitHub's `{fallback}` while public; " + " or ".join(f"`{n}`" for n in names) + " once private"
        if no_pr:
            text += ", never for a pull request"
        elif fork:
            text += ", never for a fork's pull request"
        return text
    raise ValueError(f"{job['file']}:{job['line']}: a runs-on this table doesn't know: {value}")


def lab_cell(job):
    """Whether the job is a candidate to return to the lab, from its runs-on line."""
    if job["key"] == "uses":
        return "As the called workflow's row"
    value = job["value"]
    if not value.startswith("${{"):
        uses_secrets = any("secrets." in l for l in job["body"])
        return "No: a fixed GitHub label" + (", and it uses the repository's secrets" if uses_secrets else "")
    if re.search(r"vars\.CI_RUNNER_", value):
        return "Yes, once private"
    return "Yes, once private and `CI_RUNNER` names a lab runner"


def row(job):
    title = f"`{job['id']}`" + (f": {job['name']}" if job["name"] else "")
    title = title.replace("|", "\\|")
    return (f"| `{job['file']}` | {title} | `.github/workflows/{job['file']}:{job['line']}` | "
            f"{runner_cell(job)} | {lab_cell(job)} | unavailable |")


def table():
    return "\n".join([HEADER, "|---|---|---|---|---|---|"] + [row(j) for j in jobs()])


def doc_rows():
    with open(DOC) as f:
        text = f.read()
    start = text.index(HEADER)
    rows = []
    for line in text[start:].split("\n")[2:]:
        if not line.startswith("|"):
            break
        rows.append(line)
    return text, rows


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]


class TheTableFollowsTheWorkflows(unittest.TestCase):
    def setUp(self):
        self.text, self.rows = doc_rows()
        self.jobs = list(jobs())

    def test_every_job_has_a_row(self):
        self.assertGreater(len(self.jobs), 60)
        cited = {cells(r)[2] for r in self.rows}
        for job in self.jobs:
            with self.subTest(job=f"{job['file']} {job['id']}"):
                self.assertIsNotNone(job["line"], "a job with neither runs-on nor uses")
                self.assertIn(f"`.github/workflows/{job['file']}:{job['line']}`", cited,
                              "missing or stale: python3 tools/release/test_ci_runners_table.py --table")
        self.assertEqual(len(self.rows), len(self.jobs), "a row for a job that no longer exists")

    def test_each_cited_line_sets_the_runner(self):
        for r in self.rows:
            where = cells(r)[2].strip("`")
            path, n = where.rsplit(":", 1)
            with self.subTest(where=where), open(os.path.join(ROOT, path)) as f:
                line = f.read().split("\n")[int(n) - 1]
                self.assertRegex(line, r"^    (runs-on|uses): ")

    def test_runner_cells_match_the_workflows(self):
        self.assertEqual(self.rows, table().split("\n")[2:],
                         "stale: python3 tools/release/test_ci_runners_table.py --table")

    def test_every_row_says_lab_candidate(self):
        for r in self.rows:
            with self.subTest(row=r):
                self.assertRegex(cells(r)[4], r"^(Yes, once private|No: |As the called workflow's row)")

    def test_billed_minutes_unavailable_not_estimated(self):
        for r in self.rows:
            with self.subTest(row=r):
                self.assertEqual(cells(r)[5], "unavailable")
        self.assertNotRegex(self.text, r"\b\d+(\.\d+)? (billed )?minutes\b")

    def test_the_table_is_dated(self):
        self.assertRegex(self.text, r"Checked against the workflows on \d{4}-\d{2}-\d{2}\b")

    def test_the_cells_read_as_meant(self):
        paid = {"key": "runs-on", "body": [], "value": "${{ " + PLAIN_GUARD + "(github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository) && vars.CI_RUNNER || 'ubuntu-latest' }}"}
        smoke = {"key": "runs-on", "body": [], "value": "${{ " + PRIVATE_GUARD + "github.event_name != 'pull_request' && !inputs.hosted && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}"}
        fixed = {"key": "runs-on", "body": ["        env:", "          KEY: ${{ secrets.X }}"], "value": "ubuntu-24.04"}
        self.assertEqual(runner_cell(paid), "The paid hosted runner `CI_RUNNER` names, else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a fork's pull request")
        self.assertEqual(lab_cell(paid), "Yes, once private and `CI_RUNNER` names a lab runner")
        self.assertEqual(runner_cell(smoke), "GitHub's `ubuntu-latest` while public; `CI_RUNNER_SMOKE` once private, never for a pull request")
        self.assertEqual(lab_cell(smoke), "Yes, once private")
        self.assertEqual(runner_cell(fixed), "GitHub's `ubuntu-24.04`")
        self.assertEqual(lab_cell(fixed), "No: a fixed GitHub label, and it uses the repository's secrets")


if __name__ == "__main__":
    if sys.argv[1:] == ["--table"]:
        print(table())
    else:
        unittest.main()
