#!/usr/bin/env python3
"""Check the lab's rendered Stop suite (the shift's is BRODEC's now). Run under Xvfb when there is no display."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run_suite(name, suite):
    print(name, flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped:
        print(f"{name} must run at least one test with no skips.", file=sys.stderr)
        return False
    return result.wasSuccessful()


def main():
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        xvfb = shutil.which("xvfb-run")
        if not xvfb:
            print("Install Xvfb or run on a display.", file=sys.stderr)
            return 1
        return subprocess.call([xvfb, "-a", sys.executable, __file__])

    sys.path[:0] = [str(ROOT / path) for path in ("lib", "desktop/lib", "homelab/lib")]
    directory = "homelab/tests"
    suite = unittest.TestLoader().discover(str(ROOT / directory), pattern="test_lab_stop_words.py")
    return 0 if run_suite(directory, suite) else 1


if __name__ == "__main__":
    sys.exit(main())
