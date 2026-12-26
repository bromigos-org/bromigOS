#!/usr/bin/env python3
"""Which runner each CI job asks for, read from the workflows (docs/ci-runners.md).

    python3 tools/release/ci_runners.py                          print the table
    python3 tools/release/ci_runners.py --write docs/ci-runners.md   put it in the page
    python3 tools/release/ci_runners.py --check docs/ci-runners.md   exit 1 when the page is stale

One row a job in .github/workflows/*.yml: the line that sets its runner, the runner it gets
while the repository is public, whether it can go back to the lab's runners, and its billed
minutes. Billed minutes are always "unavailable": nothing here reads a provider's usage
records, and the table never estimates them.

The runner a job gets follows the guards that tools/release/test_workflow_runners.py holds
every `runs-on` to (packaging/README.md, "The test and check jobs").
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
PLAIN_GUARD = "(github.event.repository.private || !startsWith(vars.CI_RUNNER, 'homelab-')) && "
PRIVATE_GUARD = "github.event.repository.private && "
START = "<!-- ci-runners (tools/release/ci_runners.py; don't edit by hand) -->"
END = "<!-- /ci-runners -->"
UNAVAILABLE = "unavailable"

JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*(#.*)?$")
RUNS_ON = re.compile(r"^    runs-on:\s*(.+?)\s*$")
USES = re.compile(r"^    uses:\s*(\S+)")
UNKNOWN = "unknown"
# The conditions a guarded runs-on may hold before its variable (tools/release/test_workflow_runners.py).
CONDITIONS = {
    PLAIN_GUARD[:-4],
    PRIVATE_GUARD[:-4],
    "github.event_name != 'pull_request'",
    "(github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository)",
    "!inputs.hosted",
}
# The standard labels of GitHub's hosted runners (docs.github.com, "GitHub-hosted runners
# reference", the "Standard GitHub-hosted runners" tables). Any other label is a runner
# GitHub doesn't host: a paid provider's or a self-hosted one.
GITHUB_HOSTED = re.compile(r"(ubuntu|windows|macos)-(latest|[0-9]+(\.[0-9]+)?)(-(arm|large|xlarge|intel))?")


def jobs(path):
    """Yield (job id, line number, runs-on value or None, reusable workflow or None, the job's lines)."""
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    in_jobs = False
    found = []
    for n, line in enumerate(lines, 1):
        if re.match(r"^jobs:\s*(#.*)?$", line):
            in_jobs = True
            continue
        if in_jobs and re.match(r"^\S", line) and not line.startswith("#"):
            in_jobs = False
        if in_jobs and (m := JOB.match(line)):
            found.append([m.group(1), n, None, None, n, []])
        elif found and in_jobs:
            job = found[-1]
            job[5].append(line)
            if job[2] is None and (m := RUNS_ON.match(line)):
                job[2], job[4] = m.group(1), n
            elif job[3] is None and (m := USES.match(line)):
                job[3], job[4] = m.group(1), n
    for name, _, runs_on, uses, where, body in found:
        yield name, where, runs_on, uses, body


def matrix_values(key, body):
    for line in body:
        m = re.match(rf"^\s+{re.escape(key)}:\s*\[(.*)\]\s*$", line)
        if m:
            return [v.strip().strip("'\"") for v in m.group(1).split(",") if v.strip()]
    return []


def classify(runs_on, uses, body):
    """(the runner while public, back to the lab) for one job."""
    if uses:
        return f"the jobs of `{uses}`", "as that workflow's jobs"
    if runs_on is None:
        return "none named", "no"
    if not runs_on.startswith("${{"):
        return f"`{runs_on.strip(chr(39) + chr(34))}`", "no: fixed in the workflow"
    expr = runs_on[3:-2].strip() if runs_on.endswith("}}") else runs_on
    m = re.fullmatch(r"matrix\.([A-Za-z0-9_-]+)", expr)
    if m:
        values = matrix_values(m.group(1), body)
        shown = ", ".join(f"`{v}`" for v in values) or f"`matrix.{m.group(1)}`"
        return shown, "no: fixed in the workflow"
    return guarded(expr)


def guarded(expr):
    """Read a guarded `runs-on` expression, or say "unknown" in both columns.

    Only whole shapes are read: `<conditions> && <variable> || '<fallback>'`, where every
    condition is one of CONDITIONS and the variable is `vars.CI_RUNNER*` or a
    parenthesised `||` of them. A shape holding the private guard is private-only; one
    holding the plain guard (and not the private one) on `vars.CI_RUNNER` is the paid
    runner; one holding neither guard is unknown. Anything else (another condition such as `false`, a
    fallback that is not a quoted label) is unknown, so the test fails on it.
    """
    m = re.fullmatch(r"(.+?) \|\| '([A-Za-z0-9._-]+)'", expr)
    if not m:
        return UNKNOWN, UNKNOWN
    parts = m.group(1).split(" && ")
    fallback = f"`{m.group(2)}`"
    term = parts[-1]
    names = re.fullmatch(r"vars\.(CI_RUNNER[A-Z_]*)", term)
    names = [names.group(1)] if names else None
    if names is None:
        inner = re.fullmatch(r"\((vars\.CI_RUNNER[A-Z_]*(?: \|\| vars\.CI_RUNNER[A-Z_]*)+)\)", term)
        names = [v.split(".", 1)[1] for v in inner.group(1).split(" || ")] if inner else None
    conditions = parts[:-1]
    if not names or not conditions or any(c not in CONDITIONS for c in conditions):
        return UNKNOWN, UNKNOWN
    variables = ", ".join(f"`{v}`" for v in names)
    # The conditions are joined by &&, so their order doesn't matter. The private guard is
    # false on a public repository whatever stands beside it, so it wins over the plain one.
    if PRIVATE_GUARD[:-4] in conditions:
        if not GITHUB_HOSTED.fullmatch(m.group(2)):
            return f"{fallback}, a runner GitHub doesn't host ({variables} only when private)", "when private"
        return f"{fallback} ({variables} only when private)", "when private"
    if PLAIN_GUARD[:-4] in conditions and names == ["CI_RUNNER"]:
        return f"the paid runner `CI_RUNNER` names, else {fallback}", "when private"
    return UNKNOWN, UNKNOWN


def workflow_files(root=ROOT):
    """Every workflow file: GitHub reads both .yml and .yaml."""
    folder = os.path.join(root, ".github", "workflows")
    return sorted(glob.glob(os.path.join(folder, "*.yml")) + glob.glob(os.path.join(folder, "*.yaml")))


def rows(root=ROOT):
    out = []
    for path in workflow_files(root):
        base = os.path.basename(path)
        for name, line, runs_on, uses, body in jobs(path):
            runner, lab = classify(runs_on, uses, body)
            out.append((f"`{base}:{line}`", f"`{name}`", runner, lab, UNAVAILABLE))
    return out


def table(root=ROOT):
    found = rows(root)
    paid = sum(1 for r in found if r[2].startswith("the paid runner"))
    private = sum(1 for r in found if r[3] == "when private") - paid
    fixed = sum(1 for r in found if r[3].startswith("no"))
    calls = sum(1 for r in found if r[3] == "as that workflow's jobs")
    lines = [
        f"{len(found)} jobs in {len({r[0].split(':')[0] for r in found})} workflows:",
        "",
        f"- {paid} ask for the paid runner.",
        f"- {private} ask for a lab runner, which they get only while the repository is private.",
        f"- {fixed} name a fixed runner in the workflow.",
        f"- {calls} call another workflow, whose jobs are listed on their own.",
        "",
        "| Where the runner is set | Job | Runner while the repository is public | Back to the lab | Billed minutes |",
        "|---|---|---|---|---|",
    ]
    lines += [f"| {' | '.join(r)} |" for r in found]
    return "\n".join(lines) + "\n"


def place(text, body):
    start, end = text.find(START), text.find(END)
    if start < 0 or end < start:
        raise SystemExit(f"ci_runners: no {START} … {END} markers")
    return text[: start + len(START)] + "\n\n" + body + "\n" + text[end:]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", metavar="PAGE", help="put the table in PAGE between its markers")
    group.add_argument("--check", metavar="PAGE", help="exit 1 when PAGE's table is not the workflows' own")
    args = parser.parse_args(argv)
    body = table()
    if not (args.write or args.check):
        sys.stdout.write(body)
        return 0
    page = args.write or args.check
    with open(page, encoding="utf-8") as handle:
        text = handle.read()
    new = place(text, body)
    if args.write:
        with open(page, "w", encoding="utf-8") as handle:
            handle.write(new)
        return 0
    if new != text:
        print(f"{page}: the runner table is stale. Run: python3 tools/release/ci_runners.py --write {page}", file=sys.stderr)
        return 1
    print(f"{page}: the runner table matches the workflows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
