"""pytest: a homelab test that leaves a temp file or folder behind fails (2026-12-16).

The run gets a private temp folder (TMPDIR and Python's `tempfile.tempdir`), so what a test
makes with `tempfile` or `mktemp -d`, here or in a subprocess that keeps the environment, lands
there. When a test module ends, each entry it added and did not remove fails it by name; the
folder itself is removed when the run ends. Why: the workstation's /tmp is a 16 GB tmpfs, and
test runs had left about 17,800 folders in it until a suite died with "Disk quota exceeded".
Make a folder with `self.enterContext(tempfile.TemporaryDirectory())`, pytest's `tmp_path`, or
remove it with `self.addCleanup(shutil.rmtree, path, True)`; a shell test removes its
`mktemp -d` with a trap. The unittest suites have the same check in tools/ci/tmpguard.py.
"""
import atexit
import os
import shutil
import tempfile

import pytest

FOLDER = tempfile.mkdtemp(prefix="btg-")
atexit.register(shutil.rmtree, FOLDER, True)
os.environ["TMPDIR"] = FOLDER
tempfile.tempdir = FOLDER


def listing() -> set:
    try:
        return set(os.listdir(FOLDER))
    except OSError:
        return set()


def left(before: set) -> list:
    """What the module added and did not remove; pytest's own `tmp_path` root (pytest-of-<user>) is pytest's to
    keep, and PulseAudio's client library keeps one pulse-* of its own."""
    return sorted(n for n in listing() - before if not n.startswith(("pytest-of-", "pulse-")))


@pytest.fixture(autouse=True, scope="module")
def no_temp_left_behind(request):
    """Fails the module that leaves a temp entry behind (checked after its class and module teardowns)."""
    before = listing()
    yield
    found = left(before)
    if found:
        pytest.fail(f"{request.module.__name__} left {len(found)} temp entr{'y' if len(found) == 1 else 'ies'} behind: "
                    f"{', '.join(found[:10])}; use tmp_path, self.enterContext(tempfile.TemporaryDirectory()) or "
                    "self.addCleanup(shutil.rmtree, path, True)", pytrace=False)
