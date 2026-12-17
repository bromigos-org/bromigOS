#!/usr/bin/env python3
"""Run a unittest suite and fail it when a test leaves a temp file or folder behind.

    python3 tools/ci/tmpguard.py discover -s tests/ghosts -p 'test_*.py'

The arguments are unittest's own (`python -m unittest ARGS`). The suite runs in a child process
with a private temp folder (TMPDIR), so everything a test makes with `tempfile` or `mktemp -d`,
in that process or a subprocess that keeps the environment, lands there. The child notes which
test made each entry. Once it has ended (its exit handlers included), every entry still there
fails the run, named with the test that made it, and the folder is removed.

Why (2026-12-16): the workstation's /tmp is a 16 GB tmpfs, and test runs had left about 17,800
folders in it (`mkdtemp()` with no cleanup), until a suite died with "Disk quota exceeded". A
test makes its folder with `self.enterContext(tempfile.TemporaryDirectory())` or removes it with
`self.addCleanup(shutil.rmtree, path, True)`; a shell test removes its `mktemp -d` with a trap.
homelab/tests runs under pytest and has the same check in homelab/tests/tmpguard.py.

    python3 tools/ci/tmpguard.py --no-skips discover -s tests/ghosts

With --no-skips first, a skipped test fails the run too, unless tools/ci/skips-allowed.txt names it
with a reason; those are printed, so a skip never looks like a pass. A test skips when a program it
needs is missing: in CI that means the job forgot to install it.

Exit status: the suite's own when it failed, else 1 when something was left behind or skipped.
Standard library only.
"""

from __future__ import annotations

import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

__all__ = ["GuardResult", "child", "left_behind", "main"]

CHILD = "--tmpguard-child"
NO_SKIPS = "--no-skips"
REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ALLOWED = os.path.join(REPO, "tools", "ci", "skips-allowed.txt")


def named(test) -> str:
    """A test by its file and name, the same wherever the run starts: tests/ghosts/test_x.py::Class.test_y."""
    test = getattr(test, "test_case", test)         # a subtest is its test
    method = getattr(test, "_testMethodName", None)
    if method is None:                              # a whole class or module skipped by its set-up
        return test.id()
    try:
        path = os.path.relpath(os.path.realpath(inspect.getsourcefile(type(test))), REPO)
    except TypeError:
        path = type(test).__module__
    return f"{path}::{type(test).__qualname__}.{method}"


def allowed_skips(path: str = "") -> dict:
    """{test: reason} of skips-allowed.txt. A line without a reason is an error, not an exception."""
    out = {}
    with open(path or ALLOWED, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            test, _, reason = line.partition(": ")
            if "::" not in test or not reason.strip():
                raise SystemExit(f"tmpguard: {path or ALLOWED}:{number}: a line is FILE::Class.test: the reason")
            out[test] = reason.strip()
    return out


def _listing(folder: str) -> list:
    try:
        return os.listdir(folder) if folder else []
    except OSError:
        return []


class GuardResult(unittest.TextTestResult):
    """unittest's text result that notes which test made each temp entry."""

    folder = ""
    made_by: dict = {}
    skips: list = []

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.skips.append([named(test), reason])

    def startTest(self, test):
        self._before = set(_listing(self.folder))
        super().startTest(test)

    def stopTest(self, test):
        super().stopTest(test)
        for name in set(_listing(self.folder)) - self._before:
            self.made_by.setdefault(name, test.id())


class GuardRunner(unittest.TextTestRunner):
    resultclass = GuardResult


def child(notes: str, args: list) -> int:
    """The suite itself, as `python -m unittest ARGS` runs it, with the notes written for the parent."""
    GuardResult.folder, GuardResult.made_by, GuardResult.skips = tempfile.gettempdir(), {}, []
    if "" not in sys.path:
        sys.path.insert(0, "")          # as `python -m unittest` has it: the folder it was started in
    try:
        program = unittest.main(module=None, argv=["python -m unittest", *args], exit=False,
                                testRunner=GuardRunner)
        if not program.result.wasSuccessful():
            return 1
        return 5 if program.result.testsRun == 0 and not program.result.skipped else 0
    finally:
        with open(notes, "w", encoding="utf-8") as handle:
            json.dump({"made_by": GuardResult.made_by, "skipped": GuardResult.skips}, handle)


def left_behind(folder: str, made_by: dict) -> list:
    """[(entry, the test that made it)] for every entry still in `folder`."""
    return [(name, made_by.get(name, "a module, a class fixture or an import")) for name in sorted(_listing(folder))]


def inside(path: str, most: int = 4) -> str:
    """A few of the entries a left folder holds, for finding what wrote them: " (holds run, run/pulse)"."""
    found = []
    for base, dirs, files in os.walk(path):
        found += [os.path.relpath(os.path.join(base, n), path) for n in sorted(dirs + files)]
        if len(found) > most:
            break
    return f" (holds {', '.join(found[:most])}{', …' if len(found) > most else ''})" if found else ""


def main(argv: list | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == [CHILD]:
        return child(args[1], args[2:])
    no_skips = args[:1] == [NO_SKIPS]
    if no_skips:
        args, allowed = args[1:], allowed_skips()
    with tempfile.TemporaryDirectory(prefix="btg-") as root:
        folder, notes = os.path.join(root, "t"), os.path.join(root, "notes.json")
        os.mkdir(folder)
        status = subprocess.run([sys.executable, os.path.abspath(__file__), CHILD, notes, *args],
                                env={**os.environ, "TMPDIR": folder}).returncode
        try:
            with open(notes, encoding="utf-8") as handle:
                said = json.load(handle)
            made_by, skipped = said["made_by"], said["skipped"]
        except (OSError, ValueError):
            made_by, skipped = {}, []
            status = status or (1 if no_skips else 0)       # nobody can say what was skipped
        for _ in range(20):         # a child process a test started may still be ending
            if not _listing(folder):
                break
            time.sleep(0.1)
        left = left_behind(folder, made_by)
        for name, who in left:
            print(f"tmpguard: {name!r} was left in the temp folder by {who}{inside(os.path.join(folder, name))}", file=sys.stderr)
        if left:
            print(f"tmpguard: FAILED: {len(left)} left behind; use self.enterContext(tempfile.TemporaryDirectory()) "
                  "or self.addCleanup(shutil.rmtree, path, True)", file=sys.stderr)
        refused = []
        if no_skips:
            for name, why in skipped:
                print(f"tmpguard: SKIPPED {name}: {why}" + (f" (allowed: {allowed[name]})" if name in allowed else ""), file=sys.stderr)
            refused = sorted({name for name, _why in skipped} - set(allowed))
            if refused:
                print(f"tmpguard: FAILED: {len(refused)} skipped. Install what they need in this job, or name each in "
                      "tools/ci/skips-allowed.txt with the reason", file=sys.stderr)
        for base, dirs, _files in os.walk(folder):   # a test's read-only folder must not stop the clean-up
            for name in dirs:
                path = os.path.join(base, name)
                if not os.path.islink(path):
                    os.chmod(path, 0o700)
        shutil.rmtree(folder, ignore_errors=True)
        return status or (1 if left or refused else 0)


if __name__ == "__main__":
    sys.exit(main())
