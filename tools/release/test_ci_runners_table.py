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
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOC = os.path.join(ROOT, "docs", "ci-runners.md")
PLAIN_GUARD = "(github.event.repository.private || !startsWith(vars.CI_RUNNER, 'homelab-')) && "
PRIVATE_GUARD = "github.event.repository.private && "
# GitHub's own hosted runner labels: ubuntu-latest, ubuntu-24.04, windows-2022, macos-14 and so on
# (https://docs.github.com/en/actions/using-github-hosted-runners/about-github-hosted-runners,
# read 2026-12-16). Anything else in a plain runs-on is refused, not guessed.
GITHUB_LABEL = re.compile(r"^(ubuntu|windows|macos)-(latest|\d[\w.-]*)$")
HEADER = "| Workflow | Job | Configured at | Configured runner | Lab candidate | Billed minutes |"
# Every routing condition a runs-on may hold, in the order the workflows write them. Each
# changes where a job runs, so each must show in its cell.
FORK_CLAUSE = "(github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository) && "
RUNS_ON = re.compile(
    r"^(?P<guard>" + re.escape(PLAIN_GUARD) + "|" + re.escape(PRIVATE_GUARD) + r")"
    r"(?P<fork>" + re.escape(FORK_CLAUSE) + r")?"
    r"(?P<nopr>github\.event_name != 'pull_request' && )?"
    r"(?P<hosted>!inputs\.hosted && )?"
    r"(?P<vars>vars\.CI_RUNNER\w*|\(vars\.CI_RUNNER\w* \|\| vars\.CI_RUNNER\w*\))"
    r" \|\| '(?P<fallback>[^']+)'$")


def jobs(root=ROOT):
    """Each job in .github/workflows (.yml and .yaml), in file order: (file, job id, name, line, key, value, body)."""
    # GitHub runs both .yml and .yaml workflow files.
    folder = os.path.join(root, ".github", "workflows")
    for path in sorted(glob.glob(os.path.join(folder, "*.yml")) + glob.glob(os.path.join(folder, "*.yaml"))):
        name = os.path.basename(path)
        with open(path) as f:
            lines = f.read().split("\n")
        start = next(i for i, l in enumerate(lines) if l.rstrip() == "jobs:")
        current = None
        for i in range(start + 1, len(lines)):
            line = lines[i]
            if re.match(r"^[^\s#]", line):
                break  # the next top-level key: jobs: has ended
            if re.match(r"^  [^\s#]", line):
                # A job's id. Only the block form is read; refuse any other (a flow mapping
                # such as `id: {runs-on: x}`) rather than leave the job out of the table.
                m = re.match(r"^  ([A-Za-z0-9_-]+):\s*(#.*)?$", line)
                if not m:
                    raise ValueError(f"{name}:{i + 1}: a job this table can't read: {line.strip()}")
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
        if not GITHUB_LABEL.match(value):
            # A list, a group, `self-hosted` or a lab label is not GitHub's runner: refuse it
            # rather than call it one.
            raise ValueError(f"{job['file']}:{job['line']}: a runs-on this table doesn't know: {value}")
        return f"GitHub's `{value}`"
    expr = value[3:-2].strip()
    m = RUNS_ON.match(expr)
    if not m:
        # A routing condition this table doesn't know: fail rather than describe it wrongly.
        raise ValueError(f"{job['file']}:{job['line']}: a runs-on this table doesn't know: {value}")
    fallback = m.group("fallback")
    names = re.findall(r"vars\.(CI_RUNNER\w*)", m.group("vars"))
    plain = m.group("guard") == PLAIN_GUARD
    if plain and names != ["CI_RUNNER"]:
        raise ValueError(f"{job['file']}:{job['line']}: only CI_RUNNER may follow the public guard: {value}")
    exceptions = []
    if m.group("fork"):
        exceptions.append("a fork's pull request")
    if m.group("nopr"):
        exceptions.append("a pull request")
    if m.group("hosted"):
        exceptions.append("a run started with the `hosted` input set to true")
    never = f"; GitHub's `{fallback}` for " + " and for ".join(exceptions) if exceptions else ""
    if plain:
        return (f"`CI_RUNNER` (the paid hosted runner) when set, else GitHub's `{fallback}`; "
                f"GitHub's `{fallback}` in a public repository when `CI_RUNNER` is a `homelab-` label" + never)
    # `a || b` takes the first one set: the first variable wins when both are.
    wanted = ", else ".join(f"`{n}` when set" for n in names)
    return (f"GitHub's `{fallback}` while public; once private, {wanted}, "
            f"else GitHub's `{fallback}`" + never)


