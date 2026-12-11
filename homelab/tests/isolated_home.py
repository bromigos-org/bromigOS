"""Every homelab test runs in a home of its own, never the developer's.

The lab's code reads the person's own files: ~/.config/bromigos/ghosts.toml (the shift tab's
company and session store), homelab.toml and lab.toml (the lab's sources), and keeps state
in ~/.local/state/bromigos. On a developer's computer those are real, and they changed what
the shift tab and media tests saw (2026-12-11: 15 shift-tab tests failed on a workstation
with a lab configured, and passed in CI, whose fresh `builder` user has none of them).

Imported once, before any bromigos_homelab module (some read XDG_CONFIG_HOME at import):
by conftest.py for a pytest run, and at the top of the TUI test modules for a unittest
run of one of them. HOME, XDG_CONFIG_HOME, XDG_STATE_HOME, XDG_CACHE_HOME and
XDG_DATA_HOME point into one temporary folder, removed when the run ends. A test that
needs a home of its own still sets one (test_lab_tui_reads, test_provision_accountkeys).
"""
import atexit
import os
import shutil
import tempfile

# a developer's own pointers at their lab's files
_PERSONAL = ("BROMIGOS_GHOSTS_CONFIG", "BROMIGOS_HOMELAB_CONFIG")

if not os.environ.get("BROMIGOS_TEST_HOME"):
    HOME = tempfile.mkdtemp(prefix="bromigos-homelab-tests-home-")
    atexit.register(shutil.rmtree, HOME, True)
    os.environ["BROMIGOS_TEST_HOME"] = HOME             # once per run, and for the tests' own subprocesses
    os.environ["HOME"] = HOME
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share")):
        os.environ[var] = os.path.join(HOME, sub)
        os.makedirs(os.environ[var], exist_ok=True)
    for var in _PERSONAL:
        if os.environ.get(var, "/nonexistent") != "/nonexistent":   # a check's deliberate "none" stays
            os.environ.pop(var)
HOME = os.environ["BROMIGOS_TEST_HOME"]
