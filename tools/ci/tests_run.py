#!/usr/bin/env python3
"""Every test file runs in CI, on a pull request and in the merge queue, and none is skipped unseen.

    python3 tools/ci/tests_run.py            exit 1 and say which file, or which suite, breaks the rule
    python3 tools/ci/tests_run.py --list     every test file and the workflows that run it

A test nobody runs, or one skipped for want of a program, looks like a passing one. On 2026-12-17, 30 files ran only in a
package build, which the merge queue doesn't do, 12 ran nowhere, and the only test of a website sign-in in a real browser
had been skipped everywhere since it was written.

What the workflows execute is read from the workflows: their `run` blocks, the repository's shell scripts those call
(followed), and a package's check() where a job runs it. A name in a comment, a path filter, a linter's arguments or an
echo runs nothing. Not followed: a script whose path is put together from variables. Such a test is in the list of
exceptions, with what runs it.

tools/ci/tests-not-in-ci.txt   the exceptions, one a line: FILE: the reason. One that isn't needed any more fails too.
tools/ci/skips-allowed.txt     the tests that may be skipped (tools/ci/tmpguard.py --no-skips holds each run to it).

Needs PyYAML.
"""
from __future__ import annotations

import collections
import fnmatch
import os
import re
import subprocess
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
EXCEPTIONS = os.path.join("tools", "ci", "tests-not-in-ci.txt")
GUARD = "tmpguard.py"
PULL, QUEUE = "a pull request", "the merge queue"
RUST = re.compile(r"#\[(tokio::)?test\]")
TEXT = (".sh", ".bash", ".bats", "")