def lab_cell(job):
    """Whether the job is a candidate to return to the lab, from its runs-on line."""
    if job["key"] == "uses":
        return "As the called workflow's row"
    value = job["value"]
    if not value.startswith("${{"):
        if not GITHUB_LABEL.match(value):
            raise ValueError(f"{job['file']}:{job['line']}: a runs-on this table doesn't know: {value}")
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
        # Counted apart from jobs(): every runner line in the workflows has its job.
        lines = [(os.path.basename(p), n + 1) for p in sorted(
                     glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))
                     + glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yaml")))
                 for n, l in enumerate(open(p).read().split("\n")) if re.match(r"^    (runs-on|uses): ", l)]
        self.assertEqual(sorted(lines), sorted((j["file"], j["line"]) for j in self.jobs))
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
        paid = {"key": "runs-on", "body": [], "value": "${{ " + PLAIN_GUARD + FORK_CLAUSE + "vars.CI_RUNNER || 'ubuntu-latest' }}"}
        smoke = {"key": "runs-on", "body": [], "value": "${{ " + PRIVATE_GUARD + "github.event_name != 'pull_request' && !inputs.hosted && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}"}
        fixed = {"key": "runs-on", "body": ["        env:", "          KEY: ${{ secrets.X }}"], "value": "ubuntu-24.04"}
        self.assertEqual(runner_cell(paid), "`CI_RUNNER` (the paid hosted runner) when set, else GitHub's `ubuntu-latest`; "
                         "GitHub's `ubuntu-latest` in a public repository when `CI_RUNNER` is a `homelab-` label; "
                         "GitHub's `ubuntu-latest` for a fork's pull request")
        self.assertEqual(lab_cell(paid), "Yes, once private and `CI_RUNNER` names a lab runner")
        self.assertEqual(runner_cell(smoke), "GitHub's `ubuntu-latest` while public; once private, `CI_RUNNER_SMOKE` when set, "
                         "else GitHub's `ubuntu-latest`; GitHub's `ubuntu-latest` for a pull request "
                         "and for a run started with the `hosted` input set to true")
        self.assertEqual(lab_cell(smoke), "Yes, once private")
        both = {"key": "runs-on", "body": [], "value": "${{ " + PRIVATE_GUARD + "!inputs.hosted && (vars.CI_RUNNER_PACKAGES || vars.CI_RUNNER) || 'ubuntu-24.04' }}"}
        self.assertEqual(runner_cell(both), "GitHub's `ubuntu-24.04` while public; once private, `CI_RUNNER_PACKAGES` when set, "
                         "else `CI_RUNNER` when set, else GitHub's `ubuntu-24.04`; GitHub's `ubuntu-24.04` "
                         "for a run started with the `hosted` input set to true")
        no_input = {"key": "runs-on", "body": [], "value": "${{ " + PRIVATE_GUARD + "(vars.CI_RUNNER_PACKAGES || vars.CI_RUNNER) || 'ubuntu-24.04' }}"}
        self.assertEqual(runner_cell(no_input), "GitHub's `ubuntu-24.04` while public; once private, `CI_RUNNER_PACKAGES` when set, "
                         "else `CI_RUNNER` when set, else GitHub's `ubuntu-24.04`")
        self.assertEqual(runner_cell(fixed), "GitHub's `ubuntu-24.04`")
        self.assertEqual(lab_cell(fixed), "No: a fixed GitHub label, and it uses the repository's secrets")

    def test_a_changed_routing_condition_changes_the_row(self):
        """Not only the label: each condition in a runs-on shows in its cell, so changing one
        makes test_runner_cells_match_the_workflows fail until the table is printed again."""
        base = "${{ " + PRIVATE_GUARD + FORK_CLAUSE + "!inputs.hosted && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}"
        cell = runner_cell({"key": "runs-on", "value": base})
        for changed in (base.replace(FORK_CLAUSE, ""),
                        base.replace("!inputs.hosted && ", ""),
                        base.replace(FORK_CLAUSE, "github.event_name != 'pull_request' && "),
                        base.replace("vars.CI_RUNNER_SMOKE", "(vars.CI_RUNNER_SMOKE || vars.CI_RUNNER)"),
                        base.replace(PRIVATE_GUARD, PLAIN_GUARD).replace("vars.CI_RUNNER_SMOKE", "vars.CI_RUNNER")):
            with self.subTest(changed=changed):
                self.assertNotEqual(runner_cell({"key": "runs-on", "value": changed}), cell)

    def test_an_unknown_routing_condition_is_refused(self):
        for value in ("${{ " + PRIVATE_GUARD + "github.ref == 'refs/heads/main' && vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}",
                      "${{ " + PLAIN_GUARD + "vars.CI_RUNNER_SMOKE || 'ubuntu-latest' }}",
                      "${{ vars.CI_RUNNER || 'ubuntu-latest' }}"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                runner_cell({"key": "runs-on", "value": value, "file": "x.yml", "line": 1})

    def test_yaml_workflows_count_too(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, ".github", "workflows"))
            for name in ("a.yml", "b.yaml"):
                with open(os.path.join(root, ".github", "workflows", name), "w") as f:
                    f.write("on: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n")
            self.assertEqual([(j["file"], j["line"]) for j in jobs(root)], [("a.yml", 4), ("b.yaml", 4)])

    def _workflow(self, text):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, ".github", "workflows"))
        with open(os.path.join(root, ".github", "workflows", "w.yml"), "w") as f:
            f.write(text)
        return root

    def test_a_job_on_one_line_is_refused_not_left_out(self):
        root = self._workflow("on: push\njobs:\n  one:\n    runs-on: ubuntu-latest\n  two: {runs-on: ubuntu-latest}\n")
        with self.assertRaises(ValueError):
            list(jobs(root))

    def test_keys_after_jobs_are_not_jobs(self):
        root = self._workflow("on: push\njobs:\n  one:  # the only job\n    runs-on: ubuntu-latest\nenv:\n  A: b\n")
        self.assertEqual([j["id"] for j in jobs(root)], ["one"])

    def test_a_runner_that_is_not_githubs_is_refused(self):
        for value in ("[self-hosted, linux]", "self-hosted", "homelab-packages", "", "ubuntu"):
            job = {"key": "runs-on", "body": [], "value": value, "file": "x.yml", "line": 1}
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    runner_cell(job)
                with self.assertRaises(ValueError):
                    lab_cell(job)
        for value in ("ubuntu-latest", "ubuntu-24.04", "windows-2022", "macos-14"):
            self.assertEqual(runner_cell({"key": "runs-on", "body": [], "value": value}), f"GitHub's `{value}`")


if __name__ == "__main__":
    if sys.argv[1:] == ["--table"]:
        print(table())
    else:
        unittest.main()