class Tree:
    """The repository's files as git has them."""

    def __init__(self, root):
        self.root = root
        out = subprocess.run(["git", "-C", root, "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True, check=True).stdout
        self.files = sorted(f for f in out.split("\n") if f and os.path.isfile(os.path.join(root, f)) and not os.path.islink(os.path.join(root, f)))
        self.have = set(self.files)
        self.tests = {f: k for f in self.files if (k := self.kind(f))}

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8", errors="replace") as handle:
            return handle.read()

    def isdir(self, path):
        return os.path.isdir(os.path.join(self.root, path))

    def shell(self, path):
        ext = os.path.splitext(path)[1]
        return ext in (".sh", ".bash", ".bats") or (ext == "" and re.match(r"#!.*\b(ba|z|da|)sh\b", self.read(path)[:80]) is not None)

    def kind(self, path):
        """What sort of test file this is, or None: python, js, rust or shell."""
        name, folders = os.path.basename(path), path.split("/")[:-1]
        if name.endswith(".py"):
            return "python" if re.fullmatch(r"test_.*|.*_test|tests?|e2e_.*|.*-e2e|.*-vm-test|erase-vm", name[:-3]) else None
        if re.search(r"\.(test|spec)\.[cm]?[jt]sx?$", name):
            return "js"
        if name.endswith(".rs"):
            return "rust" if RUST.search(self.read(path)) else None
        if os.path.splitext(name)[1] in TEXT and (re.search(r"(^|[-_.])tests?([-_.]|$)|-e2e\.", name) or (set(folders) & {"test", "tests"} and name.endswith(".sh"))):
            return "shell" if self.shell(path) else None
        return None


class Run:
    """What one workflow job executes."""

    def __init__(self, tree, where):
        self.tree, self.where, self.ran, self.unguarded, self.followed = tree, where, set(), [], set()

    def discover(self, top, pattern):
        """unittest's discovery: the folder, and below it only packages."""
        for f in self.tree.files:
            if f.startswith(top + "/") and fnmatch.fnmatch(os.path.basename(f), pattern):
                below = os.path.relpath(os.path.dirname(f), top).split("/")
                if below == ["."] or all(os.path.join(top, *below[:n + 1], "__init__.py") in self.tree.have for n in range(len(below))):
                    self.ran.add(f)

    def under(self, folder, kind):
        self.ran |= {f for f, k in self.tree.tests.items() if k == kind and (f.startswith(folder.rstrip("/") + "/") or folder == ".")}

    def shell(self, text, cwd=".", values=None):
        """Read a block of shell. `values`: what a few variables hold (a matrix's, the package's)."""
        text = re.sub(r"\\\n\s*", " ", text)
        for name, value in (values or {}).items():
            text = re.sub(r"\$\{?" + re.escape(name) + r"\b\}?", lambda _m, v=value: v, text)
        loop = {}
        for line in text.split("\n"):
            if line.lstrip().startswith("#"):
                continue
            found = re.match(r"\s*for (\w+) in (.+?);? *(do)?\s*$", line)
            if found:
                loop[found.group(1)] = found.group(2).split()
            names = [n for n in loop if re.search(r"\$\{?" + n + r"\b", line)]
            for value in loop[names[0]] if names else [None]:
                cwd = self.line(re.sub(r"\$\{?" + names[0] + r"\b\}?", lambda _m, v=value: v, line) if names else line, cwd)

    def line(self, line, cwd):
        line = re.sub(r"""(\$\{?(_root|GITHUB_WORKSPACE|PWD|root)\}?|\$\{\{ *github\.workspace *\}\})/?""", "@/", line)
        line = re.sub(r"""(=)["']""", r"\1", line).replace("'", " ").replace('"', " ")
        here, start = cwd, line.strip()

        def path(word, base):
            return os.path.normpath(word[2:] or ".") if word.startswith("@/") else os.path.normpath(os.path.join(base, word))
        for part in re.split(r"&&|\|\||;|\||\{ ", line):
            words = part.split()
            if not words:
                continue
            if "cd" in words and words.index("cd") + 1 < len(words):
                to = path(words[words.index("cd") + 1], here)
                if self.tree.isdir(to):
                    here = to
                    if start.startswith("cd "):
                        cwd = to
                continue
            if words[0] in ("echo", "printf", "shellcheck") or re.search(r"py_compile|compileall|\bshellcheck\b|\b(ba|z)?sh -n\b", part):
                continue
            self.command(part.strip(), words, lambda word, base=here: path(word, base), here)
        return cwd

    def command(self, part, words, path, here):
        before, self.ran, tests = self.ran, set(), self.tree.tests
        python = re.search(r"-m unittest\b|" + re.escape(GUARD), part)
        if found := re.search(r"discover +(?:-v +)?-s +(\S+)(?:.*? -p +(\S+))?", part):
            self.discover(path(found.group(1)), found.group(2) or "test*.py")
        elif python:
            for word in words:
                for name in (path(word), path(word.replace(".", "/") + ".py"), path("/".join(word.split(".")[:-1]) + ".py")):
                    if tests.get(name) == "python":
                        self.ran.add(name)
                        break
        if python and self.ran and not re.search(re.escape(GUARD) + r" +--no-skips\b", part):
            self.unguarded.append(part)
        if found := re.search(r"-m pytest\b.* (\S+)$", part):
            self.ran |= {f for f in self.tree.files if f.startswith(path(found.group(1)) + "/") and re.fullmatch(r"test_.*\.py|.*_test\.py", os.path.basename(f))}
            if "BROMIGOS_NO_SKIPS=1" not in part:
                self.unguarded.append(part)
        if re.search(r"\bcargo test\b", part):
            self.under(here, "rust")
        if "playwright test" in part:
            self.under(here + "/tests", "js")
        if found := re.search(r"\bnode --test +(\S+)", part):
            self.under(path(found.group(1)), "js")
        if found := re.search(r"packaging/check\.sh +(\S+)", part):
            self.check(found.group(1), "BROMIGOS_NO_SKIPS=1" in part)
        self.ran |= before
        for word in words:
            name = path(word)
            if name not in self.tree.have or name in self.followed or not self.runs(part, word):
                continue
            if name in tests:
                self.ran.add(name)
                if tests[name] == "python" and not python:
                    self.unguarded.append(part)
            if self.tree.shell(name):
                self.followed.add(name)
                self.shell(self.tree.read(name))

    @staticmethod
    def runs(part, word):
        """Is this file what the command runs, not one of its arguments?"""
        before = part[:part.index(word)]
        return re.fullmatch(r"(\s*([A-Z_]+=\S*|if|!|then|do|sudo|env|timeout|\d+|bash|sh|python3?|-\w+|\w+=\S*\$\()\s+|\s*\w+=\$\()*", before) is not None \
            or re.search(r"\bdocker run\b.*\bbash +$", before) is not None or re.search(r"\bsu \w+ -c +(\S+=\S* +)*$", before) is not None

    def check(self, package, guarded):
        """A package's check(), as makepkg or packaging/check.sh runs it."""
        recipe = f"packaging/{package}/PKGBUILD"
        found = re.search(r"^check\(\) *\{\n(.*?)^\}", self.tree.read(recipe), re.S | re.M) if recipe in self.tree.have else None
        if found:
            had = len(self.unguarded)
            self.shell(found.group(1))
            if guarded:                     # check.sh puts each `python -m unittest` under the guard
                del self.unguarded[had:]


def triggers(workflow):
    """{PULL, QUEUE}: which of the two start this workflow."""
    on = workflow.get(True, workflow.get("on"))
    on = {on: None} if isinstance(on, str) else dict.fromkeys(on) if isinstance(on, list) else on
    branches = (on.get("push") or {}).get("branches") or []
    return ({PULL} if "pull_request" in on else set()) | ({QUEUE} if any(b.startswith("merge-queue/") for b in branches) else set())


def only(condition):
    """What a job's `if` leaves of the two."""
    said = str(condition or "")
    if re.search(r"event_name (==) 'pull_request'", said) and "||" not in said:
        return {PULL}
    if re.search(r"event_name != 'pull_request'|event_name == '(schedule|workflow_dispatch|workflow_run)'", said):
        return set()
    return {PULL, QUEUE}


def matrix(job):
    """Each set of matrix values a job runs with, as {matrix.name: value}; at least one, empty."""
    said = (job.get("strategy") or {}).get("matrix") or {}
    if not isinstance(said, dict):
        return [{}]
    rows = [{}]
    for name, values in said.items():
        if name not in ("include", "exclude") and isinstance(values, list):
            rows = [dict(r, **{name: v}) for r in rows for v in values]
    rows = [r for r in rows if r] + [r for r in said.get("include") or [] if isinstance(r, dict)]
    return rows or [{}]


def workflows(tree):
    """[Run, and what starts it] for every job of every workflow."""
    out = []
    for path in (f for f in tree.files if re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", f)):
        workflow = yaml.safe_load(tree.read(path))
        for job in (workflow.get("jobs") or {}).values():
            started = triggers(workflow) & only(job.get("if"))
            for row in matrix(job):
                run = Run(tree, os.path.basename(path))

                def fill(text, row=row):
                    return re.sub(r"\$\{\{ *matrix\.(\w+) *\}\}", lambda m: str(row.get(m.group(1), "")), str(text))
                folder = ((job.get("defaults") or workflow.get("defaults") or {}).get("run") or {}).get("working-directory")
                for step in job.get("steps") or []:
                    env = {k: fill(v) for k, v in {**(job.get("env") or {}), **(step.get("env") or {})}.items() if "${{ matrix." in str(v)}
                    if "run" in step:
                        run.shell(fill(step["run"]), fill(step.get("working-directory") or folder or "."), env)
                        if re.search(r"(^|[^-])\bmakepkg --no", step["run"]) and env.get("PKG"):
                            run.check(env["PKG"], False)
                out.append((run, started))
    return out


def exceptions(tree):
    """{file or suite: reason}."""
    out = {}
    for number, line in enumerate(tree.read(EXCEPTIONS).split("\n"), 1):
        if line.strip() and not line.startswith("#"):
            name, _, reason = line.partition(": ")
            if not reason.strip():
                raise SystemExit(f"{EXCEPTIONS}:{number}: a line is FILE: the reason")
            out[name.strip()] = reason.strip()
    return out


def wrong(tree):
    """([what breaks the rule, in words], {test file: {workflow: what starts it}})."""
    ran, loose, named = collections.defaultdict(lambda: collections.defaultdict(set)), {}, exceptions(tree)
    for run, started in workflows(tree):
        for f in run.ran & set(tree.tests):
            ran[f][run.where] |= started
        if started:
            loose.update({f"{run.where} runs `{part}`": run.where for part in run.unguarded})
    out = []
    for f in sorted(tree.tests):
        missing = {PULL, QUEUE} - set().union(*ran[f].values()) if ran.get(f) else {PULL, QUEUE}
        if missing and f not in named:
            by = f" (it runs in {', '.join(sorted(ran[f]))})" if ran.get(f) else ", nor by any workflow"
            out.append(f"{f}: not run {' or '.join(sorted(('on ' if m == PULL else 'in ') + m for m in missing)[::-1])}{by}")
        if not missing and f in named:
            out.append(f"{f}: runs on both now. Take its line out of {EXCEPTIONS}")
    for said, where in sorted(loose.items()):
        if where not in named:
            out.append(f"{said}: a skipped test would look like a passed one. Run it with `tools/ci/{GUARD} --no-skips`")
    here = {os.path.basename(f) for f in tree.files if f.startswith(".github/workflows/")}
    out += [f"{name}: no such test file or workflow. Take its line out of {EXCEPTIONS}" for name in named if name not in tree.tests and name not in here]
    out += [f"{name}: every Python suite in it has the skip rule now. Take its line out of {EXCEPTIONS}" for name in named if name in here and name not in loose.values()]
    return out, ran


def main(argv=None, root=None):
    args = sys.argv[1:] if argv is None else argv
    tree = Tree(root or os.path.dirname(os.path.dirname(HERE)))
    said, ran = wrong(tree)
    if "--list" in args:
        for f in sorted(tree.tests):
            print(f"{f}: " + ("; ".join(f"{w} ({' and '.join(sorted(s)) or 'neither'})" for w, s in sorted(ran[f].items())) if ran.get(f) else "nothing"))
    for line in said:
        print(f"::error::{line}" if os.environ.get("GITHUB_ACTIONS") else line)
    if said:
        print(f"{len(said)} to mend. Run the test in a workflow that starts on pull requests and on merge-queue/**, or name it in {EXCEPTIONS} with the reason.")
        return 1
    print(f"{len(tree.tests)} test files: each runs on pull requests and in the merge queue, but the {len(exceptions(tree))} exceptions {EXCEPTIONS} names.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
